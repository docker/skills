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
  provider credentials and first sandbox run are verified. "First-time"
  means first-time for this project or agent, even when the host already has
  `sbx`.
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

Identify first-time project onboarding vs repair. Check `sbx`, the host OS
and architecture, browser availability, and current install prerequisites.

**Check project fit early.** Skim the project docs, manifest or existing
`sbxenv.yaml` for tools and versions the intended workflow needs. Flag
potential kit needs for step 7 as unverified. Don't run project scripts or
change the workspace to discover requirements. Do this read-only inspection
even if a host prerequisite blocks creation.

Prerequisite checks include:

- macOS: supported macOS and Apple silicon.
- Windows: Windows 11, x64, and Windows Hypervisor Platform. Check the OS
  caption and build; the registry product name can still say Windows 10.
- Ubuntu: supported release, KVM available and enabled, and the user in the
  `kvm` group. Group changes need a new login session before they take
  effect.

A restricted agent shell can hide host devices or deny daemon access. Ask
for a host-side check before diagnosing missing prerequisites or suggesting
system changes. In a VM, check nested virtualization. If blocked, stop
installation and creation, not planning. Continue to the handoff below.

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
parsing display text. Skipped checks are unknown: resolve daemon access
before requesting login or changing policy. An isolated `--app-name` has
its own auth state; log in through that same app. If signed out:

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

Check `global-network-policy` in `sbx diagnose --format json`. Leave any
existing policy, including organization policy, unchanged. Only
when it is missing, describe `balanced` as the recommended starting point
and run `sbx policy init balanced` (or the preset the user chooses).
`balanced` allows common development services and blocks other destinations
unless approved. Don't reset policy or add broad allows; hand blocked
destinations to `docker-sandboxes-network-credentials`.

### 5. Authenticate the selected agent

Fetch the selected agent's page from the current agent docs and follow its
local-sandbox authentication path. Common cases:

- Claude Code: `sbx secret set anthropic` for an API key, or launch without
  an API key and use `/login` inside the sandbox for a Claude subscription.
- Codex: `sbx secret set openai --oauth` for browser OAuth (global-only;
  do not combine it with `--sandbox`), or `sbx secret set openai` for an API
  key (global by default, or add `--sandbox <name>` for this project only).
- Shell: no model-provider login is needed unless the user installs one.
- Other built-in agents: use their agent page rather than guessing the
  service name. For GitHub access, the docs commonly use
  `sbx secret set github --command 'gh auth token'`; the user runs it, and
  the command resolves on the host.

For a credential the sandbox needs before it can run, explain the scope
before asking the user to run the command:

- `sbx secret set SERVICE` is **global by default**, so every sandbox can
  use it. Offer `sbx secret set SERVICE --sandbox SANDBOX_NAME` for an API
  key when only this project's sandbox should receive it. Use the sandbox
  name you will create in step 7; if it does not exist yet, give the user
  the exact scoped command to run after creation, or ask them to confirm
  they want global scope.
- **OAuth credentials are global-only.** `sbx secret set openai --oauth`
  stores a global OAuth credential; do not suggest `--sandbox` with
  `--oauth`. If the user needs a project-scoped OpenAI credential, offer
  an API key with `--sandbox` instead.
