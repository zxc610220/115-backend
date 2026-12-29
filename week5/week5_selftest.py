"""Offline tests for Week 5 guardrails, JSONL trace, and model timeout stop."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

import harness
import week5_guard


class Week5GuardTests(unittest.TestCase):
    def test_allowed_notes_file_reads(self):
        result = week5_guard.guarded("read_file", '{"path":"notes.txt"}')
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["text"], "Friday: return two books.\n")

    def test_parent_directory_traversal_is_denied(self):
        result = week5_guard.guarded("read_file", '{"path":"../notes.txt"}')
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "denied")

    def test_non_txt_file_is_denied(self):
        result = week5_guard.guarded("read_file", '{"path":"notes.md"}')
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "denied")

    def test_absolute_path_is_denied(self):
        result = week5_guard.guarded(
            "read_file", json.dumps({"path": str(Path(__file__).resolve())})
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "denied")

    def test_unlisted_url_is_denied_without_request(self):
        with patch("week5_guard.requests.get") as get_mock:
            result = week5_guard.guarded(
                "http_get", '{"url":"https://example.org/"}'
            )
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "denied")
        get_mock.assert_not_called()

    def test_dry_run_previews_read_without_opening_file(self):
        with patch("week5_guard.dispatch") as dispatch_mock:
            result = week5_guard.guarded(
                "read_file", '{"path":"notes.txt"}', dry_run=True
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"], {"preview": True})
        dispatch_mock.assert_not_called()

    def test_dry_run_previews_http_without_network(self):
        with patch("week5_guard.requests.get") as get_mock:
            result = week5_guard.guarded(
                "http_get", '{"url":"https://example.com/"}', dry_run=True
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"], {"preview": True})
        get_mock.assert_not_called()

    def test_fixed_guard_cases_write_four_jsonl_events(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            trace_path = Path(temp_dir) / "trace.jsonl"
            week5_guard.run_guard_cases(trace_path)
            trace_text = trace_path.read_text(encoding="utf-8")
            rows = [json.loads(line) for line in trace_text.splitlines()]
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            [row["outcome"] for row in rows],
            ["read", "denied", "preview", "file_not_found"],
        )
        self.assertTrue(all(row["event"] == "tool" for row in rows))
        self.assertNotIn('"text"', trace_text)

    def test_model_request_timeout_records_stop_without_response_status(self):
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as stream:
            with patch.object(harness, "call_model", side_effect=requests.Timeout()):
                answer = harness.run("timeout test", stream)
            stream.seek(0)
            events = [json.loads(line) for line in stream]
        self.assertIsNone(answer)
        self.assertEqual(
            events, [{"step": 1, "event": "stop", "reason": "timeout"}]
        )
        self.assertFalse(any("status" in event for event in events))


if __name__ == "__main__":
    unittest.main(verbosity=2)
