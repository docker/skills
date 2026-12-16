# Changelog

All notable distribution changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
for distribution releases.

## [Unreleased]

### Added

- `docker-sandboxes-setup` (experimental): an idempotent, human-in-the-loop
  onboarding skill that takes a developer from an existing project to a
  verified local `sbx` sandbox. It covers prerequisites, install handoff,
  Docker sign-in, one-time policy initialization, agent authentication,
  workspace choice and project readiness checks. It flags missing tools
  for kit follow-up without provisioning kits during onboarding and gives
  concrete next steps when a host prerequisite blocks creation. The
  adjacent sandbox skills now route first-time setup here. Includes an eval
  runbook, discovery cases, and static setup-safety checks.

- Positive skill-discovery cases for `docker-docs` and
  `docker-destructive-guardrails`: three each, with every guardrails prompt
  phrased as a what/which question so a live bypassed-approvals run never
  executes a destructive command. Five of six pass live Codex runs; the
  force-remove risk prompt is kept as a known-failing under-invocation
  measurement.

- Positive skill-discovery cases for the Docker Agent skills: three each for
  `docker-agent-config`, `docker-agent-deploy`, and `docker-agent-run`,
  including the oblique phrasings their descriptions promise to catch. All
  nine pass live Codex runs.

- Positive skill-discovery cases for the Docker Sandboxes skills: three each
  for `docker-sandboxes-lifecycle`, `docker-sandboxes-network-credentials`,
  and `docker-sandboxes-kits`, including the oblique phrasings their
  descriptions promise to catch, phrased so a live run never removes host
  resources. All nine pass live Codex runs.

- Positive skill-discovery cases for the compose/build skills: three each for
  `docker-project-foundations`, `docker-compose-patterns`, and
  `docker-build-strategies`, including the oblique phrasings their
  descriptions promise to catch. Live Codex rates are recorded in the pull
  request; two short generic prompts are kept as known-failing measurements
  of a real under-invocation gap rather than reworded to pass.

- Seed skill-discovery datasets: 20 boundary-negative cases across the 11
  catalogued skills and one shared out-of-domain case, adapted from a
  community negative-control contribution (docker/skills#152 author's
  evaluation experiments). Quoted routing text was re-anchored verbatim to
  current `SKILL.md` content and hashes recomputed; one meta-prompt case was
  dropped.

- A skill-discovery evaluation mode measures whether harnesses route prompts
  to the right skill. Datasets live at `evals/<skill-id>/discovery.json`
  (schema `discovery/v1`) with positive, boundary-negative, and out-of-domain
  cases; grading is deterministic from agent transcripts (Claude `Skill` tool
  events, Codex `command_execution` skill reads — verified against codex-cli
  0.174.0), with no LLM judge. `task discovery:check` validates datasets and
  self-tests the grader offline (runs in `task ci`); `task eval:discovery` runs
  the opt-in live evaluation. Cases record the sha256 of the target skill's
  frontmatter description: offline validation warns when routing text changed
  since review, and live runs refuse stale cases. Pull requests that change a
  skill's routing text must review its discovery cases in the same change.

- Added the experimental `docker-docs` skill. It answers questions about any
  Docker product from current, cited Docker Docs pages. It uses the Docker docs
  MCP search tool when one is available. Otherwise it falls back to
  `docs.docker.com/llms.txt` and per-page Markdown. A product map covers Docker
  Sandboxes, cloud sandboxes, DHI, Docker Agent, Model Runner, MCP Toolkit, and
  account, admin, and billing docs.
- The plugin now registers the remote Docker docs MCP server
  (`https://ai-backend-service.docker.com/mcp`) for Claude Code, Codex, Cursor,
  GitHub Copilot CLI, and Gemini CLI installations.
- A daily, manually triggerable `sbx CLI drift` workflow checks the Docker
  Sandboxes skills and the public Docker Sandboxes docs against the `--help` of
  the latest `sbx` release, using an LLM through the Docker AI Gateway. It logs
  each incoherence and fails when any is found; hidden commands and flags, and
  findings whose quotes are not in the sources, are logged but ignored.

### Fixed

- `docker-sandboxes-lifecycle` now distinguishes old stopped sandboxes from
  all stopped sandboxes and directs API keys to the credential store instead
  of read-only mounts.
