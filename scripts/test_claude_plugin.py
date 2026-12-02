import json
import pathlib
import re
import tempfile
import unittest

import claude_plugin


REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW = (REPO_ROOT / ".github/workflows/claude-plugin.yml").read_text()
CI_WORKFLOW = (REPO_ROOT / ".github/workflows/ci.yml").read_text()


class ClaudePluginPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        (self.root / "catalog.yaml").write_text(
            "skills:\n  - id: build-a\n    path: skills/build-a\n    status: stable\n"
        )
        (self.root / "LICENSE").write_text("license\n")
        (self.root / "plugin-mcp.json").write_text(
            json.dumps({"mcpServers": {"docs": {"type": "http", "url": "https://docs.example.com/mcp"}}})
        )
        self.write_root(".claude-plugin/marketplace.json", json.dumps({"name": "builders", "plugins": []}))
        self.write_root(".claude-plugin/plugin.json", json.dumps({
            "$schema": "https://example.com/schema.json",
            "name": "build-skills",
            "version": "1.0.0",
            "description": "Build skills.",
            "icon": "./.claude-plugin/icon.svg",
            "skills": "./skills/",
            "mcpServers": "./plugin-mcp.json",
        }))
        self.write_root(".claude-plugin/icon.svg", "<svg/>\n")
        self.write("skill.yaml", "description: Builds things.\n")
        self.write("SKILL.md", "See `assets/Dockerfile.go`, `assets/Dockerfile.go-old`, and `assets/compose-dev.yaml`.\n")
        self.write("assets/Dockerfile.go", "FROM scratch\n")
        self.write("assets/compose-dev.yaml", "services: {}\n")
        self.write("assets/agent.yaml", "agents: {}\n")
        self.write("references/notes.md", "Start from assets/Dockerfile.go.\n")
        self.write("evals/build-a.md", "# Eval\n")
        self.write("scripts/verify.sh", "#!/bin/sh\n")
        self.write("agents/openai.yaml", "interface: {}\n")

    def write_root(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def write(self, relative, content):
        self.write_root("skills/build-a/" + relative, content)

    def test_package_filters_renames_and_inlines(self):
        files, errors = claude_plugin.package_files(self.root)
        self.assertEqual(errors, [])
        self.assertEqual(sorted(files), [
            ".claude-plugin/icon.svg",
            ".claude-plugin/plugin.json",
            "LICENSE",
            "README.md",
            "skills/build-a/SKILL.md",
            "skills/build-a/assets/Dockerfile.go.txt",
            "skills/build-a/assets/agent.yaml",
            "skills/build-a/assets/compose-dev.yaml.txt",
            "skills/build-a/references/notes.md",
            "skills/build-a/skill.yaml",
        ])
        self.assertEqual(
            files["skills/build-a/SKILL.md"].decode(),
            "See `assets/Dockerfile.go.txt`, `assets/Dockerfile.go-old`, and `assets/compose-dev.yaml.txt`.\n",
        )
        self.assertEqual(files["skills/build-a/references/notes.md"].decode(), "Start from assets/Dockerfile.go.txt.\n")
        plugin = json.loads(files[".claude-plugin/plugin.json"])
        self.assertNotIn("$schema", plugin)
        self.assertEqual(plugin["skills"], "./skills/")
        self.assertEqual(plugin["mcpServers"], {"docs": {"type": "http", "url": "https://docs.example.com/mcp"}})
        readme = files["README.md"].decode()
        self.assertIn("/plugin marketplace add docker/skills\n/plugin install build-skills@builders\n", readme)
        self.assertIn("- `build-a`: Builds things.", readme)

    def test_refuses_files_outside_assets_that_the_directory_rejects(self):
        self.write("references/helper.py", "print()\n")
        self.write("checks/.env", "X=1\n")
        self.write("checks/compose.yaml", "services: {}\n")
        _, errors = claude_plugin.package_files(self.root)
        for name in ("references/helper.py", "checks/.env", "checks/compose.yaml"):
            self.assertTrue(any(name in error for error in errors), name)

    def test_check_package_rules(self):
        errors = claude_plugin.check_package({
            "skills/a/SKILL.md": b"#!/bin/sh\n",
            "skills/a/big.md": b"x" * (claude_plugin.MAX_FILE_SIZE + 1),
            "skills/a/nul.txt": b"a\x00b",
            "skills/a/latin1.md": b"\xff",
            "skills/a/Taskfile.yml": b"version: 3\n",
        })
        for expected in ("#!", "256 KiB", "NUL", "UTF-8", "Taskfile.yml"):
            self.assertTrue(any(expected in error for error in errors), expected)
        many = {f"skills/a/{n}.md": b"x" for n in range(claude_plugin.MAX_PLUGIN_FILES + 1)}
        self.assertTrue(any("at most" in error for error in claude_plugin.check_package(many)))

    def test_binary_images_pass_text_checks(self):
        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\xff"
        self.assertEqual(claude_plugin.check_package({
            "skills/a/assets/diagram.png": png,
            ".claude-plugin/icon.png": png,
        }), [])
        # A text file with the same bytes still fails.
        self.assertTrue(claude_plugin.check_package({"skills/a/notes.md": png}))

    def test_write_package_replaces_everything_but_git(self):
        out = self.root / "out"
        (out / ".git").mkdir(parents=True)
        (out / ".git/HEAD").write_text("ref\n")
        (out / "stale").mkdir()
        (out / "stale/old.md").write_text("old\n")
        claude_plugin.write_package(out, {"README.md": b"new\n", "skills/a/SKILL.md": b"skill\n"})
        self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()),
                         [".git/HEAD", "README.md", "skills/a/SKILL.md"])

    def test_repository_package_builds_cleanly(self):
        files, errors = claude_plugin.package_files(REPO_ROOT)
        self.assertEqual(errors, [])
        # The generated install commands match the repository README.
        install = re.search(r"```\n(/plugin marketplace add .+\n/plugin install .+\n)```", files["README.md"].decode()).group(1)
        self.assertIn(install, (REPO_ROOT / "README.md").read_text())
        self.assertFalse(any(path.startswith(("evals/", "scripts/")) or "/evals/" in path or "/scripts/" in path
                             for path in files))
        plugin = json.loads(files[".claude-plugin/plugin.json"])
        self.assertEqual(plugin["version"], json.loads((REPO_ROOT / ".claude-plugin/plugin.json").read_text())["version"])


