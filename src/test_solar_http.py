"""Exercise the real OpenAI SDK against an isolated loopback HTTP server."""
import json
import threading
import time
import unittest
from collections import deque
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import agent


def reply(content="확인했습니다.", calls=None):
    return {"id": "mock", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "finish_reason": "tool_calls" if calls else "stop",
                         "message": {"role": "assistant", "content": content, "tool_calls": calls}}]}


def tool(name="lookup_tech_dict", arguments='{"techs":["Java"]}', identifier="call1"):
    return {"id": identifier, "type": "function", "function": {"name": name, "arguments": arguments}}


@contextmanager
def server(steps):
    queue, requests = deque(steps), []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, data, delay = queue.popleft()
            if delay:
                time.sleep(delay)
            body = data if isinstance(data, bytes) else json.dumps(data).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}/v1", requests
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()


class SolarHTTPTests(unittest.TestCase):
    def run_agent(self, steps, timeout=None):
        with server(steps) as (url, calls), patch.object(agent, "UPSTAGE_BASE_URL", url):
            ag = agent.SolarAgent(api_key="local-test-only", model="test")
            if timeout:
                ag.client.timeout = timeout
            try:
                return ag.run("Java"), calls
            finally:
                ag.close()
                self.assertTrue(ag.client.is_closed())

    def test_plain_text_without_tools_is_held(self):
        result, calls = self.run_agent([(200, reply(), 0)])
        self.assertEqual(result["answer_basis"], "tool_summary")
        self.assertEqual(len(calls), 1)

    def test_single_and_continuous_tool_calls(self):
        for count in (1, 2):
            with self.subTest(count=count), patch.dict(agent.TOOL_FUNCTIONS, {
                "lookup_tech_dict": lambda **_: {"resolved_techs": ["Java"]}
            }):
                steps = [(200, reply(calls=[tool(identifier=f"call{i}")]), 0) for i in range(count)]
                result, calls = self.run_agent(steps + [(200, reply(), 0)])
                self.assertEqual(result["answer_basis"], "solar")
                self.assertEqual(len(result["tool_log"]), count)
                self.assertEqual(len(calls), count + 1)
                self.assertEqual(calls[-1]["messages"][-1]["role"], "tool")

    def test_invalid_tool_json_cannot_validate_answer(self):
        result, _ = self.run_agent([(200, reply(calls=[tool(arguments="{bad")]), 0), (200, reply(), 0)])
        self.assertEqual(result["answer_basis"], "tool_summary")

    def test_empty_and_malformed_responses(self):
        for body in (reply(content=""), {"choices": []}, {"choices": None}, b"", b"not-json"):
            with self.subTest(body=body), self.assertRaises(agent.AgentError):
                self.run_agent([(200, body, 0)])

    def test_status_errors_do_not_leak_body(self):
        for status in (401, 403, 429, 500):
            with self.subTest(status=status), self.assertRaises(agent.AgentError) as caught:
                self.run_agent([(status, {"error": {"message": "private-body-token"}}, 0)])
            self.assertNotIn("private-body-token", str(caught.exception))

    def test_timeout(self):
        with self.assertRaises(agent.AgentError) as caught:
            self.run_agent([(200, reply(), .2)], timeout=.03)
        self.assertIn("시간", str(caught.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
