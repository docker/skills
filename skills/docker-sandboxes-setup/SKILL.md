---
name: docker-sandboxes-setup
description: Use this skill when a developer wants to install or repair Docker Sandboxes (`sbx`) and get a real project running in a local sandbox, even if they just say "sandbox this project", "set up sbx", "get Claude/Codex working on my repo in a sandbox", or "why does sbx say I'm not logged in?". Covers prerequisite checks, install handoff, Docker sign-in, one-time network-policy initialization, agent authentication (including adding a new agent to an existing sbx install), choosing bind-mount vs clone workspace, creating a named project sandbox, and verifying it end to end. Stops at setup; hands ongoing lifecycle, policy, credentials, and kit work to the adjacent sandbox skills.
license: Apache-2.0
compatibility: Experimental. Standalone local `sbx` CLI, not `docker agent run --sandbox` or cloud sandboxes. Requires a supported macOS, Windows, or Ubuntu host with local virtualization; see the current install docs for exact prerequisites. Grounded in Docker Docs install/get-started/agent/automation pages and sbx v0.56.0 CLI help; see references/sources.md.
---

# Docker Sandboxes: Set Up a Project Sandbox

## Overview

Take a developer from "I have a project" to "my coding agent is working on
that project inside a local Docker Sandbox." This skill owns first-time setup
and onboarding, including recovering a partial setup and adding a new agent
to an existing `sbx` installation. It ends when a real project sandbox has
been created, inspected, and exercised with a command.

It deliberately does not copy the install commands or agent credential matrix
into this file. Those details change by OS and release; fetch the current
official pages when the time comes. The durable part is the order of
operations, the human handoffs, and the safety checks.

## When to use this skill

Activate this skill when:
- The user wants to install, set up, repair, or verify `sbx` before using it.
- The user wants to onboard a project to `sbx`, whether or not `sbx` is
  already installed. A new project or a new agent is a setup task until its
  provider credentials and first sandbox run are verified.
- The user says "sandbox this project", "run Claude/Codex/another agent on
  this repo in a sandbox", or equivalent wording that implies setup is not
  complete yet.
- `sbx` is missing, the daemon is unhealthy, Docker sign-in has not happened,
  the global network policy is uninitialized, or the chosen agent has no
  usable authentication. This includes adding a *new* agent to an existing
  `sbx` installation: lifecycle may create the sandbox, but setup owns the
  agent-authentication step and the end-to-end first run for that agent.
- The user wants a guided first run that checks each prerequisite before
  creating the sandbox.

## Do not use this skill when

Do not use this skill when:
- `sbx` and the chosen agent are already fully configured and the user only
  wants to create, reattach to, stop, or remove a sandbox, or choose workspace
  mode — use `docker-sandboxes-lifecycle`. If a new agent still needs
  authentication, start here instead.
- The task is to add/change network allow or deny rules, service secrets, or
  registry credentials after setup — use
  `docker-sandboxes-network-credentials`.
- The task is authoring, packaging, publishing, or composing a kit — use
  `docker-sandboxes-kits`.
- The task is `docker agent run --sandbox` or `docker agent sandbox` — use
  `docker-agent-run`.
- The task is cloud sandboxes (`sbx --cloud`) or the Sandboxes API/SDK; this
  skill is for local `sbx` sandboxes.
- The user only asks a factual question about sbx behavior — use
  `docker-docs`, then return here only if they ask to set it up.

## Core guidance

### Setup contract

Work through the steps in order and check the result of each one before
moving on. Do not "clean up" the user's machine to make setup deterministic.

1. **Use existing state, don't reset it.** An installed CLI, a running
   daemon, a Docker login, an initialized policy, stored secrets, and
   existing sandboxes are valid starting states. Never run `sbx reset`,
   `sbx policy reset`, `sbx logout`, `sbx rm --all`, `sbx prune`, or a
   bulk secret removal as part of setup.
