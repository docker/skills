# Sources

Runtime instructions in this skill link to these pages rather than copying
their changing command lists. Fetch the current page before giving OS-specific
or agent-specific instructions. Do not treat a page as permission to execute
destructive commands.

## Official Docker Docs

- <https://docs.docker.com/ai/sandboxes/install.md> — OS prerequisites
  (macOS 14+/Apple silicon, Windows 11/x64 and Hypervisor Platform, Ubuntu
  24.04+/KVM and `kvm` group); Homebrew, WinGet, MSI, apt, and release-artifact
  install routes; `sbx login` browser OAuth; headless PAT pointer.
- <https://docs.docker.com/ai/sandboxes/get-started.md> — agent authentication
  prerequisite; `sbx policy init balanced`; `sbx run --name`; current-directory
  bind-mount behavior; first image pull; `sbx ls`, `sbx stop`, `sbx rm`.
- <https://docs.docker.com/ai/sandboxes/usage.md> — workspace modes, `--clone`
  create-time constraints, `--name` reattach, env vars are readable and not
  for secrets, `sbx exec`, and port publishing.
- <https://docs.docker.com/ai/sandboxes/workflows/automation.md> — headless
  `sbx login --username <id> --password-stdin`; PAT Read scope; non-interactive
  workspace and confirmation behavior; `sbx diagnose --format json` stable
  check IDs; `sbx exec` exit codes.
- <https://docs.docker.com/ai/sandboxes/configuration/credentials.md> —
  `sbx secret set`, `--oauth`, `--command`, service/environment mapping,
  global default scope, and proxy injection behavior.
- <https://docs.docker.com/ai/sandboxes/agents/> — documented agent list.
  Per-agent pages cover local auth. The v0.56.0 `sbx run --help` additionally
  lists `claude-bedrock` as a built-in, so include it in the agent choice even
  though the docs index does not have a dedicated page for it:
  - <https://docs.docker.com/ai/sandboxes/agents/claude-code.md> —
    `sbx secret set anthropic` or `/login` for a Claude subscription.
  - <https://docs.docker.com/ai/sandboxes/agents/codex.md> —
    `sbx secret set openai --oauth` or `sbx secret set openai`.
  - <https://docs.docker.com/ai/sandboxes/agents/shell.md> — agent-less
    sandbox for manual setup and tests.
- <https://docs.docker.com/ai/sandboxes/faq.md> — user-level agent config is
  not imported; project-level configuration stays in the project.
- <https://docs.docker.com/ai/governance/local/> — policy presets and
  organization/local policy behavior.

## Local CLI checks and empirical observations

Checked against the v0.56.0 release binary (`sbx version v0.56.0
2b95432640d336c41dba1c8fe465a6d10d5468d`):

- `sbx login --help` — browser OAuth by default; `--username` and
  `--password-stdin` for non-interactive sign-in.
- `sbx diagnose --help` — `--format json`, `--json`, `--upload`; the JSON
  report contains stable check IDs.
- `sbx create --help`, `sbx run --help`, `sbx exec --help` — explicit
  workspace path, `--name`, `--clone`, `--detach`/`-d`, and exec working
  directory behavior.
- `sbx policy init --help` — one-time local presets `allow-all`, `balanced`,
  and `deny-all`; `balanced` is the recommended starting point.
- A fresh isolated `--app-name` initializes its own policy and daemon but
  does **not** inherit the default app's Docker login. Its `authentication`
  diagnostic fails until `sbx --app-name <app> login` completes; create and
  exec then report `not signed in to Docker`. This is why the verification
  runbook requires app-scoped login before creation.

## Explicit boundaries

- Install command text is intentionally not duplicated here. The install
  page is the canonical source and changes independently of this skill.
- This skill has not executed a real install, login, policy init, or agent
  OAuth flow on a clean machine. `checks/verification.md` is an unexecuted
  integration runbook; only offline static checks are run by `task ci`.
- Cloud sandboxes, organization enrollment, and managed-machine policy are
  out of scope; report the current docs' requirements rather than guessing.