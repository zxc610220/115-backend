"""Week 6 offline tests for CLI parsing and duplicate-call guard."""

import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import harness


class Week6RepeatGuardTests(unittest.TestCase):
    def test_same_tool_and_arguments_are_blocked_after_first_call(self):
        seen = {}
        first = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"notes.txt"}', seen
        )
        second = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"notes.txt"}', seen
        )

        self.assertTrue(first["ok"])
        self.assertFalse(second["ok"])
        self.assertEqual(second["error"]["type"], "duplicate_call_limit")

    def test_json_key_order_does_not_bypass_duplicate_guard(self):
        seen = {}
        first = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"notes.txt","unused":"x"}', seen
        )
        second = harness.dispatch_with_repeat_guard(
            "read_file", '{"unused":"x","path":"notes.txt"}', seen
        )
        self.assertEqual(first["ok"], second["ok"])
        self.assertEqual(second["error"]["type"], "duplicate_call_limit")

    def test_different_arguments_are_not_treated_as_duplicates(self):
        seen = {}
        first = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"notes.txt"}', seen
        )
        second = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"second.txt"}', seen
        )
        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])

    def test_dry_run_duplicate_call_is_still_limited(self):
        seen = {}
        first = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"notes.txt"}', seen, dry_run=True
        )
        second = harness.dispatch_with_repeat_guard(
            "read_file", '{"path":"notes.txt"}', seen, dry_run=True
        )
        self.assertTrue(first["ok"])
        self.assertTrue(first["result"]["preview"])
        self.assertEqual(second["error"]["type"], "duplicate_call_limit")

    def test_run_returns_duplicate_error_to_model_before_final(self):
        scripted = [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "read_file",
                        "arguments": '{"path":"notes.txt"}',
                    },
                }],
            },
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_2",
                    "type": "function",
                    "function": {
                        "name": "read_file",
                        "arguments": '{"path":"notes.txt"}',
                    },
                }],
            },
            {
                "role": "assistant",
                "content": "第二次相同的讀檔要求被 duplicate_call_limit 擋下。",
            },
        ]
        observed = []

        def fake_model(messages, stream, step):
            observed.append(json.loads(json.dumps(messages)))
            return scripted[len(observed) - 1]

        with patch.object(harness, "call_model", side_effect=fake_model):
            answer = harness.run(
                "重複讀取同一份 notes.txt，觀察重複呼叫限制。",
                io.StringIO(),
            )

        self.assertIn("duplicate_call_limit", answer)
        second_turn_results = [
            json.loads(message["content"])
            for message in observed[2]
            if message.get("role") == "tool"
        ]
        self.assertEqual(
            second_turn_results[-1]["error"]["type"],
            "duplicate_call_limit",
        )

    def test_cli_accepts_task_and_dry_run(self):
        args = harness.build_parser().parse_args(
            ["--dry-run", "Read notes.txt once and report the planned action."]
        )
        self.assertTrue(args.dry_run)
        self.assertEqual(
            args.task,
            "Read notes.txt once and report the planned action.",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