2. **Ask only the choices that matter:** target OS if not detectable, which
   agent (`claude`, `claude-bedrock`, `codex`, `copilot`, `cursor`, `devin`,
   `docker-agent`, `droid`, `kiro`, `opencode`, or `shell`), which project
   directory, and whether a browser is available. For auth method, offer the
   documented choices rather than inventing one.
3. **Keep values the user must type on their side.** The user runs
   `sbx login`, `sbx secret set`, and `sbx secret set ... --oauth` in their
   own terminal. Never ask them to paste a PAT, API key, or token into chat,
   and never put a token in a command line, environment variable, `--kit-arg`,
   or `--env` value. Never open a browser, construct an OAuth authorize URL,
   run a provider's login flow, or wait on an auth callback yourself. Those
   are human steps: give the exact documented command and stop until the user
   confirms it completed. Do not proceed to create a sandbox as if auth
   succeeded when `sbx secret ls --json` shows it did not.
4. **Give privileged commands to the user.** KVM group changes, hypervisor
   enablement, `sudo apt`, and machine-wide installs belong in a copyable
   command block for the user to run. Do not run them yourself.
5. **Verify with real state, not just exit codes.** Finish by checking the
   sandbox appears in `sbx ls --json`, that a command runs in the project
   workspace, and that the intended agent is recorded.

### 1. Preflight the host

Detect the OS/architecture, whether `sbx` is on `PATH`, whether the current
directory is the intended project, and whether a browser can be opened.
Then fetch the current install page (see References). Check its prerequisites
before installing:

- macOS: supported macOS and Apple silicon.
- Windows: Windows 11, x64, and Windows Hypervisor Platform for local
  sandboxes.
- Ubuntu: supported release, KVM available and enabled, and the user in the
  `kvm` group. Group changes need a new login session before they take
  effect.

If a prerequisite is missing, stop and give the user the exact documented
step. Do not install the CLI and hope virtualization works later. If the
user is in a VM/VDI, check nested virtualization support before continuing.
Even when a blocker prevents creation, finish the plan for the user: state
the bind-mount/clone choice and the exact create, verify, and cleanup
commands to run after the blocker is fixed. Do not claim the sandbox was
created; a blocked run is a valid stopping point, not a reason to skip the
rest of the guidance.

### 2. Install only if absent (or repair only with consent)

- If `sbx version` works, keep it. Report the version and continue; do not
  reinstall, downgrade, or upgrade silently.
- If it is absent, give the OS-specific install command from the current
  install page. The user runs privileged portions; after installation,
  confirm `sbx version` works in a fresh shell so `PATH` is picked up.
- If `sbx` exists but is broken, run `sbx diagnose --format json` and use
  the troubleshooting table below. Ask before changing an existing install.

### 3. Sign in to Docker

Use `sbx diagnose --format json` and check the `authentication` and
`global-network-policy` entries by their stable `id` values rather than
parsing display text. In the user-facing summary, name those IDs explicitly
(for example, "`global-network-policy` is already initialized") so the check
is auditable. If the commands use an isolated `--app-name` for testing,
remember that the fresh app has its own auth state: log in through that same
`--app-name`; the default app's login is not enough. If `authentication` does
not pass:

- Interactive machine: ask the user to run `sbx login` and complete the
  browser OAuth flow. They should see a browser sign-in and a successful
  terminal return.
- Headless/CI: point to the automation docs
  (`https://docs.docker.com/ai/sandboxes/workflows/automation/`). The
  documented login form is
  `sbx login --username <docker-id> --password-stdin`; have the user run it
  in their own shell with a PAT from their secret store, at least Read scope.
  Never expand or echo the token in the agent's shell. A generated CI script
  must include all of these, visibly, in the script itself and not only in
  prose:
  1. a KVM/virtualization check before creating a local sandbox (for
     example `test -r /dev/kvm && test -w /dev/kvm`, or the documented
     equivalent for the target OS);
  2. `mkdir -p "$SBX_WORKSPACE"` before `sbx create`/`sbx run`, because a
     non-TTY command fails when the directory is missing;
  3. a unique sandbox name and `sbx ls --json` (or another documented
     `--json` form) for any existence/name check, not table scraping;
  4. an exit trap that removes only the sandbox the script created; and
  5. a comment or README link to the automation docs URL above.

  "No output parsing, so no JSON" is not an acceptable reason to omit the
  structured-output check; use `sbx ls --json` to make the existence check
  parseable.

