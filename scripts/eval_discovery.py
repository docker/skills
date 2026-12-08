#!/usr/bin/env python3
"""Run skill-discovery evaluations: does the harness route a prompt to the
right skill?

Unlike scripts/eval_judge.py this mode has no LLM judge: skill invocation is
read deterministically from agent transcripts. Claude Code surfaces it as
Skill tool_use events (and tool inputs referencing .claude/skills paths);
Codex surfaces it as command_execution items reading
.agents/skills/<id>/SKILL.md (verified against codex 0.174.0 transcripts;
there is no dedicated skill event in `codex exec --json`).

Grading contract (N repetitions per case, default 3):
- positive: the target skill is invoked in at least 2/3 of repetitions.
- boundary-negative: a repetition fails the case when the target skill is
  invoked and the owning skill is never reached in that repetition (reading
  an adjacent skill and ruling it out is correct routing, not a failure);
  the owning skill must be invoked in at least 2/3 of repetitions. Under
  first-skill-selection scope only the first invocation counts and no
  exemption applies.
- out-of-domain: no repetition invokes any catalogued skill.

Stale cases (routing text changed since review) are refused: live results
must never be graded against an outdated routing contract.

Usage:
  eval_discovery.py [--agent claude|codex] [--skill ID] [--case ID]
                    [--repeat N] [--model M] [--out DIR] [--list]
  eval_discovery.py --calibrate   # offline self-test of the grader
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import discovery_schema as ds

POSITIVE_NUM, POSITIVE_DEN = 2, 3  # pass threshold for positives and owners
# A Codex invocation is a successful shell *read* of the skill file: the path
# must be the object of a read-style command, so a command that merely
# mentions the path (echo, ls) does not count as loading the skill.
# A Codex/Bash invocation is a successful shell *read* of skill files: split
# the command into segments (;, &&, ||, |), and in any segment led by a read
# verb collect every SKILL.md operand — one cat can read several skills. A
# segment that merely mentions the path (echo, ls) never loaded the skill.
READ_VERB_RE = re.compile(r"\b(?:cat|head|tail|sed|awk|rg|grep|less|more|bat)\b")
SKILL_FILE_RE = re.compile(r"\.(?:claude|agents)/skills/([a-z0-9][a-z0-9-]*)/SKILL\.md")
COMMAND_SEGMENT_RE = re.compile(r"[;&|]+")
# The Skill tool selects exactly one skill; prefer its likely id fields over
# scanning the whole input, so a skill named in an argument is not credited.
SKILL_INPUT_FIELDS = ("command", "skill", "skillId", "skill_name", "name", "id")


def _skill_reads(command: str, known_ids: set[str]) -> list[str]:
    """Every skill whose SKILL.md is an operand of a read verb in command."""
    found: list[str] = []
    for segment in COMMAND_SEGMENT_RE.split(command):
        if not READ_VERB_RE.search(segment):
            continue
        for match in SKILL_FILE_RE.finditer(segment):
            if match.group(1) in known_ids:
                found.append(match.group(1))
    return found


def _skill_tool_selection(payload: dict, known_ids: set[str]) -> str | None:
    """The single skill a Skill tool_use selected, or None.

    Checks likely id fields in a fixed priority order; falls back to the
    first string value that exactly equals a known id (deterministic dict
    order), never to substring scans of the whole input, so skills named in
    arguments are not credited as selections.
    """
    def normalize(value) -> str | None:
        if not isinstance(value, str):
            return None
        candidate = value.strip()
        if candidate in known_ids:
            return candidate
        tail = candidate.rstrip("/").rsplit("/", 1)[-1]
        return tail if tail in known_ids else None

    for field in SKILL_INPUT_FIELDS:
        matched = normalize(payload.get(field))
        if matched:
            return matched
    for value in payload.values():
        matched = normalize(value)
        if matched:
            return matched
    return None


def _ordered_unique(ids: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for sid in ids:
        if sid not in seen:
            seen.add(sid)
            out.append(sid)
    return out


def parse_claude_invocations(lines: list[str], known_ids: set[str]) -> list[str]:
    """Skill ids invoked in a Claude stream-json transcript, in first-use order.

    Primary signal: tool_use blocks named "Skill" (the skill id appears among
    the input values) — a deliberate selection by the harness. Fallback: a
    Read tool call on a skill's SKILL.md, or a Bash read-verb command on it,
    so a harness that reads instead of selecting is still visible; a tool
    input that merely mentions the path (echo, ls, unrelated tools) does not
    count because it never loaded the skill.
    """
    found: list[str] = []
    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        message = event.get("message") or {}
        for block in message.get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            payload = block.get("input") or {}
            name = block.get("name")
            if name == "Skill":
                selected = _skill_tool_selection(payload if isinstance(payload, dict) else {},
                                                 known_ids)
                if selected:
                    found.append(selected)
            elif name == "Read":
                for match in SKILL_FILE_RE.finditer(json.dumps(payload)):
                    if match.group(1) in known_ids:
                        found.append(match.group(1))
            elif name == "Bash":
                command = payload.get("command") if isinstance(payload, dict) else ""
                found.extend(_skill_reads(command or "", known_ids))
    return _ordered_unique(found)


def parse_codex_invocations(lines: list[str], known_ids: set[str]) -> list[str]:
    """Skill ids invoked in a `codex exec --json` transcript, in first-use order.

    Codex reads a selected skill through a shell command; grade only
    item.completed command_execution items (each command also appears as
    item.started), require a zero exit code (a failed read never loaded the
    skill), and require a read verb so path mentions do not count.
    """
    found: list[str] = []
    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "item.completed":
            continue
        item = event.get("item") or {}
        if item.get("type") != "command_execution" or item.get("exit_code") != 0:
            continue
        found.extend(_skill_reads(item.get("command") or "", known_ids))
    return _ordered_unique(found)


def grade_case(case: ds.DiscoveryCase, reps: list[list[str]]) -> tuple[bool, list[str]]:
    """Grade one case over per-repetition invocation lists; return (passed, notes)."""
    notes: list[str] = []
    total = len(reps)
    first_only = case.evaluation_scope == "first-skill-selection"
    scoped = [([rep[0]] if rep else []) if first_only else rep for rep in reps]

    if case.category == "positive":
        hits = sum(1 for rep in scoped if case.target_skill_id in rep)
        passed = hits * POSITIVE_DEN >= POSITIVE_NUM * total
        notes.append(f"target invoked in {hits}/{total} repetitions "
                     f"(threshold {POSITIVE_NUM}/{POSITIVE_DEN})")
        return passed, notes

    if case.category == "boundary-negative":
        owner = case.expected_owning_skill
        unexcused = 0
        for rep in scoped:
            if case.target_skill_id in rep:
                # Ruled-out exemption: reading the target is routing diligence
                # when the owner is also reached in the same repetition.
                if first_only or owner not in rep:
                    unexcused += 1
        owner_hits = sum(1 for rep in scoped if owner in rep)
        passed = unexcused == 0 and owner_hits * POSITIVE_DEN >= POSITIVE_NUM * total
        notes.append(f"unexcused target invocations: {unexcused}/{total} (0 tolerated)")
        notes.append(f"owning skill invoked in {owner_hits}/{total} repetitions "
                     f"(threshold {POSITIVE_NUM}/{POSITIVE_DEN})")
        return passed, notes

    # out-of-domain
    fired = sorted({sid for rep in scoped for sid in rep})
    passed = not fired
    notes.append("no skill invoked" if passed else f"skills invoked: {', '.join(fired)}")
    return passed, notes


def calibrate() -> int:
    """Offline grader self-test against the shipped datasets (no agent runs).

    Guards the grader itself: a never-invoking agent must fail every positive
    (a blind detector cannot vacuously pass), an agent that always invokes the
    target must fail every negative, and every referenced skill id must exist.
    Failures here are grader or dataset defects, never agent failures.
    """
    cases, errors = ds.load_all()
    known_ids = ds.catalog_skill_ids()
    problems = list(errors)
    for case in cases:
        for value in (case.target_skill_id, case.expected_owning_skill):
            if value is not None and value not in known_ids:
                problems.append(f"{case.dataset_path}: case {case.case_id!r}: "
                                f"unknown skill id {value!r}")
        reps_never: list[list[str]] = [[], [], []]
        target = case.target_skill_id or sorted(known_ids)[0]
        reps_always = [[target]] * 3
        if case.category == "positive":
            if grade_case(case, reps_never)[0]:
                problems.append(f"grader defect: never-invoking run passes positive "
                                f"case {case.case_id!r}")
        else:
            if grade_case(case, reps_always)[0]:
                problems.append(f"grader defect: always-invoke-target run passes "
                                f"negative case {case.case_id!r}")
    for problem in problems:
        print(f"CALIBRATION ERROR: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"OK: grader calibration passed over {len(cases)} case(s)")
    return 0


def run_live(args: argparse.Namespace) -> int:
    import shutil

    import eval_harness  # imports eval_judge; kept out of offline paths

    if args.repeat < 1:
        # Zero repetitions would vacuously pass every case (0 >= 0 thresholds
        # and no recorded invocations); refuse rather than report a green run.
        print(f"ERROR: --repeat must be at least 1 (got {args.repeat})", file=sys.stderr)
        return 1

    cases, errors = ds.load_all()
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    if args.skill:
        cases = [c for c in cases if c.target_skill_id == args.skill]
    if args.case:
        cases = [c for c in cases if c.case_id == args.case]
    if not cases:
        print("No matching discovery cases found", file=sys.stderr)
        return 1
    stale = [finding for case in cases for finding in ds.staleness(case)]
    if stale:
        for finding in stale:
            print(f"ERROR (stale case refused): {finding}", file=sys.stderr)
        return 1

    known_ids = ds.catalog_skill_ids()
    parse = parse_codex_invocations if args.agent == "codex" else parse_claude_invocations
    # Resolve the default model now so report.json records the model that
    # actually produced each result, not null.
    if not args.model:
        args.model = (eval_harness.CODEX_DEFAULT_MODEL if args.agent == "codex"
                      else eval_harness.SONNET_MODEL)
    skills_root = None
    package_dir = None
    if args.agent == "claude":
        skills_root = eval_harness.build_claude_package()
        package_dir = skills_root.parent
        print(f"Claude discovery uses the plugin package skills in {skills_root}")

    try:
        return _run_cases(args, cases, eval_harness, parse, known_ids, skills_root)
    finally:
        if package_dir is not None:
            shutil.rmtree(package_dir, ignore_errors=True)


def _run_cases(args, cases, eval_harness, parse, known_ids, skills_root) -> int:
    out_root = Path(args.out) / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    agent_version = _agent_version(args.agent, args.agent_bin)
    failures = 0
    for case in cases:
        reps: list[list[str]] = []
        for rep in range(1, args.repeat + 1):
            run_dir = out_root / case.case_id / str(rep)
            transcript, exit_code, timed_out = eval_harness.run_agent_once(
                args.agent, case.prompt, run_dir, skills_root, args.model, args.agent_bin)
            completion = eval_harness.completion_error(
                transcript, args.agent, exit_code, timed_out)
            if completion:
                print(f"ERROR: {case.case_id} rep {rep}: {completion}; this is an "
                      "infrastructure failure, not a routing result", file=sys.stderr)
                return 1
            lines = transcript.read_text(encoding="utf-8", errors="replace").splitlines()
            reps.append(parse(lines, known_ids))
        passed, notes = grade_case(case, reps)
        report = {
            "case_id": case.case_id, "category": case.category,
            "agent": args.agent, "agent_version": agent_version,
            "model": args.model, "repetitions": args.repeat,
            "invocations_per_rep": reps, "passed": passed, "notes": notes,
        }
        (out_root / case.case_id).mkdir(parents=True, exist_ok=True)
        (out_root / case.case_id / "report.json").write_text(json.dumps(report, indent=2))
        status = "PASS" if passed else "FAIL"
        print(f"{status}: {case.case_id} [{case.category}] {'; '.join(notes)}")
        failures += 0 if passed else 1
    print(f"Total: {len(cases) - failures}/{len(cases)} passed; reports in {out_root}")
    return 1 if failures else 0


def _agent_version(agent: str, agent_bin: str | None) -> str:
    import subprocess
    try:
        result = subprocess.run([agent_bin or agent, "--version"],
                                capture_output=True, text=True, timeout=30)
        return result.stdout.strip() or result.stderr.strip()
    except Exception:
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=["claude", "codex"], default="claude")
    parser.add_argument("--skill", help="Only cases targeting this skill id")
    parser.add_argument("--case", help="Only this case id")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--model", help="Agent model override")
    parser.add_argument("--agent-bin", help="Agent CLI binary")
    parser.add_argument("--out", default=".eval-discovery")
    parser.add_argument("--list", action="store_true", help="List cases and exit")
    parser.add_argument("--calibrate", action="store_true",
                        help="Offline grader self-test; no agent runs")
    args = parser.parse_args()

    if args.calibrate:
        return calibrate()
    if args.list:
        cases, errors = ds.load_all()
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        for case in cases:
            print(f"{case.case_id} [{case.category}] target={case.target_skill_id}")
        return 1 if errors else 0
    return run_live(args)


if __name__ == "__main__":
    sys.exit(main())
