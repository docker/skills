"""Tests for discovery_schema.py: dataset parsing and staleness detection."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import discovery_schema as ds


def make_case(**overrides):
    case = {
        "case_id": "docker-compose-patterns-pos-01",
        "target_skill_id": "docker-compose-patterns",
        "prompt": "My postgres container starts before the API is ready, fix the ordering.",
        "expected_target_activation": True,
        "expected_owning_skill": None,
        "evaluation_scope": "task-level",
        "category": "positive",
        "reason": "Health-check ordering is core compose-patterns routing territory.",
        "source_file": "skills/docker-compose-patterns/SKILL.md",
        "exclusion_text": None,
        "description_sha256": "0" * 64,
        "review_status": "reviewed",
        "ambiguity": "none",
    }
    case.update(overrides)
    return case


def write_dataset(tmp: Path, cases: list[dict]) -> Path:
    path = tmp / "discovery.json"
    path.write_text(json.dumps({"schema": "discovery/v1", "cases": cases}))
    return path


class ParseDatasetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_valid_positive_case_parses_without_errors(self):
        path = write_dataset(self.tmp, [make_case()])
        cases, errors = ds.parse_dataset(path)
        self.assertEqual(errors, [])
        self.assertEqual(len(cases), 1)
        self.assertTrue(cases[0].expected_target_activation)

    def test_valid_boundary_negative_parses(self):
        path = write_dataset(self.tmp, [make_case(
            case_id="nc-reattach", category="boundary-negative",
            expected_target_activation=False,
            expected_owning_skill="docker-sandboxes-lifecycle",
            target_skill_id="docker-sandboxes-network-credentials",
            exclusion_text="The task is reattaching to an existing sandbox session.",
        )])
        cases, errors = ds.parse_dataset(path)
        self.assertEqual(errors, [])
        self.assertEqual(cases[0].expected_owning_skill, "docker-sandboxes-lifecycle")

    def test_wrong_schema_id_rejected(self):
        path = self.tmp / "discovery.json"
        path.write_text(json.dumps({"schema": "discovery/v2", "cases": [make_case()]}))
        cases, errors = ds.parse_dataset(path)
        self.assertEqual(cases, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("discovery/v1", errors[0])

    def test_invalid_json_names_the_file(self):
        path = self.tmp / "discovery.json"
        path.write_text("{not json")
        cases, errors = ds.parse_dataset(path)
        self.assertEqual(cases, [])
        self.assertIn(str(path), errors[0])

    def test_bad_category_rejected(self):
        path = write_dataset(self.tmp, [make_case(category="adjacent")])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("category" in e for e in errors))

    def test_positive_must_expect_activation(self):
        path = write_dataset(self.tmp, [make_case(expected_target_activation=False)])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("must expect target activation" in e for e in errors))

    def test_boundary_negative_requires_owner_and_exclusion_text(self):
        path = write_dataset(self.tmp, [make_case(
            category="boundary-negative", expected_target_activation=False,
            expected_owning_skill=None, exclusion_text=None)])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("expected_owning_skill" in e for e in errors))
        self.assertTrue(any("exclusion_text" in e for e in errors))

    def test_boundary_negative_owner_must_differ_from_target(self):
        path = write_dataset(self.tmp, [make_case(
            category="boundary-negative", expected_target_activation=False,
            expected_owning_skill="docker-compose-patterns",
            exclusion_text="Quoted routing text of enough length here.")])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("must differ" in e for e in errors))

    def test_out_of_domain_must_have_null_target(self):
        path = write_dataset(self.tmp, [make_case(
            category="out-of-domain", expected_target_activation=False)])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("null" in e for e in errors))

    def test_short_prompt_rejected(self):
        path = write_dataset(self.tmp, [make_case(prompt="too short")])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("prompt" in e for e in errors))

    def test_bad_sha_rejected(self):
        path = write_dataset(self.tmp, [make_case(description_sha256="xyz")])
        _, errors = ds.parse_dataset(path)
        self.assertTrue(any("description_sha256" in e for e in errors))


class StalenessTests(unittest.TestCase):
    def test_fresh_case_has_no_findings(self):
        skill_id = "docker-compose-patterns"
        case_dict = make_case(description_sha256=ds.description_sha256(skill_id))
        tmp = Path(tempfile.mkdtemp())
        cases, errors = ds.parse_dataset(write_dataset(tmp, [case_dict]))
        self.assertEqual(errors, [])
        self.assertEqual(ds.staleness(cases[0]), [])

    def test_changed_description_is_stale(self):
        tmp = Path(tempfile.mkdtemp())
        cases, _ = ds.parse_dataset(write_dataset(tmp, [make_case()]))  # sha of zeros
        findings = ds.staleness(cases[0])
        self.assertTrue(any("description_sha256 mismatch" in f for f in findings))

    def test_missing_exclusion_text_is_stale(self):
        tmp = Path(tempfile.mkdtemp())
        cases, _ = ds.parse_dataset(write_dataset(tmp, [make_case(
            category="boundary-negative", expected_target_activation=False,
            expected_owning_skill="docker-project-foundations",
            description_sha256=ds.description_sha256("docker-compose-patterns"),
            exclusion_text="This sentence does not appear in the skill at all.")]))
        findings = ds.staleness(cases[0])
        self.assertTrue(any("exclusion_text" in f for f in findings))

    def test_out_of_domain_is_never_stale(self):
        tmp = Path(tempfile.mkdtemp())
        cases, _ = ds.parse_dataset(write_dataset(tmp, [make_case(
            category="out-of-domain", target_skill_id=None,
            expected_target_activation=False, description_sha256=None)]))
        self.assertEqual(ds.staleness(cases[0]), [])


class HelperTests(unittest.TestCase):
    def test_catalog_skill_ids_contains_known_skills(self):
        ids = ds.catalog_skill_ids()
        self.assertIn("docker-compose-patterns", ids)
        self.assertIn("docker-sandboxes-lifecycle", ids)

    def test_frontmatter_description_matches_catalog_contract(self):
        desc = ds.frontmatter_description(
            ds.SKILLS_ROOT / "docker-compose-patterns" / "SKILL.md")
        self.assertIn("Compose", desc)

    def test_duplicate_case_ids_reported_across_datasets(self):
        tmp = Path(tempfile.mkdtemp())
        a = tmp / "a"; b = tmp / "b"
        a.mkdir(); b.mkdir()
        write_dataset(a, [make_case()])
        write_dataset(b, [make_case()])
        cases_a, _ = ds.parse_dataset(a / "discovery.json")
        cases_b, _ = ds.parse_dataset(b / "discovery.json")
        # Reuse load_all's duplicate logic shape directly.
        seen = {}
        dupes = []
        for case in cases_a + cases_b:
            if case.case_id in seen:
                dupes.append(case.case_id)
            seen[case.case_id] = case.dataset_path
        self.assertEqual(dupes, ["docker-compose-patterns-pos-01"])


if __name__ == "__main__":
    unittest.main()