Signing in does not authenticate the coding agent itself; continue to step 5.

### 4. Initialize network policy once

Check the `global-network-policy` entry in `sbx diagnose --format json`.
Only when it is not initialized, run `sbx policy init balanced` (or the
preset the user explicitly chooses). `balanced` allows common development
services and blocks other destinations unless approved; it is the documented
starting point, not a reason to add broad allows later.

If policy is already initialized — including by an organization — leave it
alone. Do not run `policy reset` to force a known state, and do not add
allow rules just to make first-run failures disappear. Blocked destinations
are handled by `docker-sandboxes-network-credentials`.

### 5. Authenticate the selected agent

Fetch the selected agent's page from the current agent docs and follow its
local-sandbox authentication path. Common cases:

- Claude Code: `sbx secret set anthropic` for an API key, or launch without
  an API key and use `/login` inside the sandbox for a Claude subscription.
- Codex: `sbx secret set openai --oauth` for browser OAuth, or
  `sbx secret set openai` for an API key.
- Shell: no model-provider login is needed unless the user installs one.
- Other built-in agents: use their agent page rather than guessing the
  service name. For GitHub access, the docs commonly use
  `sbx secret set github --command 'gh auth token'`; the user runs it, and
  the command resolves on the host.

Have the user run the secret command interactively in their own terminal so
the value never enters this conversation. Verify with `sbx secret ls --json`
that the expected service exists without printing its value. In the final
user-facing summary, say explicitly: "Storing a credential does not grant
network access; egress is still governed by `sbx policy`." This sentence is
required even when you only gave the auth command to the user. If the
credential is still missing, stop and report the exact command the user must run; do
not start a browser flow yourself or create an "authenticated" sandbox on
their behalf.

### 6. Choose the project and workspace mode

Resolve the project directory before creating anything. For a Git project,
offer the workspace choice explicitly:

- **Bind mount (default):** the agent edits the working tree directly; the
  user reviews a normal Git diff. Best when the user wants hands-on review.
- **Clone mode (`--clone`):** the agent gets a private in-container clone;
  the host tree stays read-only and commits come back through
  `git fetch sandbox-<name>`. Use it for isolated or parallel work. In the
  user-facing summary, always state that the host working tree is read-only
  to the agent in clone mode. Before creating it, state this checklist to
  the user:
  1. an explicit workspace path is required;
  2. that path must be inside a real Git repository;
  3. it must not be a linked worktree; and
  4. `.git` must be a real directory, not a file/submodule pointer.

  Also state the removal warning before creation: removing a clone-mode
  sandbox discards every commit not fetched or pushed first. A clone-mode
  setup is incomplete if the final response only shows the fetch command
  without this warning. Put all four preconditions and the removal warning
  in the final user-facing summary, not only in your private reasoning or
  tool output; the user must see them before using the sandbox.

For a non-Git project, use a bind mount. **State the trade-off and get the
user's choice before creating the sandbox** — do not silently pick bind mount
because it is the default. Say explicitly that bind mount writes to the host
tree, while clone mode keeps a private in-container clone whose commits must
be fetched with `git fetch sandbox-<name>` before removal. In an
automated/no-question run, use the mode the user requested; if they did not
specify one, state this same comparison, choose bind mount, and record that
choice in the final summary. A bare "I'll use a bind mount" without the
comparison is not a completed workspace-choice step.

