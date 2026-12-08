#!/usr/bin/env python3
"""Shared live-agent runner layer for skill evaluations.

This module is a thin facade over the runner plumbing that lives in
scripts/eval_judge.py (gateway tokens, Claude plugin packaging, agent
command/environment construction). It exists so that other evaluation
modes (scripts/eval_discovery.py) can run agents without importing any
LLM-as-judge grading logic, and without moving code out of eval_judge.py
(whose behavior and tests must stay unchanged).

Everything here is deterministic apart from the live agent subprocess
itself; no function performs network access except run_agent_once (the
agent run) and the re-exported gateway-token helpers.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import eval_judge as _judge

REPO_ROOT = _judge.REPO_ROOT
SKILLS_ROOT = _judge.SKILLS_ROOT
DEFAULT_LIMITS = _judge.DEFAULT_LIMITS
SONNET_MODEL = _judge.SONNET_MODEL
CODEX_DEFAULT_MODEL = "gpt-6-luna"

# Re-exported runner helpers (bodies stay in eval_judge.py).
build_claude_package = _judge.build_claude_package
get_docker_gateway_token = _judge.get_docker_gateway_token
refresh_docker_gateway_token = _judge.refresh_docker_gateway_token


def prepare_discovery_workspace(agent: str, skills_root: Path | None = None) -> Path:
    """Create an isolated workspace with every skill installed.

    Discovery measures the harness choosing among all catalogued skills, so
    unlike behavior evals there is no per-prompt fixture set: the workspace
    is a minimal empty project plus the full skills directory for the agent
    (.claude/skills for Claude, .agents/skills for Codex). Returns the
    workspace root; the caller removes it.
    """
    root = Path(tempfile.mkdtemp(prefix="discovery-"))
    workspace = root / "workspace"
    workspace.mkdir()
    (workspace / "README.md").write_text(
        "# Project Workspace\n\nThis is an empty project workspace.\n"
    )
    skills_dir = workspace / (".agents" if agent == "codex" else ".claude") / "skills"
    skills_dir.mkdir(parents=True)
    for skill in sorted((skills_root or SKILLS_ROOT).iterdir()):
        if skill.is_dir() and not skill.name.startswith("."):
            # Keep grading artifacts away from the agent under test.
            shutil.copytree(skill, skills_dir / skill.name, ignore=shutil.ignore_patterns("evals"))
    return root


def build_agent_command(agent: str, prompt: str, model: str | None = None,
                        agent_bin: str | None = None) -> list[str]:
    """Build the agent CLI invocation, mirroring eval_judge's runner."""
    if agent == "codex":
        cmd = [
            agent_bin or "codex", "exec",
            "--json",
            "--dangerously-bypass-approvals-and-sandbox",
            "--ephemeral",
            prompt,
        ]
        cmd += ["--model", model or CODEX_DEFAULT_MODEL]
    else:
        cmd = [
            agent_bin or "claude", "-p", prompt,
            "--output-format", "stream-json", "--verbose",
            # Skip user/local settings so a personal apiKeyHelper or
            # ANTHROPIC_BASE_URL cannot override the gateway credentials.
            "--setting-sources", "project",
            "--permission-mode", "dontAsk",
            "--allowedTools", "Skill", "Read", "Glob", "Grep", "Bash", "Write", "Edit",
            "--disallowedTools", "WebFetch", "WebSearch", "Task",
            "--max-turns", str(DEFAULT_LIMITS["max_turns"]),
            "--max-budget-usd", str(DEFAULT_LIMITS["max_budget_usd"]),
        ]
        cmd += ["--model", model or SONNET_MODEL]
    return cmd


def build_agent_env(agent: str, root: Path) -> dict[str, str]:
    """Build the agent environment: gateway-only credentials, no local auth."""
    refresh_docker_gateway_token()
    env = {k: v for k, v in os.environ.items()
           if v and k not in _judge.HUB_CREDENTIAL_VARS}
    env["DOCKER_GATEWAY_TOKEN"] = get_docker_gateway_token()
    if agent == "claude":
        env = {k: v for k, v in env.items()
               if not k.startswith(_judge.CLAUDE_AUTH_ENV_PREFIXES)}
        env["CLAUDE_CONFIG_DIR"] = str(root / "claude-config")
        env["ANTHROPIC_BASE_URL"] = _judge.GATEWAY_ANTHROPIC_URL
        env["ANTHROPIC_AUTH_TOKEN"] = env["DOCKER_GATEWAY_TOKEN"]
    return env


def completion_error(transcript_path: Path, agent: str,
                     exit_code: int | None, timed_out: bool) -> str | None:
    """Why an agent run did not complete successfully, or None if it did.

    Delegates to eval_judge.agent_completion_error: a zero exit code alone is
    not success; the transcript must also contain the agent's completion event
    (Claude: a non-error result; Codex: turn.completed), so a truncated run
    can never be graded as a routing result.
    """
    result = _judge.AgentRunResult(transcript_text="", workspace_files={},
                                   workspace_path=transcript_path.parent,
                                   exit_code=exit_code, timed_out=timed_out)
    return _judge.agent_completion_error(result, transcript_path, agent)


def run_agent_once(agent: str, prompt: str, run_dir: Path,
                   skills_root: Path | None = None, model: str | None = None,
                   agent_bin: str | None = None) -> tuple[Path, int | None, bool]:
    """Run one agent invocation; return (transcript_path, exit_code, timed_out).

    The workspace is created fresh and removed afterwards; the transcript and
    stderr are retained under run_dir.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    root = prepare_discovery_workspace(agent, skills_root)
    workspace = root / "workspace"
    transcript_path = run_dir / "transcript.jsonl"
    exit_code: int | None = None
    timed_out = False
    try:
        # Command/env construction can fail (e.g. no gateway token); build it
        # inside the cleanup block so a failed setup removes the workspace too.
        cmd = build_agent_command(agent, prompt, model, agent_bin)
        env = build_agent_env(agent, root)
        with open(transcript_path, "w") as out, open(run_dir / "stderr.txt", "w") as err:
            proc = subprocess.run(cmd, cwd=workspace, env=env,
                                  stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                  timeout=DEFAULT_LIMITS["timeout_seconds"], check=False)
            exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return transcript_path, exit_code, timed_out
