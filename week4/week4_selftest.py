"""Offline Week 4 dispatch tests; no Groq API key is required."""

import json
import os
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory

import week4_multi_tools as agent


class LocalHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/missing":
            self.send_response(404)
            body = b"not found"
        else:
            self.send_response(200)
            body = b"<p>hello from local test server</p>"
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class SilentSocketServer:
    """Accept one HTTP connection but keep it open beyond the request timeout."""

    def __init__(self):
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.host, self.port = self.listener.getsockname()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            connection, _ = self.listener.accept()
            with connection:
                time.sleep(12)
        except OSError:
            pass
        finally:
            self.listener.close()


class Week4DispatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http_server = ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler)
        cls.http_thread = threading.Thread(
            target=cls.http_server.serve_forever, daemon=True
        )
        cls.http_thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.http_server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.http_server.shutdown()
        cls.http_server.server_close()
        cls.http_thread.join(timeout=2)

    def test_unknown_tool(self):
        result = agent.dispatch("rm_rf", '{"path": "/"}')
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "unknown_tool")
        self.assertEqual(result["error"]["available"], ["http_get", "read_file"])

    def test_invalid_json(self):
        result = agent.dispatch("http_get", '{"url": ')
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "bad_arguments_json")

    def test_missing_required_argument(self):
        result = agent.dispatch("http_get", "{}")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "missing_argument")
        self.assertEqual(result["error"]["expected"], ["url"])

    def test_file_not_found(self):
        with TemporaryDirectory() as temp_dir:
            old_cwd = os.getcwd()
            try:
                os.chdir(temp_dir)
                result = agent.dispatch("read_file", '{"path": "notes.txt"}')
            finally:
                os.chdir(old_cwd)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "file_not_found")

    def test_http_200(self):
        result = agent.dispatch(
            "http_get", json.dumps({"url": self.base_url + "/"})
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["status_code"], 200)

    def test_http_404_is_still_successful_request(self):
        result = agent.dispatch(
            "http_get", json.dumps({"url": self.base_url + "/missing"})
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"]["status_code"], 404)

    def test_failed_tool_result_is_sent_to_next_model_turn(self):
        original_call_model = agent.call_model
        seen_messages = []
        scripted_calls = [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_read_missing",
                        "type": "function",
                        "function": {
                            "name": "read_file",
                            "arguments": '{"path": "missing_notes.txt"}',
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_http_get",
                        "type": "function",
                        "function": {
                            "name": "http_get",
                            "arguments": json.dumps({"url": self.base_url + "/"}),
                        },
                    }
                ],
            },
            {
                "role": "assistant",
                "content": "read_file 發生 file_not_found，之後改用 http_get 成功取得網頁。",
            },
        ]

        def stand_in_model(messages):
            seen_messages.append(json.loads(json.dumps(messages)))
            return scripted_calls[len(seen_messages) - 1]

        try:
            agent.call_model = stand_in_model
            answer = agent.run("先讀檔案；失敗後改抓網頁。")
        finally:
            agent.call_model = original_call_model

        self.assertIn("file_not_found", answer)
        self.assertGreaterEqual(len(seen_messages), 3)
        tool_results_on_second_turn = [
            json.loads(message["content"])
            for message in seen_messages[1]
            if message.get("role") == "tool"
        ]
        self.assertFalse(tool_results_on_second_turn[0]["ok"])
        self.assertEqual(
            tool_results_on_second_turn[0]["error"]["type"],
            "file_not_found",
        )

    def test_timeout(self):
        silent_server = SilentSocketServer()
        result = agent.dispatch(
            "http_get",
            json.dumps({"url": f"http://{silent_server.host}:{silent_server.port}/"}),
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"]["type"], "timeout")


if __name__ == "__main__":
    unittest.main(verbosity=2)
