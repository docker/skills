"""Tests for discovery_check.py: offline validator pass/fail/warn behavior."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import discovery_schema as ds
from test_discovery_schema import make_case

SCRIPT = Path(__file__).resolve().parent / "discovery_check.py"
REPO_ROOT = Path(__file__).resolve().parent.parent


def run_check():
    return subprocess.run([sys.executable, str(SCRIPT)], capture_output=True,
                          text=True, cwd=REPO_ROOT)


class DiscoveryCheckTests(unittest.TestCase):
    """Exercises the CLI against the real repository plus a temporary dataset.

    The temporary dataset is written under evals/<skill>/discovery.json and
    always removed, so the repository is left untouched.
    """

    DATASET = REPO_ROOT / "evals" / "docker-compose-patterns" / "discovery.json"

    def tearDown(self):
        self.DATASET.unlink(missing_ok=True)

    def write(self, cases):
        self.DATASET.write_text(json.dumps({"schema": "discovery/v1", "cases": cases}))

    def test_no_datasets_passes(self):
        result = run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no discovery datasets", result.stdout)

    def test_valid_fresh_dataset_passes_without_warnings(self):
        self.write([make_case(
            description_sha256=ds.description_sha256("docker-compose-patterns"))])
        result = run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("0 stale warning(s)", result.stdout)

    def test_stale_dataset_warns_but_passes(self):
        self.write([make_case()])  # sha of zeros: stale
        result = run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARNING", result.stdout)
        self.assertIn("description_sha256 mismatch", result.stdout)

    def test_unknown_skill_id_fails(self):
        self.write([make_case(expected_owning_skill="docker-nonexistent",
                              category="boundary-negative",
                              expected_target_activation=False,
                              exclusion_text="Quoted routing text of enough length.")])
        result = run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a catalog.yaml skill id", result.stderr)

    def test_dataset_must_target_its_own_skill(self):
        self.write([make_case(target_skill_id="docker-build-strategies")])
        result = run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("target_skill_id must be 'docker-compose-patterns'", result.stderr)

    def test_schema_violation_fails(self):
        self.write([make_case(category="bogus")])
        result = run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("category", result.stderr)


if __name__ == "__main__":
    unittest.main()