Mention extra read-only reference workspaces only if useful, and never mount a
credentials file as a way to "hide" it — read-only blocks writes, not reads.

Use a descriptive sandbox name such as `<project>-<agent>`. Do not use
`default`, and do not silently reuse an existing sandbox that belongs to
another task; inspect with `sbx ls --json` first.

### 7. Create and verify the real project sandbox

Create the sandbox with an explicit project path, then verify it. Detached
creation avoids launching an interactive agent before verification:

```bash
# Bind-mounted project (replace the agent and paths):
sbx create --name my-project-claude claude "$PWD"
sbx ls --json
sbx exec my-project-claude sh -c 'pwd && ls -la'

# Or, for a Git project, isolated clone mode:
sbx create --clone --name my-project-claude claude "$PWD"
```

Then tell the user how to attach: `sbx run --name my-project-claude`.
If the agent needs a first prompt, pass it after `--`. Keep the sandbox
running for the user; do not remove it as part of "verification cleanup."
If the user explicitly asked for a disposable smoke test instead, use a
uniquely named test sandbox and remove only that one after confirming the
exact name; never broaden cleanup to other sandboxes.

Verify all of the following before declaring success:

- `sbx diagnose --format json` shows no `fail` entries that block local
  sandboxes; `warn` entries are explained, not hidden.
- The sandbox exists in `sbx ls --json` with the intended agent and
  workspace.
- `sbx exec <name> ...` runs in the project directory and can see the
  project's files.
- The agent auth service exists (or the user intentionally chose an
  in-sandbox OAuth flow such as Claude Code `/login`).

### Troubleshooting by symptom

| Symptom | Likely check | Safe next step |
|---|---|---|
| `sbx: command not found` | CLI absent or `PATH` not refreshed | Reopen the shell; if still absent, rerun the documented install. |
| Hypervisor/KVM error | Missing/disabled hypervisor, KVM group, nested virtualization | Stop and fix the OS prerequisite with the user; don't keep retrying `run`. |
| Browser does not open / not authenticated | Docker login incomplete | Have the user run `sbx login`; in headless use the PAT flow. |
| `sbx run` asks for a network preset | Policy not initialized | `sbx policy init balanced`, unless org-managed policy already exists. |
| Agent starts but cannot call its model provider | Agent credential missing, or egress blocked | Check `sbx secret ls --json`; then hand policy issues to the network skill. |
| Sandbox has no project files | `sbx create` was called without a path | Recreate with an explicit workspace path; `sbx run` with no path mounts cwd, `sbx create` with no path mounts nothing. |
| Agent can't see `~/.claude` or `~/.codex` | Host user-level config is not imported | Keep project config in the repo; see the FAQ. Do not copy secrets into the workspace. |
| Command fails only in CI/headless | No TTY, missing workspace dir, or browser-only auth | Create dirs first, use `--detach`/`--force` only for intended automation, and use PAT auth. |

## Related skills

- After setup, use `docker-sandboxes-lifecycle` for create/reattach/stop/rm,
  workspace isolation, `sbx exec`, `sbx cp`, and ports.
- For network allow/deny rules, service secrets, or registry credentials,
  use `docker-sandboxes-network-credentials`.
- For reusable sandbox kits and `sbxenv.yaml` agent/kit references, use
  `docker-sandboxes-kits`.
- For `docker agent run --sandbox`, use `docker-agent-run`.
- For command syntax or product claims that may have changed, use
  `docker-docs`; this skill's local flow is not a substitute for current
  docs.
- Before any destructive cleanup, use `docker-destructive-guardrails`.

## References

- `references/sources.md` — documentation URLs and the exact facts each one
  supports.

## Assets

- None.

## Checks

- `checks/verification.md` — unexecuted runbook for a disposable, isolated
  setup verification. It uses `--app-name`, a throwaway project and the
  `shell` agent; it never resets the default daemon or handles real secrets.