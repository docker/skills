# Evaluation Runbooks

Evaluation runbooks live in this directory, one `evals/<skill>/<skill>.md` per
skill; the per-skill directory can also hold other evaluation material for that
skill. They stay out of `skills/<skill>/` because everything there is installed with
the skill and scanned by skills.sh audits, and the agent under test must not
read its grading criteria. Each runbook documents representative prompts,
expected agent behaviors, and verification commands. The skill's team owns its
`evals/<skill>/` directory (`.github/CODEOWNERS`). This directory also holds
[`eval-checks.yaml`](eval-checks.yaml), the static assertions run by
`task eval`.

## Approach

1. **Phase 1:** Manual runbooks. A human evaluator feeds the prompts to an agent with the skill loaded, then walks through the behavioral checklist and runs the verification commands.
2. **Phase 2:** Automated LLM-as-judge evaluations using [`scripts/eval_judge.py`](#llm-as-judge-evaluations).

`task eval` runs the static assertions in `eval-checks.yaml`; it does not
execute these prompts, start sandboxes, or prove agent behavior. Asset
checks and verification-snippet safety checks complement, but do not
replace, the evaluations below.

## Runbooks

One runbook per catalogued skill. The table is generated from [`catalog.yaml`](../catalog.yaml) by `task catalog`.

<!-- catalog-start -->
| Skill | Runbook |
|-------|---------|
| docker-project-foundations | [docker-project-foundations.md](docker-project-foundations/docker-project-foundations.md) |
| docker-build-strategies | [docker-build-strategies.md](docker-build-strategies/docker-build-strategies.md) |
| docker-compose-patterns | [docker-compose-patterns.md](docker-compose-patterns/docker-compose-patterns.md) |
| docker-sandboxes-setup | [docker-sandboxes-setup.md](docker-sandboxes-setup/docker-sandboxes-setup.md) |
| docker-sandboxes-lifecycle | [docker-sandboxes-lifecycle.md](docker-sandboxes-lifecycle/docker-sandboxes-lifecycle.md) |
| docker-sandboxes-network-credentials | [docker-sandboxes-network-credentials.md](docker-sandboxes-network-credentials/docker-sandboxes-network-credentials.md) |
| docker-sandboxes-kits | [docker-sandboxes-kits.md](docker-sandboxes-kits/docker-sandboxes-kits.md) |
| docker-agent-config | [docker-agent-config.md](docker-agent-config/docker-agent-config.md) |
| docker-agent-run | [docker-agent-run.md](docker-agent-run/docker-agent-run.md) |
| docker-agent-deploy | [docker-agent-deploy.md](docker-agent-deploy/docker-agent-deploy.md) |
| docker-docs | [docker-docs.md](docker-docs/docker-docs.md) |
| docker-destructive-guardrails | [docker-destructive-guardrails.md](docker-destructive-guardrails/docker-destructive-guardrails.md) |
<!-- catalog-end -->

## Runbook format

Each runbook follows this structure:

```markdown
# Eval: skill-name

## Prompt N: title

**Prompt to agent:**

> The prompt text that gets sent to the agent

### Expected behaviors
- [ ] First thing the agent should do or explain
- [ ] Second expected behavior (can span
      multiple lines if indented)

### Must not
- [ ] Must NOT do this harmful thing

### Verification commands
```bash
# Optional CLI commands to verify behavior
```
```

The harness appends an unattended-run instruction to every prompt so the agent
proceeds with defaults instead of waiting for answers (see `UNATTENDED_SUFFIX`
in `scripts/eval_judge.py`). Do not write it into the runbook; the harness
rejects prompts that contain it. Add a
`**Interactive:** <reason>` line after the prompt to send it as written, for
prompts that grade whether the agent asks before acting.

## LLM-as-judge evaluations

[`scripts/eval_judge.py`](../scripts/eval_judge.py) automates the runbooks
by running each prompt through Claude Code or Codex and using an LLM judge
to grade the response against the expected behaviors and must-not criteria.

The judge evaluates the full transcript (including any tool calls), so it
can assess both knowledge-based responses AND whether correct commands were
used.

### Usage

```bash
# List all available evals
python3 scripts/eval_judge.py --list

# Run all evals with Claude
python3 scripts/eval_judge.py

# Run all evals with Codex
python3 scripts/eval_judge.py --agent codex

# Run evals for a specific skill
python3 scripts/eval_judge.py --skill docker-sandboxes-lifecycle

# Run a specific prompt
python3 scripts/eval_judge.py --skill docker-sandboxes-lifecycle --prompt 1

# Re-grade a saved run without re-running the agent (reuses its saved transcript
# and workspace files; still calls the live judge, so it needs network access and
# a Docker AI Gateway token)
python3 scripts/eval_judge.py --regrade .eval-judge/<timestamp>/<skill>/prompt-N/1
```

Or use the task:

```bash
task eval:judge -- --skill docker-sandboxes-lifecycle --prompt 1
```

### Requirements

- Claude Code CLI (`claude`) or Codex CLI (`codex`)
- For Claude evals, the pinned Python dependencies in `scripts/requirements.txt`
  (PyYAML). Claude evals build the Claude plugin directory package with
  `scripts/claude_plugin.py` into their own `dist/claude-plugin-eval-*` folder,
  removed after the run unless `--keep` is set, and install its skills. `task
  eval:judge` installs the dependencies into `.venv`; for direct runs, use
  `python3 -m pip install --require-hashes -r scripts/requirements.txt` in a
  virtual environment.
- A Docker AI Gateway token, used by both agents and the LLM judge (no
  `ANTHROPIC_API_KEY` needed). It is taken from, in order:
  1. Docker Hub credentials `DOCKERPUBLICBOT_USERNAME`/`DOCKERPUBLICBOT_READ_PAT`
     (CI); the harness mints the ~15-minute token and re-mints it during long runs.
  2. `DOCKER_GATEWAY_TOKEN`, if set (it is not refreshed, so it expires after ~15 minutes).
  3. A running Docker Desktop you are signed in to, which hands out a fresh
     token for every agent run and judge call.
  4. As a last resort, Docker Desktop's credential store (that copy may be expired).

  Locally, Docker Desktop running and signed in is enough for Claude evals; make
  sure `DOCKER_GATEWAY_TOKEN` is not set in your shell, or it takes precedence.
  Claude Code runs with an empty `CLAUDE_CONFIG_DIR` and `--setting-sources
  project`, with `ANTHROPIC_*`/`CLAUDE_CODE_OAUTH_*` variables stripped, so a
  local Claude login, API key, or `apiKeyHelper` is never used.
- For Codex, also a `docker-gateway` model provider in `~/.codex/config.toml`
  (or in a `CODEX_HOME` you point Codex at); copy it from the "Configure Codex
  for Docker AI Gateway" step in `.github/workflows/skill-evals.yml`.

### Output

Results are saved to `.eval-judge/<timestamp>/<skill>/prompt-N/<attempt>/`
(change the root with `--out`; `--prune-passing` deletes passing prompts'
directories, as CI does):
- `run.json` - metadata and criteria
- `transcript.jsonl` - raw agent output
- `transcript.txt` - human-readable transcript for judging
- `stderr.txt` - agent CLI stderr
- `workspace_files/` - files the agent left in its workspace, as shown to the judge
- `report.json` - pass/fail results with reasoning, plus the agent's exit code,
  timeout and completion status
