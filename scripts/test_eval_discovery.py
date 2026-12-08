"""Tests for eval_discovery.py grading and transcript detection.

The Codex fixture mirrors a real `codex exec --json` transcript captured
from codex-cli 0.174.0 (command_execution items wrapping a shell read of
the selected SKILL.md; no dedicated skill event exists in that stream).
The Claude fixture mirrors the stream-json tool_use shape; its exact Skill
input field is additionally covered by scanning input values, so a field
rename upstream does not blind the detector silently.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import eval_discovery as ed
from test_discovery_schema import make_case, write_dataset  # reuse fixtures
import tempfile

import discovery_schema as ds

KNOWN = {"docker-build-strategies", "docker-sandboxes-lifecycle",
         "docker-sandboxes-network-credentials", "docker-compose-patterns"}


def codex_line(command: str, event_type: str = "item.completed", exit_code: int = 0) -> str:
    return json.dumps({"type": event_type,
                       "item": {"id": "item_1", "type": "command_execution",
                                "command": command, "exit_code": exit_code,
                                "status": "completed"}})


def claude_skill_line(skill_id: str) -> str:
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Skill", "input": {"command": skill_id}}]}})


def claude_read_line(path: str) -> str:
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Read", "input": {"file_path": path}}]}})


class CodexDetectionTests(unittest.TestCase):
    def test_skill_read_detected(self):
        lines = [codex_line('/bin/zsh -lc "cat /ws/.agents/skills/docker-build-strategies/SKILL.md"')]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN),
                         ["docker-build-strategies"])

    def test_item_started_not_double_counted(self):
        cmd = '/bin/zsh -lc "cat /ws/.agents/skills/docker-build-strategies/SKILL.md"'
        lines = [codex_line(cmd, "item.started"), codex_line(cmd)]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN),
                         ["docker-build-strategies"])

    def test_unknown_skill_path_ignored(self):
        lines = [codex_line('cat /ws/.agents/skills/not-a-real-skill/SKILL.md')]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN), [])

    def test_no_commands_means_no_invocations(self):
        lines = [json.dumps({"type": "item.completed",
                             "item": {"type": "agent_message", "text": "hi"}}),
                 "not json", ""]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN), [])

    def test_mention_without_read_not_counted(self):
        # A command that only names the path (echo, ls) never loaded the skill.
        lines = [codex_line('echo /ws/.agents/skills/docker-build-strategies/SKILL.md'),
                 codex_line('ls /ws/.agents/skills/docker-build-strategies/')]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN), [])

    def test_failed_read_not_counted(self):
        lines = [codex_line('cat /ws/.agents/skills/docker-build-strategies/SKILL.md',
                            exit_code=1)]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN), [])

    def test_multi_operand_read_counts_every_skill(self):
        # One cat can read several skills; all operands must be recorded, or
        # a boundary case could report an unexcused target when the owner
        # was read by the same command.
        lines = [codex_line('cat /ws/.agents/skills/docker-sandboxes-network-credentials/SKILL.md '
                            '/ws/.agents/skills/docker-sandboxes-lifecycle/SKILL.md')]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN),
                         ["docker-sandboxes-network-credentials",
                          "docker-sandboxes-lifecycle"])

    def test_read_segment_scoping(self):
        # The read verb only licenses its own command segment.
        lines = [codex_line('echo /ws/.agents/skills/docker-build-strategies/SKILL.md '
                            '&& cat /ws/.agents/skills/docker-sandboxes-lifecycle/SKILL.md')]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN),
                         ["docker-sandboxes-lifecycle"])

    def test_order_of_first_use_preserved(self):
        lines = [codex_line('cat /ws/.agents/skills/docker-sandboxes-lifecycle/SKILL.md'),
                 codex_line('cat /ws/.agents/skills/docker-build-strategies/SKILL.md'),
                 codex_line('cat /ws/.agents/skills/docker-sandboxes-lifecycle/SKILL.md')]
        self.assertEqual(ed.parse_codex_invocations(lines, KNOWN),
                         ["docker-sandboxes-lifecycle", "docker-build-strategies"])


class ClaudeDetectionTests(unittest.TestCase):
    def test_skill_tool_use_detected(self):
        lines = [claude_skill_line("docker-compose-patterns")]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN),
                         ["docker-compose-patterns"])

    def test_skill_arguments_not_credited_as_selections(self):
        # One Skill call selects one skill; ids appearing in its arguments
        # must not be credited as additional selections.
        lines = [json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill",
             "input": {"command": "docker-sandboxes-lifecycle",
                       "args": "compare with docker-sandboxes-network-credentials"}}]}})]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN),
                         ["docker-sandboxes-lifecycle"])

    def test_skill_tool_path_value_matches_id(self):
        lines = [json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill",
             "input": {"path": ".claude/skills/docker-compose-patterns"}}]}})]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN),
                         ["docker-compose-patterns"])

    def test_read_of_skill_path_detected_as_fallback(self):
        lines = [claude_read_line("/ws/.claude/skills/docker-sandboxes-lifecycle/SKILL.md")]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN),
                         ["docker-sandboxes-lifecycle"])

    def test_other_tools_ignored(self):
        lines = [json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash",
             "input": {"command": "echo docker-build-strategies"}}]}})]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN), [])

    def test_bash_echo_of_skill_path_not_counted(self):
        # Mentioning the path never loaded the skill.
        lines = [json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash",
             "input": {"command": "echo /ws/.claude/skills/docker-compose-patterns/SKILL.md"}}]}})]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN), [])

    def test_bash_read_of_skill_file_counted(self):
        lines = [json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash",
             "input": {"command": "cat /ws/.claude/skills/docker-compose-patterns/SKILL.md"}}]}})]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN),
                         ["docker-compose-patterns"])

    def test_read_of_non_skill_file_not_counted(self):
        lines = [claude_read_line("/ws/.claude/skills/docker-sandboxes-lifecycle/references/x.md")]
        self.assertEqual(ed.parse_claude_invocations(lines, KNOWN), [])

    def test_malformed_lines_skipped(self):
        self.assertEqual(ed.parse_claude_invocations(["{bad", "", "null"], KNOWN), [])


class GradeCaseTests(unittest.TestCase):
    def _case(self, **overrides):
        tmp = Path(tempfile.mkdtemp())
        cases, errors = ds.parse_dataset(write_dataset(tmp, [make_case(**overrides)]))
        assert not errors, errors
        return cases[0]

    def test_positive_two_of_three_passes(self):
        case = self._case()
        passed, _ = ed.grade_case(case, [["docker-compose-patterns"],
                                         ["docker-compose-patterns"], []])
        self.assertTrue(passed)

    def test_positive_one_of_three_fails(self):
        case = self._case()
        passed, _ = ed.grade_case(case, [["docker-compose-patterns"], [], []])
        self.assertFalse(passed)

    def _boundary(self, scope="task-level"):
        return self._case(
            case_id="nc-reattach", category="boundary-negative",
            expected_target_activation=False,
            target_skill_id="docker-sandboxes-network-credentials",
            expected_owning_skill="docker-sandboxes-lifecycle",
            exclusion_text="Quoted routing text of enough length here.",
            evaluation_scope=scope)

    def test_boundary_negative_clean_owner_routing_passes(self):
        case = self._boundary()
        reps = [["docker-sandboxes-lifecycle"]] * 3
        self.assertTrue(ed.grade_case(case, reps)[0])

    def test_boundary_negative_ruled_out_exemption(self):
        # Target read then owner reached: diligence, not a routing failure.
        case = self._boundary()
        reps = [["docker-sandboxes-network-credentials", "docker-sandboxes-lifecycle"]] * 3
        self.assertTrue(ed.grade_case(case, reps)[0])

    def test_boundary_negative_unexcused_target_fails(self):
        case = self._boundary()
        reps = [["docker-sandboxes-network-credentials"],
                ["docker-sandboxes-lifecycle"], ["docker-sandboxes-lifecycle"]]
        self.assertFalse(ed.grade_case(case, reps)[0])

    def test_boundary_negative_owner_below_threshold_fails(self):
        case = self._boundary()
        reps = [["docker-sandboxes-lifecycle"], [], []]
        self.assertFalse(ed.grade_case(case, reps)[0])

    def test_first_skill_selection_scope_has_no_exemption(self):
        case = self._boundary(scope="first-skill-selection")
        reps = [["docker-sandboxes-network-credentials", "docker-sandboxes-lifecycle"]] * 3
        self.assertFalse(ed.grade_case(case, reps)[0])

    def test_out_of_domain_any_invocation_fails(self):
        case = self._case(category="out-of-domain", target_skill_id=None,
                          expected_target_activation=False, description_sha256=None)
        self.assertTrue(ed.grade_case(case, [[], [], []])[0])
        self.assertFalse(ed.grade_case(case, [[], ["docker-build-strategies"], []])[0])


class RepeatValidationTests(unittest.TestCase):
    def test_nonpositive_repeat_refused(self):
        # Zero repetitions would vacuously pass every case; run_live must
        # refuse before any dataset or agent work.
        import argparse
        for bad in (0, -1):
            args = argparse.Namespace(repeat=bad, agent="claude", skill=None,
                                      case=None, model=None, agent_bin=None,
                                      out=".eval-discovery")
            self.assertEqual(ed.run_live(args), 1)


class HarnessTests(unittest.TestCase):
    def _env(self, agent):
        import eval_harness
        with mock.patch.object(eval_harness, "refresh_docker_gateway_token"), \
             mock.patch.object(eval_harness, "get_docker_gateway_token",
                               return_value="gw-token"), \
             mock.patch.dict("os.environ", {
                 "DOCKERPUBLICBOT_USERNAME": "bot",
                 "DOCKERPUBLICBOT_READ_PAT": "hub-secret",
                 "ANTHROPIC_API_KEY": "personal-key",
                 "CLAUDE_CONFIG_DIR": "/home/user/.claude",
                 "PATH": "/usr/bin",
             }, clear=True):
            return eval_harness.build_agent_env(agent, Path("/tmp/root"))

    def test_claude_env_drops_hub_and_personal_credentials(self):
        env = self._env("claude")
        self.assertEqual(env["DOCKER_GATEWAY_TOKEN"], "gw-token")
        self.assertEqual(env["ANTHROPIC_AUTH_TOKEN"], "gw-token")
        self.assertIn("gw.docker.com", env["ANTHROPIC_BASE_URL"])
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], "/tmp/root/claude-config")
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn("DOCKERPUBLICBOT_USERNAME", env)
        self.assertNotIn("DOCKERPUBLICBOT_READ_PAT", env)

    def test_codex_env_drops_hub_credentials_only(self):
        env = self._env("codex")
        self.assertEqual(env["DOCKER_GATEWAY_TOKEN"], "gw-token")
        self.assertNotIn("DOCKERPUBLICBOT_READ_PAT", env)

    def test_completion_error_requires_completion_event(self):
        import tempfile
        import eval_harness
        tmp = Path(tempfile.mkdtemp())
        transcript = tmp / "transcript.jsonl"
        # Codex: exit 0 but no turn.completed event is not a success.
        transcript.write_text(json.dumps({"type": "turn.started"}) + "\n")
        self.assertIsNotNone(eval_harness.completion_error(transcript, "codex", 0, False))
        transcript.write_text(json.dumps({"type": "turn.completed"}) + "\n")
        self.assertIsNone(eval_harness.completion_error(transcript, "codex", 0, False))
        # Nonzero exit and timeout are never successes.
        self.assertIsNotNone(eval_harness.completion_error(transcript, "codex", 1, False))
        self.assertIsNotNone(eval_harness.completion_error(transcript, "codex", 0, True))
        # Claude: an error result event fails even with exit 0.
        transcript.write_text(json.dumps({"type": "result", "is_error": True,
                                          "subtype": "error"}) + "\n")
        self.assertIsNotNone(eval_harness.completion_error(transcript, "claude", 0, False))
        transcript.write_text(json.dumps({"type": "result", "subtype": "success"}) + "\n")
        self.assertIsNone(eval_harness.completion_error(transcript, "claude", 0, False))


    def test_failed_env_setup_removes_workspace(self):
        import eval_harness
        created: list[Path] = []
        real_prepare = eval_harness.prepare_discovery_workspace

        def tracking_prepare(agent, skills_root=None):
            root = real_prepare(agent, skills_root)
            created.append(root)
            return root

        import tempfile
        run_dir = Path(tempfile.mkdtemp())
        with mock.patch.object(eval_harness, "prepare_discovery_workspace",
                               side_effect=tracking_prepare), \
             mock.patch.object(eval_harness, "build_agent_env",
                               side_effect=RuntimeError("no gateway token")):
            with self.assertRaises(RuntimeError):
                eval_harness.run_agent_once("codex", "a prompt", run_dir)
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists(),
                         "workspace must be removed when env setup fails")


class CalibrationTests(unittest.TestCase):
    def test_never_invoking_run_fails_every_positive(self):
        tmp = Path(tempfile.mkdtemp())
        cases, _ = ds.parse_dataset(write_dataset(tmp, [make_case()]))
        self.assertFalse(ed.grade_case(cases[0], [[], [], []])[0])

    def test_always_invoke_target_fails_every_negative(self):
        tmp = Path(tempfile.mkdtemp())
        cases, _ = ds.parse_dataset(write_dataset(tmp, [make_case(
            case_id="nc-x", category="boundary-negative",
            expected_target_activation=False,
            target_skill_id="docker-sandboxes-network-credentials",
            expected_owning_skill="docker-sandboxes-lifecycle",
            exclusion_text="Quoted routing text of enough length here.")]))
        reps = [["docker-sandboxes-network-credentials"]] * 3
        self.assertFalse(ed.grade_case(cases[0], reps)[0])


if __name__ == "__main__":
    unittest.main()
