"""Tests for discovery_check.py: offline validator pass/fail/warn behavior.

Every test runs the CLI against an isolated temporary repository built by
make_repo(); the real checkout is never read for datasets and never written,
so checked-in discovery data cannot be overwritten or deleted by the suite.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import discovery_schema as ds
from test_discovery_schema import make_case

SCRIPT = Path(__file__).resolve().parent / "discovery_check.py"

SKILL_MD = """---
name: docker-compose-patterns
description: Use this skill when wiring Compose services together.
---

## When to use

- Compose work.

## When not to use

- The main task is optimizing an existing Dockerfile.
"""

CATALOG = """distributions:
  - id: skills
products:
  - id: docker-compose
  - id: docker-build
skills:
  - id: docker-compose-patterns
    product: docker-compose
    path: skills/docker-compose-patterns
    version: 0.1.0
    status: stable
  - id: docker-build-strategies
    product: docker-build
    path: skills/docker-build-strategies
    version: 0.1.0
    status: stable
"""


def make_repo() -> Path:
    root = Path(tempfile.mkdtemp(prefix="discovery-repo-"))
    (root / "catalog.yaml").write_text(CATALOG)
    for skill in ("docker-compose-patterns", "docker-build-strategies"):
        (root / "skills" / skill).mkdir(parents=True)
        (root / "skills" / skill / "SKILL.md").write_text(
            SKILL_MD.replace("docker-compose-patterns", skill))
        (root / "evals" / skill).mkdir(parents=True)
    return root


def run_check(root: Path):
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root)],
                          capture_output=True, text=True)


class DiscoveryCheckTests(unittest.TestCase):
    def setUp(self):
        self.root = make_repo()
        self.dataset = self.root / "evals" / "docker-compose-patterns" / "discovery.json"

    def write(self, cases):
        self.dataset.write_text(json.dumps({"schema": "discovery/v1", "cases": cases}))

    def fresh_sha(self, skill="docker-compose-patterns"):
        return ds.description_sha256(skill, self.root)

    def test_no_datasets_passes(self):
        result = run_check(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no discovery datasets", result.stdout)

    def test_valid_fresh_dataset_passes_without_warnings(self):
        self.write([make_case(description_sha256=self.fresh_sha())])
        result = run_check(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 stale warning(s)", result.stdout)

    def test_stale_dataset_warns_but_passes(self):
        self.write([make_case()])  # sha of zeros: stale
        result = run_check(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARNING", result.stdout)
        self.assertIn("description_sha256 mismatch", result.stdout)

    def test_unknown_skill_id_fails(self):
        self.write([make_case(expected_owning_skill="docker-nonexistent",
                              category="boundary-negative",
                              expected_target_activation=False,
                              description_sha256=self.fresh_sha(),
                              exclusion_text="The main task is optimizing an existing Dockerfile.")])
        result = run_check(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a catalog.yaml skill id", result.stderr)

    def test_product_id_rejected_as_owner(self):
        # catalog.yaml also assigns ids to products; those are not invocable
        # skills and must not validate as discovery owners.
        self.write([make_case(expected_owning_skill="docker-build",
                              category="boundary-negative",
                              expected_target_activation=False,
                              description_sha256=self.fresh_sha(),
                              exclusion_text="The main task is optimizing an existing Dockerfile.")])
        result = run_check(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("'docker-build' is not a catalog.yaml skill id", result.stderr)

    def test_dataset_must_target_its_own_skill(self):
        self.write([make_case(target_skill_id="docker-build-strategies",
                              description_sha256=self.fresh_sha("docker-build-strategies"))])
        result = run_check(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("target_skill_id must be 'docker-compose-patterns'", result.stderr)

    def test_schema_violation_fails(self):
        self.write([make_case(category="bogus")])
        result = run_check(self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("category", result.stderr)

    def test_real_repo_catalog_ids_exclude_products(self):
        # Against the actual checkout (read-only): the skills section parse
        # must not admit product or distribution ids.
        ids = ds.catalog_skill_ids()
        self.assertIn("docker-compose-patterns", ids)
        self.assertNotIn("docker-compose", ids)
        self.assertNotIn("docker-build", ids)
        self.assertNotIn("skills", ids)


if __name__ == "__main__":
    unittest.main()