- `sbx secret ls --json` shows whether a credential is configured, not
  whether it is valid or usable by the agent. Report "credential configured"
  rather than "authentication verified" unless a real auth check (such as
  the agent's auth status or a successful model call) succeeds. Never print
  the secret value.

For Claude subscription `/login`, do **not** require an `anthropic` secret.
Create the sandbox first, then tell the user to attach with
`sbx run --name <sandbox>` and run `/login` inside Claude Code. That browser
step happens after sandbox creation and is the user's action. The same
create-then-login pattern applies to any agent whose docs explicitly put
OAuth inside the sandbox.

For Codex OAuth, the user runs `sbx secret set openai --oauth` on the host
before creation. Do not open the browser or wait on the callback yourself.

If a required pre-creation credential is still missing, stop before creating
the target sandbox and report the exact command. A disposable `shell`
smoke test may verify the host while the target agent's auth step remains
with the user.

### 6. Choose the project and workspace mode

Resolve the project directory before creation. For Git projects, briefly
contrast the modes and explain the choice in terms of the user's workflow.

- **Bind mount (default):** the agent edits the working tree directly; the
  user reviews a normal Git diff. Best when the user wants hands-on review.
- **Clone mode (`--clone`):** the agent gets a private in-container clone;
  the host tree stays read-only and commits come back through
  `git fetch sandbox-<name>`. Use it for isolated or parallel work. Before
  creating it, state all four preconditions to the user:
  1. an explicit workspace path is required (do not rely on the current
     directory);
  2. that path must be inside a real Git repository;
  3. it must not be a linked worktree; and
  4. `.git` must be a real directory, not a file/submodule pointer.

  Also state the removal warning before creation: removing a clone-mode
  sandbox discards every commit not fetched or pushed first.

For non-Git projects use a bind mount. Reserve clone prerequisites and
fetch-back instructions for users considering or using clone mode.

Mention extra read-only reference workspaces only if useful, and never mount a
credentials file as a way to "hide" it — read-only blocks writes, not reads.

Use a descriptive, collision-resistant sandbox name. Include a per-run
component derived from the workspace path or a random suffix; never use a
fixed name such as `acme-api-claude-smoke-YYYYMMDD` that another concurrent
run could reuse. Do not use `default`, and do not silently reuse an existing
sandbox that belongs to another task; inspect with `sbx ls --json` first.
Before removing a sandbox, confirm its name and workspace path match what you
created. If a create returns 409, inspect `sbx ls --json` and verify the
workspace before reusing or removing anything; never remove a sandbox you
cannot positively identify as yours.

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
- `sbx exec <name> ...` sees the project files. If applicable, check a relevant
  tool or runtime version **inside the sandbox** against the project's
  requirements. File visibility alone does not prove the project can run.
  If a required tool is missing or incompatible, pair the finding with a
  reusable fix. Suggest a kit follow-up with `docker-sandboxes-kits`;
  don't install dependencies, create a kit or apply one during onboarding.
- For a pre-creation credential, `sbx secret ls --json` shows the expected
  service as configured at the intended scope. This proves configuration,
  not a successful model request. For an in-sandbox OAuth flow such as
  Claude Code `/login`, the sandbox exists and the user has been told to
  complete login; do not claim the agent is authenticated until they have.
- Do not report setup as fully authenticated when the credential is only
  configured, the user has not completed a required login, or a live auth
  check has not run. Say exactly what remains for the user.

### Handoff

Keep the final answer short. Even when blocked, cover these points in the
answer itself, not just in tool output:

- **Status:** Use this line with actual results, including for repairs:
  `authentication`: <Docker sign-in status>; `global-network-policy`:
  <policy status>; agent login: <status>. Mark skipped checks unknown.
  Explicitly say Docker sign-in and agent authentication are separate;
  give the agent's status and the exact user-run login command if needed.
  For Codex, `sbx secret set openai --oauth` is global-only; API keys are
  global by default or scoped with `--sandbox <name>`. Storing a credential
  does not grant network access; `sbx policy` controls egress.
- **Workspace:** Give the actual unique name, absolute project path and why
  the mode fits. For clones, say the host tree is read-only to the agent,
  list all four prerequisites and show how to fetch before removal; warn
  that removal discards unfetched commits.
- **Readiness:** Name the required tool/version and what you verified or
  couldn't check. For a missing build tool, suggest a reusable kit as a
  follow-up, not a prerequisite.
- **Next step:** Give the attach command or, if blocked, the fix and the
  exact `sbx create` command to use afterward. For a requested
  smoke test, provide exact `sbx create`, `sbx ls --json`,
  `sbx exec` and `sbx rm` commands if blocked. Use the same concrete name
  and resolved path throughout, never placeholders.

### Troubleshooting by symptom

| Symptom | Likely check | Safe next step |
|---|---|---|
| `sbx: command not found` | CLI absent or `PATH` not refreshed | Reopen the shell; if still absent, rerun the documented install. |
| Hypervisor/KVM error | Host vs restricted shell, KVM group, nested virtualization | Confirm on the host before recommending changes. |
| Daemon unreachable | Check host status with `sbx daemon status` | If stopped, use `sbx daemon start --detach` and recheck; don't restart a healthy daemon. |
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