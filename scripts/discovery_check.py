#!/usr/bin/env python3
"""Offline validator for skill-discovery datasets.

Fails (exit 1) on grader/dataset defects: malformed schema, unknown skill
ids, duplicate case ids. Reports staleness (routing text changed since a
case was reviewed) as warnings only: per policy, offline validation stays
green so unrelated skill PRs are not blocked, while live discovery runs
(scripts/eval_discovery.py) refuse stale cases outright.

With no datasets present the check passes: datasets arrive in their own
pull requests after this harness.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import discovery_schema as ds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ds.REPO_ROOT,
                        help="Repository root (tests use an isolated copy)")
    args = parser.parse_args()
    root = args.root.resolve()

    paths = ds.dataset_paths(root)
    if not paths:
        print("OK: no discovery datasets present yet")
        return 0

    cases, errors = ds.load_all(root)
    known_ids = ds.catalog_skill_ids(root)
    for case in cases:
        for field, value in (("target_skill_id", case.target_skill_id),
                             ("expected_owning_skill", case.expected_owning_skill)):
            if value is not None and value not in known_ids:
                errors.append(f"{case.dataset_path}: case {case.case_id!r}: "
                              f"{field} {value!r} is not a catalog.yaml skill id")
        # Per-skill datasets must target their own skill; shared cases are
        # out-of-domain only.
        if case.dataset_path.parent.name != "discovery-common":
            expected = case.dataset_path.parent.name
            if case.target_skill_id != expected:
                errors.append(f"{case.dataset_path}: case {case.case_id!r}: "
                              f"target_skill_id must be {expected!r} in this dataset")
        elif case.category != "out-of-domain":
            errors.append(f"{case.dataset_path}: case {case.case_id!r}: "
                          "discovery-common only holds out-of-domain cases")

    warnings: list[str] = []
    for case in cases:
        warnings.extend(ds.staleness(case, root))

    for warning in warnings:
        print(f"WARNING (stale, excluded from live runs until re-reviewed): {warning}")
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        print(f"FAIL: {len(errors)} discovery dataset error(s)", file=sys.stderr)
        return 1
    print(f"OK: {len(cases)} discovery case(s) across {len(paths)} dataset(s); "
          f"{len(warnings)} stale warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