- The daily `sbx CLI drift` check now uses the same maintained Claude Sonnet
  5.5 model pin and adaptive-thinking request shape as the current API. Its
  previous retired model and `enabled`/`budget_tokens` request both failed
  before any skill or docs page was checked. A fail-fast connectivity probe
  now turns a future model/API-contract break into one actionable error
  instead of a batch of unchecked pages.
- `docker-sandboxes-lifecycle` 0.1.3,
  `docker-sandboxes-network-credentials` 0.2.2,
  `docker-destructive-guardrails` 0.1.1, and `docker-sandboxes-kits` 1.0.9
  correct the drift the repaired check found against sbx v0.56.0: `sbx rm`
  removes the Git remote it added, direct network connections also check CIDR
  rules for the resolved IP, `sbx policy reset` restarts the daemon
  immediately while stopping running sandboxes, and v3 kit publishing uses
  Buildx rather than `sbx kit push`.
- Live sandbox evals now share one explicit `sbx` baseline, currently
  v0.56.0, instead of the retired 0.50.1 pin in each agent job. The
  `docker-sandboxes-lifecycle` skill is aligned with that CLI: current
  built-in agent names, `--detach`, `sbx port publish/ls/unpublish`, the
  supported `sbx exec` flags, and `sbx prune --filter until=...`. The
  daily drift check and automated stable-pin upgrades remain separate.
- `docker-build-strategies` 0.1.5: the verification runbook's `ARG`/`ENV`
  credential checks print only line numbers, and the built-image backstop counts
  credential-like assignments in `docker history` instead of printing every
  layer command, so a value that already leaked is not echoed into the agent's
  context. The backstop still reports credential files copied into any layer,
  including base-image and legacy-builder layers, lists `ENV` variable names
  without values, also counts URLs with an embedded password, and fails instead
  of passing when the history cannot be read.
- `docker-sandboxes-network-credentials` 0.1.5: the verification runbook uses a
  random, never-printed `TEST_SECRET` instead of literal test tokens, and
  checks that `sbx secret ls` does not reveal it without printing the value. A
  failed or empty listing is reported as a failure, not as redacted.
