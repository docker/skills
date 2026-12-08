import pathlib
import re
import unittest


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text()
CI_SCRIPT = (REPO_ROOT / "scripts" / "ci.sh").read_text()


class CIWorkflowTests(unittest.TestCase):
    def test_pull_requests_checkout_history_and_pass_base_sha(self):
        self.assertIn("persist-credentials: false", WORKFLOW)
        self.assertIn("fetch-depth: 0", WORKFLOW)
        self.assertIn("VERSION_CHECK_BASE_SHA: ${{ github.event.pull_request.base.sha }}", WORKFLOW)

    def test_ci_runs_pr_comparison_checks_without_requiring_a_base(self):
        self.assertIn('-e VERSION_CHECK_BASE_SHA="${VERSION_CHECK_BASE_SHA:-}"', CI_SCRIPT)
        self.assertIn('-e VALIDATION_HEAD_SHA="${VALIDATION_HEAD_SHA:-HEAD}"', CI_SCRIPT)
        self.assertIn(
            'python3 scripts/check_version_bumps.py "${VERSION_CHECK_BASE_SHA:-}" --head "${VALIDATION_HEAD_SHA:-HEAD}"',
            CI_SCRIPT,
        )
        self.assertIn(
            'python3 scripts/check_dco.py "${VERSION_CHECK_BASE_SHA:-}" --head "${VALIDATION_HEAD_SHA:-HEAD}"',
            CI_SCRIPT,
        )
        self.assertLess(
            CI_SCRIPT.index("python3 scripts/check_version_bumps.py"),
            CI_SCRIPT.index("python3 scripts/check_dco.py"),
        )
        self.assertIn('-v "$REPO_ROOT/.git:/work/.git:ro"', CI_SCRIPT)

    def test_external_links_are_advisory_on_prs_and_separate_from_offline_ci(self):
        workflow = (REPO_ROOT / ".github" / "workflows" / "links.yml").read_text()
        taskfile = (REPO_ROOT / "Taskfile.yml").read_text()
        self.assertIn("pull_request:", workflow)
        self.assertIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("fetch-depth: 0", workflow)
        self.assertIn("continue-on-error: ${{ github.event_name == 'pull_request' }}", workflow)
        self.assertIn("container: python@sha256:739e7213785e88c0f702dcdc12c0973afcbd606dbf021a589cab77d6b00b579d", workflow)
        self.assertIn("git=1:2.47.3-0+deb13u1", workflow)
        self.assertLess(workflow.index("Install Git for pull-request comparison"), workflow.index("uses: actions/checkout@"))
        self.assertIn('python3 scripts/check_external_links.py --base "$LINK_CHECK_BASE_SHA"', workflow)
        self.assertIn("links:external:", taskfile)
        self.assertIn('-v "{{.ROOT_DIR}}:/work:ro"', taskfile)
        self.assertNotIn("check_external_links.py", CI_SCRIPT)

    def test_marketplace_validation_runs_strict_on_every_pull_request(self):
        job = WORKFLOW[WORKFLOW.index("  marketplace-validation:"):]
        self.assertRegex(job, r'CLAUDE_CODE_VERSION: "\d+\.\d+\.\d+"')
        self.assertIn("--ignore-scripts", job)
        self.assertIn("persist-credentials: false", job)
        self.assertIn("run: claude plugin validate . --strict --profile directory", job)
        # The release plan job must run the same check with the same pinned version
        release = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text()
        plan = release[release.index("  plan:"):release.index("\n  tag:")]
        self.assertIn("run: claude plugin validate . --strict --profile directory", plan)
        self.assertIn("--ignore-scripts", plan)
        version = re.search(r'CLAUDE_CODE_VERSION: "(\d+\.\d+\.\d+)"', job).group(1)
        self.assertIn(f'CLAUDE_CODE_VERSION: "{version}"', plan)
        # Manifest-only changes must not trigger live evals, which never read them
        evals = (REPO_ROOT / ".github" / "workflows" / "skill-evals.yml").read_text()
        self.assertNotIn("plugin validate", evals)
        for path in (".claude-plugin", ".codex-plugin", ".agents/"):
            self.assertNotIn(path, evals)

    def test_python_dependency_is_fully_pinned(self):
        requirements_in = (REPO_ROOT / "scripts" / "requirements.in").read_text()
        requirements = (REPO_ROOT / "scripts" / "requirements.txt").read_text()
        taskfile = (REPO_ROOT / "Taskfile.yml").read_text()
        install = "pip install -q --require-hashes -r scripts/requirements.txt"

        pin = re.fullmatch(r"PyYAML==(\d+\.\d+\.\d+)\n", requirements_in)
        self.assertIsNotNone(pin, "requirements.in must pin exactly one PyYAML version")
        self.assertIn(f"pyyaml=={pin.group(1)} \\\n", requirements)
        self.assertIn("--hash=sha256:", requirements)
        self.assertIn(install, CI_SCRIPT)
        self.assertEqual(taskfile.count(install), 7)  # 6 tasks incl. eval:discovery + release:prepare
        self.assertNotIn("pip install -q pyyaml", CI_SCRIPT + taskfile)


if __name__ == "__main__":
    unittest.main()