class ClaudePluginWorkflowTests(unittest.TestCase):
    def test_publish_workflow_is_scoped_and_validates_before_pushing(self):
        self.assertIn("permissions:\n  contents: read", WORKFLOW)
        self.assertIn("contents: write # push the claude-plugin branch", WORKFLOW)
        self.assertIn("persist-credentials: false", WORKFLOW)
        self.assertIn("--ignore-scripts", WORKFLOW)
        self.assertIn("cancel-in-progress: false", WORKFLOW)
        self.assertIn("PLUGIN_BRANCH: claude-plugin", WORKFLOW)
        self.assertIn('push --quiet origin "HEAD:refs/heads/$PLUGIN_BRANCH"', WORKFLOW)
        self.assertNotIn("--force", WORKFLOW)
        self.assertLess(WORKFLOW.index('claude_plugin.sh --validate'), WORKFLOW.index("git diff --cached --quiet"))
        self.assertLess(WORKFLOW.index("git diff --cached --quiet"), WORKFLOW.index("push --quiet"))
        # Only main is published, and only while the source commit is still its tip.
        self.assertIn("if: github.ref == 'refs/heads/main'", WORKFLOW)
        self.assertLess(WORKFLOW.index('if [[ "$main_sha" != "$SOURCE_SHA" ]]'), WORKFLOW.index("push --quiet"))
        for line in re.findall(r"uses: (\S+)", WORKFLOW):
            self.assertRegex(line, r"@[0-9a-f]{40}$")

    def test_ci_and_publish_use_the_same_claude_code_version(self):
        version = re.search(r'CLAUDE_CODE_VERSION: "(\d+\.\d+\.\d+)"', CI_WORKFLOW).group(1)
        self.assertIn(f'CLAUDE_CODE_VERSION: "{version}"', WORKFLOW)
        self.assertIn('bash scripts/claude_plugin.sh --validate "$RUNNER_TEMP/claude-plugin"', CI_WORKFLOW)

    def test_publish_runs_on_every_push_to_main(self):
        triggers = WORKFLOW[WORKFLOW.index("\non:\n"):WORKFLOW.index("\npermissions:")]
        self.assertIn("  push:\n    branches:\n      - main\n  workflow_dispatch:", triggers)
        self.assertNotIn("paths", triggers)

    def test_pull_requests_always_build_the_package(self):
        job = CI_WORKFLOW[CI_WORKFLOW.index("  marketplace-validation:"):]
        step = job[job.index("Build and validate the Claude plugin directory package"):]
        self.assertNotIn("if:", step)
        self.assertNotIn("--touched", CI_WORKFLOW)


if __name__ == "__main__":
    unittest.main()