- The `docker-sandboxes-network-credentials` skill now states the OAuth
  passthrough exception and the global-by-default secret scope directly in the
  primary `sbx secret set` guidance, and its evaluation runbook's credential
  prompt requires both qualifications: agents must not claim unconditionally
  that a sandbox can never see a raw token, and must note that `--sandbox NAME`
  scopes an otherwise global service secret (#152).
- Live Claude evals now run against the Claude plugin directory package,
  built fresh into `dist/claude-plugin`, instead of the canonical skills. Claude
  and Codex eval workspaces no longer include the skills' `evals/` grading
  runbooks, which the agent under test could read.
- Live evals now pin Claude Sonnet 5.5 (`claude-sonnet-5-5`) for both the
  Claude agent under test and the LLM judge, replacing the `sonnet` alias and
  Claude Sonnet 4.5. The judge constrains its reply with a JSON schema
  (structured outputs) instead of an assistant-message prefill, which Sonnet
  5.5 rejects.
- Live skill eval cleanup no longer treats a failed resource listing as empty,
  and force-removes only resources created during the run that the agent's
  own CLI calls named or the scenario declares in `cleanup.owned_names`, so a
  failed `sbx ls` or a concurrently created sandbox is never removed.

- Kit verification examples preserve the parent working directory, compare
  complete tool versions literally, audit only manifest-referenced layers
  without hiding read failures, and remove a test builder only after this
  session successfully created it. Regression tests exercise these failure paths.

- Image inventory now matches the case-sensitive Compose `image:` key rather
  than treating recorded CLI `Image:` labels as public image references.
  Regression tests retain scanning of real image syntax in plain-text examples.

### Removed

- Removed the experimental `docker-sandboxes-env` skill and its evaluation
  runbook. The kit-reference rules it held now live in `docker-sandboxes-kits`.
  No skill in this catalog owns the rest of `sbxenv.yaml`; `docker-docs`
  answers those questions from the Docker Docs environment files page.

### Changed

- The Claude plugin directory now reads a package published to the root of the
  `claude-plugin` branch instead of this whole repository, whose tooling its
  file policy refuses. `scripts/claude_plugin.py` (`task claude:build`) builds
  the package from `skills/`: it leaves out `evals/`, `scripts/`, and Codex
  `agents/` metadata, adds a `.txt` suffix to asset templates such as
  `Dockerfile.go` and `compose-dev.yaml`, declares the Docker docs MCP server
  inline, and generates a README. CI validates the package on every pull
  request, and the `Claude plugin` workflow pushes it from `main` when it
  changes. The `docker/skills` marketplace and other distributions are
  unchanged.
- `docker-sandboxes-network-credentials` 0.1.2, `docker-agent-deploy` 0.1.2,
  `docker-build-strategies` 0.1.4, and `docker-project-foundations` 0.2.4
  examples use placeholders such as `YOUR_REGISTRY_TOKEN` and
  `<path-to-.npmrc>` instead of reading credentials from the user's
  environment, home directory, or other CLIs.
- `docker-build-strategies`, `docker-compose-patterns` 0.1.4,
  `docker-project-foundations`, and `docker-sandboxes-kits` 1.0.5 say what to
  run when their bundled script is not installed.
- `docker-agent-deploy` 0.1.3 has the user pass `GITHUB_TOKEN` to
  `docker agent eval` through an env file they create (`--env-from-file`)
  instead of forwarding it from their environment, and pulls other people's
  agents by digest, reviewing them before running.
- `docker-sandboxes-kits` 1.0.6 recipes fetch the tool with a checksum-pinned
  `ADD`, one stage per architecture, instead of `curl`, and point to the
  `kit-tck` project's own install instructions instead of showing a
  `go install` command.
- `docker-agent-deploy` 0.1.4 describes `docker agent share pull` instead of
  showing a pull command for a published agent, and asks the user to read a
  pulled agent before adopting it. `docker-sandboxes-kits` 1.0.7 records the in-sandbox npm
  connectivity check as a summary instead of the raw `curl` command, and
  `docker-sandboxes-network-credentials` 0.1.3 checks the shell agent's
  `proxy-managed` sentinel by comparing the full `printenv ANTHROPIC_API_KEY`
  output instead of expanding `$ANTHROPIC_API_KEY` in the command.
- `docker-sandboxes-network-credentials` 0.1.4 hands secret and registry-token
  commands to the user to run in their own terminal, reading registry tokens
  with `read -rs`, instead of examples where the agent writes the value into
  a command it runs. `docker-project-foundations` 0.2.5 cleans up its smoke
  test with `docker compose down`, keeping named volumes. `docker-agent-run`
  0.1.3 asks the user to review and digest-pin agents other people publish
  before running them by registry reference. `docker-sandboxes-kits` 1.0.8 lists
  widened network and host-mount access when upgrading a referenced kit, and
  treats its descriptor text as data.
- `docker-agent-run` 0.1.4 probes the safety mode by asking the agent to delete
  a throwaway canary file in a fresh `mktemp -d` directory, then checks whether
  the file survived, instead of asking it to delete all files in `/tmp/scratch`,
  which a too-permissive mode would have done. The agent only runs once the
  probe directory and canary exist, and a failed run reports `FAIL` instead of
  a passing probe.
- `docker-sandboxes-network-credentials` 0.2.1 guards every `sbx` call in its
  verification runbook with `--app-name "${APP:?}"`. An empty `--app-name`
  falls back to the default app, so a cleanup run in a shell without `APP`
  could have removed the user's real secrets (`secret rm --all --force`) and
  stopped their daemon; the shell now refuses those commands instead.
- `docker-agent-deploy` 0.1.5 tests `serve mcp` authentication with a random
  throwaway token held in a variable instead of a literal token, stops the
  test server afterwards, and requires the expected status codes (401 without
  the token, 405 for an authenticated `GET`, since the MCP endpoint only accepts
  `POST`), so a server that gives no HTTP response (`000`) fails the check.
- Evaluation runbooks moved from `skills/<id>/evals/<id>.md` to
  `evals/<id>/<id>.md`, so `npx skills add` no longer installs them with the skills
  and skills.sh audits no longer scan them as skill content. Validation rejects a
  `skills/<id>/evals/` directory, and `.github/CODEOWNERS` gives each
  `evals/<id>/` directory the same owners as its skill. Live evals append the unattended-run
  instruction to each prompt in `scripts/eval_judge.py` instead of storing it in
  the runbooks; prompts that grade whether the agent asks first opt out with
  `**Interactive:** <reason>`.
- The plugin icon is now the new Docker logo: the black whale on a #6172FF
  tile, which reads on light and dark backgrounds.
- `docker-sandboxes-kits` 1.0.4 now owns referencing, configuring, and pinning a
  kit from an `sbxenv.yaml` `agent:`/`kits:` entry. A new
  `references/sbxenv-kit-references.md` covers reference shapes, handles,
  create-phase args, `kit.allowedSources`, the capability-to-field mapping
  (`bindings:`, `mounts:`, `ports:`), and why a clean `sbx env plan` is not
  proof that a kit exists or installs. It adds evaluation Prompt 8.
- `docker-sandboxes-lifecycle` 0.1.1, `docker-sandboxes-network-credentials`
  0.1.1, and `docker-docs` 0.2.0 route `sbxenv.yaml` questions to `docker-docs`
  and kit references to `docker-sandboxes-kits` instead of the removed skill.
  The `docker-docs` product map lists `sbxenv.yaml`, `sbx env`, and `sbx mcp`
  as Docker Sandboxes terms.
- `docker-sandboxes-kits` 1.0.3 adds pinned public source/spec links, separates
  untested runtime scope from verified claims, and records live build/layout verification (19
  conformance checks passed), strict-decoding rejection, and scoped cleanup.
  Source review of `sbx v0.50.1` confirms normal inspect and validate configure
  a v3 builder; offline rejection is intentional and is not an auth workaround.
  Authenticated runtime testing now passes with optional explanatory context
  (v0.50.1 rejects required `agent-context@2`); the network request remains
  required. Recorded successful composition, policy check and HTTP 200, plus
  original failures, the workload-name workaround and scoped cleanup.

- `docker-sandboxes-kits` (experimental) now covers v3 kit descriptors only and
  was versioned 1.0.3 for the major routing change and verification fixes (now 1.0.4; see above). It teaches the v3 workflow
  (`# syntax=docker/sandbox-kit:3`, workload or mixin, typed capabilities,
  `docker buildx`, `kit-tck`, `sbx kit inspect`, publishing and signing), with
  recipes, a complete declaration-only mixin asset, and a v3 verification
  runbook. The earlier legacy v2 `spec.yaml` (`schemaVersion: "2"`) guidance,
  assets, and `sbx kit` command references were removed as a routing decision;
  this is not a product deprecation announcement. The skill offers a new v3
  descriptor instead. `sbx kit validate`
  is not a substitute for conformance or runtime verification. Its evaluation
  runbook and checks cover v3 only, and its
  provenance lists the v3 claims that still need public evidence. The
  `migrate-kit-to-v3` skill named by the v3 source is not part of this catalog.

## [0.3.1] - 2026-09-29

### Added

- Added a separate external HTTPS link checker for advisory pull-request URL checks
  and weekly full sweeps, with an opt-in live-network Task command. Pull-request
  checks include repeated URLs added on new lines; HTTPS requests connect only to
  vetted public addresses and warn rather than bypass configured proxies.
  A new distribution version's unpublished compare and release-tag links in the
  changelog are reported as notices only for unredirected 404s in PR checks.
- Added offline inventory and opt-in live validation for actionable public
  container image tags in skill and eval examples, including implicit `latest`
  for untagged references. Docker Hub and gcr.io manifests are checked for
  linux/amd64 and linux/arm64. Advisory PR checks inspect new references,
  while weekly/manual full sweeps report failures.
- Expanded the README with client-specific installation commands, experimental
  Docker Sandboxes installation, manual-copy guidance, and release pinning and
  update options. The README remains self-contained and records canonical
  Docker Docs links for each distribution surface.

### Changed

- Replaced obsolete Docker Agent documentation and Claude Code schema links,
  and removed the unavailable Docker Sandboxes source repository link from the
  generated skill catalog.
- Reorganized the README around skill discovery, installation, published
  distribution surfaces, release channels, and local development. The catalog
  continues to generate the skill table and published-surface inventory.
- `docker-build-strategies` now recommends BuildKit cache mounts for `apt`/`apk`
  package installs instead of cleaning up the cache in the same `RUN` layer,
  and bind-mounting dependency manifests (`package.json`, `go.mod`,
  `requirements.txt`) into install steps instead of `COPY`-ing them, for
  install commands that don't rewrite the manifest.
- `docker-agent-config` and `docker-agent-run` routing notes describe evaluation
  work by its sessions and `--baseline` regression gates; routing to
  `docker-agent-deploy` is unchanged.

### Fixed

- `docker-build-strategies`, `docker-compose-patterns`, and
  `docker-project-foundations` now tell agents to resolve bundled verification
  scripts under the skill directory and run them from the project root, with a
  fallback to the equivalent commands when that directory is unknown. The
  previous `bash scripts/<script>` instruction failed from the project when the
  skill was installed elsewhere, and running it from the skill directory checked
  the wrong folder.
- Added Claude marketplace classification for Docker development skills and removed
  the deprecated `category` field from both the Claude plugin manifest and its
  marketplace entry.
- Added a square, undistorted Docker mark icon to the Claude plugin manifest to
  resolve marketplace `ICON_MISSING` warnings, using a plain SVG path compatible
  with marketplace icon validation.
- Added Docker homepage, Docker Docs, GitHub issues support, privacy policy, and
  terms of use links to the Claude plugin manifest so the directory listing no
  longer infers documentation from the README. The Claude marketplace entry's
  homepage now matches.
- Corrected the Compose evaluation's Postgres and Redis health verification to
  inspect container IDs from `docker compose ps -q` with `docker inspect`.
- Corrected the Compose healthcheck sidecar and project-structure examples to
  use published curl and Prometheus image tags.
- Corrected `docker-build-strategies` SSH build guidance: examples list the
  forwarded agent's keys with `ssh-add -l` instead of starting an agent with
  `ssh-agent -s`, explain how to expose only the build's key, and note that
  BuildKit rejects passphrase-protected key files passed with `--ssh`. The
  `ssh-keyscan` note no longer claims the host key is pinned, the Alpine cache
  citation moved to the layer-caching reference, and example Dockerfiles use a
  placeholder OCI source label. The skill's evaluation runbook, deterministic
  checks, and verification runbook now cover private Git access over SSH.

## [0.3.0] - 2026-09-23

### Changed

- Moved installation documentation to Docker Docs and retired this repository's
  Hugo site, GitHub Pages workflows, and site-specific checks. Catalog-generated
  installation links now target Docker Docs; Antigravity installation is documented
  there through the skills CLI or manual copy, not a dedicated plugin.
- The catalog now generates a published-surface inventory, validates that every
  plugin manifest maps exactly once, and synchronizes its description across
  plugin manifests.
- Tightened `docker-project-foundations` development Compose defaults: application
  and optional Postgres host access use loopback, while unauthenticated Redis stays
  on the Compose network; the development-only password fallback and `.env`
  override are now explicit.

## [0.2.0] - 2026-09-22

### Added

- OpenSSF Scorecard result publication and README badge.
- Release-tag badge and standards compatibility documentation.
- Release notes for distribution changes.
- Repository-native release preparation for distribution versions, changelog
  rotation, and generated catalog files.
- Deterministic skill-content risk checks and repository hygiene validation.
- Pull request DCO enforcement for every non-merge commit.

### Changed

- Replaced the license file with the canonical Apache License 2.0 text.
- Distribution release pull requests may update this changelog alongside the
  catalog and generated distribution outputs.
- Repository link validation now checks this changelog.
- CI installs fully hash-pinned PyYAML dependencies.

## [0.1.0] - 2026-09-22

### Added

- Docker-authored skills for Dockerfile and image builds, Compose, Docker Agent,
  and Docker Sandboxes.
- Cross-agent discovery paths, plugin manifests, and a `skills` CLI index.
- Catalog-driven product grouping, installation guidance, evaluation runbooks,
  deterministic validation, and repository documentation checks.
- CI, rolling edge image publication, and automated draft release creation with
  immutable version tags and image provenance checks.

### Changed

- Skills trigger directly from their own descriptions rather than through a
  repository-wide router skill.

[Unreleased]: https://github.com/docker/skills/compare/v0.3.1...HEAD
[0.3.1]: https://github.com/docker/skills/releases/tag/v0.3.1
[0.3.0]: https://github.com/docker/skills/releases/tag/v0.3.0
[0.2.0]: https://github.com/docker/skills/releases/tag/v0.2.0
[0.1.0]: https://github.com/docker/skills/releases/tag/v0.1.0
