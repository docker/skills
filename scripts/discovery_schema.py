#!/usr/bin/env python3
"""Loader and validator for skill-discovery evaluation datasets.

Datasets live at evals/<skill-id>/discovery.json (per-skill cases) and
evals/discovery-common/out-of-domain.json (shared cases no skill should
answer). Schema "discovery/v1" is validated by hand so offline checks add
no dependencies beyond the standard library.

Staleness is anchored to the routing contract, not the whole file: a case
records the sha256 of the target skill's frontmatter description
(description_sha256) and, for boundary negatives, quotes the routing text
it was written against (exclusion_text). A case is stale when the
description hash no longer matches or the quoted text no longer appears
verbatim in the current SKILL.md. Per policy, stale cases warn in offline
validation and are refused by live discovery runs.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = REPO_ROOT / "skills"
EVALS_ROOT = REPO_ROOT / "evals"
COMMON_DATASET = EVALS_ROOT / "discovery-common" / "out-of-domain.json"

SCHEMA_ID = "discovery/v1"
CATEGORIES = ("positive", "boundary-negative", "out-of-domain")
SCOPES = ("task-level", "first-skill-selection")
REVIEW_STATUSES = ("reviewed", "draft")
AMBIGUITY = ("none", "low", "high")
CASE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


class DiscoveryDataError(Exception):
    """A discovery dataset is malformed; the message names the file."""


@dataclasses.dataclass
class DiscoveryCase:
    case_id: str
    target_skill_id: str | None  # None only for out-of-domain cases
    prompt: str
    expected_target_activation: bool
    expected_owning_skill: str | None
    evaluation_scope: str
    category: str
    reason: str
    source_file: str | None
    exclusion_text: str | None
    description_sha256: str | None
    review_status: str
    ambiguity: str
    dataset_path: Path


def frontmatter_description(skill_md: Path) -> str:
    """Extract the frontmatter description from a SKILL.md.

    The description is the routing contract: harnesses match prompts against
    it, so it is the right staleness anchor (whole-file hashes would flag
    every typo fix in unrelated sections).
    """
    text = skill_md.read_text(encoding="utf-8")
    match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        raise DiscoveryDataError(f"{skill_md}: missing frontmatter")
    desc = re.search(r"^description:\s*(.+(?:\n[ \t]+.+)*)", match.group(1), re.MULTILINE)
    if not desc:
        raise DiscoveryDataError(f"{skill_md}: frontmatter has no description")
    return " ".join(line.strip() for line in desc.group(1).splitlines()).strip()


def description_sha256(skill_id: str, root: Path = REPO_ROOT) -> str:
    """sha256 of the current frontmatter description for a skill."""
    skill_md = root / "skills" / skill_id / "SKILL.md"
    if not skill_md.is_file():
        raise DiscoveryDataError(f"{skill_md}: skill file not found")
    return hashlib.sha256(frontmatter_description(skill_md).encode("utf-8")).hexdigest()


def _require(cond: bool, path: Path, case_id: str, msg: str, errors: list[str]) -> None:
    if not cond:
        errors.append(f"{path}: case {case_id!r}: {msg}")


def parse_dataset(path: Path) -> tuple[list[DiscoveryCase], list[str]]:
    """Parse one dataset file; return (cases, errors). Never raises on content."""
    errors: list[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"{path}: unreadable or invalid JSON: {exc}"]
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_ID:
        return [], [f"{path}: top-level 'schema' must be {SCHEMA_ID!r}"]
    raw_cases = data.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        return [], [f"{path}: 'cases' must be a non-empty list"]

    cases: list[DiscoveryCase] = []
    for idx, raw in enumerate(raw_cases):
        if not isinstance(raw, dict):
            errors.append(f"{path}: cases[{idx}] is not an object")
            continue
        cid = raw.get("case_id") if isinstance(raw.get("case_id"), str) else f"cases[{idx}]"
        category = raw.get("category")
        _require(category in CATEGORIES, path, cid,
                 f"category must be one of {CATEGORIES}", errors)
        prompt = raw.get("prompt")
        _require(isinstance(prompt, str) and len(prompt) >= 20, path, cid,
                 "prompt must be a string of at least 20 characters", errors)
        _require(isinstance(raw.get("case_id"), str) and CASE_ID_RE.match(raw.get("case_id") or ""),
                 path, cid, "case_id must match ^[a-z0-9][a-z0-9-]*$", errors)
        _require(isinstance(raw.get("reason"), str) and len(raw.get("reason") or "") >= 20,
                 path, cid, "reason must be a string of at least 20 characters", errors)
        _require(raw.get("evaluation_scope") in SCOPES, path, cid,
                 f"evaluation_scope must be one of {SCOPES}", errors)
        _require(raw.get("review_status") in REVIEW_STATUSES, path, cid,
                 f"review_status must be one of {REVIEW_STATUSES}", errors)
        _require(raw.get("ambiguity") in AMBIGUITY, path, cid,
                 f"ambiguity must be one of {AMBIGUITY}", errors)
        _require(isinstance(raw.get("expected_target_activation"), bool), path, cid,
                 "expected_target_activation must be a boolean", errors)

        target = raw.get("target_skill_id")
        owner = raw.get("expected_owning_skill")
        if category == "out-of-domain":
            _require(target is None, path, cid,
                     "out-of-domain cases must set target_skill_id to null", errors)
            _require(owner is None, path, cid,
                     "out-of-domain cases must set expected_owning_skill to null", errors)
            _require(raw.get("expected_target_activation") is False, path, cid,
                     "out-of-domain cases must not expect activation", errors)
        else:
            _require(isinstance(target, str) and bool(target), path, cid,
                     "target_skill_id must be a skill id", errors)
        if category == "positive":
            _require(raw.get("expected_target_activation") is True, path, cid,
                     "positive cases must expect target activation", errors)
        if category == "boundary-negative":
            _require(raw.get("expected_target_activation") is False, path, cid,
                     "boundary-negative cases must not expect target activation", errors)
            _require(isinstance(owner, str) and bool(owner), path, cid,
                     "boundary-negative cases must name expected_owning_skill", errors)
            _require(owner != target, path, cid,
                     "expected_owning_skill must differ from target_skill_id", errors)
            _require(isinstance(raw.get("exclusion_text"), str)
                     and len(raw.get("exclusion_text") or "") >= 20,
                     path, cid, "boundary-negative cases must quote exclusion_text "
                     "(at least 20 characters)", errors)
        if category != "out-of-domain":
            _require(isinstance(raw.get("description_sha256"), str)
                     and re.fullmatch(r"[0-9a-f]{64}", raw.get("description_sha256") or "") is not None,
                     path, cid, "description_sha256 must be a sha256 hex digest", errors)

        cases.append(DiscoveryCase(
            case_id=str(raw.get("case_id")),
            target_skill_id=target if isinstance(target, str) else None,
            prompt=str(prompt or ""),
            expected_target_activation=bool(raw.get("expected_target_activation")),
            expected_owning_skill=owner if isinstance(owner, str) else None,
            evaluation_scope=str(raw.get("evaluation_scope")),
            category=str(category),
            reason=str(raw.get("reason") or ""),
            source_file=raw.get("source_file") if isinstance(raw.get("source_file"), str) else None,
            exclusion_text=raw.get("exclusion_text") if isinstance(raw.get("exclusion_text"), str) else None,
            description_sha256=raw.get("description_sha256") if isinstance(raw.get("description_sha256"), str) else None,
            review_status=str(raw.get("review_status")),
            ambiguity=str(raw.get("ambiguity")),
            dataset_path=path,
        ))
    return cases, errors


def staleness(case: DiscoveryCase, root: Path = REPO_ROOT) -> list[str]:
    """Return human-readable staleness findings for a case (empty when fresh)."""
    findings: list[str] = []
    if case.category == "out-of-domain" or not case.target_skill_id:
        return findings
    skill_md = root / "skills" / case.target_skill_id / "SKILL.md"
    if not skill_md.is_file():
        return [f"{case.dataset_path}: case {case.case_id!r}: target skill "
                f"{case.target_skill_id!r} has no SKILL.md"]
    if case.description_sha256 and case.description_sha256 != description_sha256(case.target_skill_id, root):
        findings.append(f"{case.dataset_path}: case {case.case_id!r}: the frontmatter "
                        f"description of {case.target_skill_id} changed since this case "
                        "was reviewed (description_sha256 mismatch)")
    if case.exclusion_text and case.exclusion_text not in skill_md.read_text(encoding="utf-8"):
        findings.append(f"{case.dataset_path}: case {case.case_id!r}: quoted "
                        "exclusion_text no longer appears verbatim in "
                        f"skills/{case.target_skill_id}/SKILL.md")
    return findings


def dataset_paths(root: Path = REPO_ROOT) -> list[Path]:
    """All discovery dataset files currently in the repository."""
    evals_root = root / "evals"
    paths = sorted(evals_root.glob("*/discovery.json"))
    common = evals_root / "discovery-common" / "out-of-domain.json"
    if common.is_file():
        paths.append(common)
    return paths


def load_all(root: Path = REPO_ROOT) -> tuple[list[DiscoveryCase], list[str]]:
    """Load every dataset; return (cases, errors) including duplicate-id checks."""
    cases: list[DiscoveryCase] = []
    errors: list[str] = []
    for path in dataset_paths(root):
        parsed, errs = parse_dataset(path)
        cases.extend(parsed)
        errors.extend(errs)
    seen: dict[str, Path] = {}
    for case in cases:
        if case.case_id in seen:
            errors.append(f"{case.dataset_path}: case {case.case_id!r} duplicates "
                          f"a case_id already defined in {seen[case.case_id]}")
        else:
            seen[case.case_id] = case.dataset_path
    return cases, errors


def catalog_skill_ids(root: Path = REPO_ROOT) -> set[str]:
    """Skill ids from catalog.yaml's skills section (minimal parse, no YAML dependency).

    Only the skills section counts: catalog.yaml also assigns ids to products
    and distribution surfaces, which are not invocable skills and must not
    validate as discovery targets or owners.
    """
    ids: set[str] = set()
    in_skills = False
    for line in (root / "catalog.yaml").read_text(encoding="utf-8").splitlines():
        if re.match(r"^skills:\s*$", line):
            in_skills = True
            continue
        if in_skills and re.match(r"^\S", line):
            break  # next top-level key ends the skills section
        if in_skills:
            match = re.match(r"^\s*-\s+id:\s*(\S+)\s*$", line)
            if match:
                ids.add(match.group(1))
    return ids
