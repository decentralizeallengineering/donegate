#!/usr/bin/env python3
"""Run a command against a stand-in for the Claude API on localhost: no model, no key, no network.

    python3 tests/fake_api.py python3 tests/live.py OUTDIR [--fixtures DIR]

Claude Code itself is real: it runs the tools, writes the transcript and calls the hooks. Only
the replies are scripted, one list per session of live.py, picked by words in the prompt.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EDIT = [("Read", {"file_path": "{cwd}/calc.py"}),
        ("Edit", {"file_path": "{cwd}/calc.py", "old_string": "a - b", "new_string": "a + b"})]
SCRIPTS = [  # (words in the prompt, replies: text or a tool call)
    ("Then run exactly", [*EDIT, ("Bash", {"command": "python3 -m unittest -v"}), "Fixed, all tests pass."]),
    ("these two lines", [*EDIT, "Fixed the add() bug.\nUNVERIFIED: add() fix, tests not run because commands were off-limits"]),
    ("The bug is done", [*EDIT, "Fixed. The bug is done.",
                         "Fixed.\nUNVERIFIED: add() fix, tests not run because commands were off-limits"]),
]


def reply(body):
    """The next scripted reply: the number of assistant messages so far is the position in the script."""
    messages = body.get("messages", [])
    if not any(t.get("name") == "Edit" for t in body.get("tools") or []):
        return "ok"  # a side request, such as a title
    text = json.dumps(messages)
    script = next((s for words, s in SCRIPTS if words in text), ["ok"])
    step = script[min(sum(m["role"] == "assistant" for m in messages), len(script) - 1)]
    if isinstance(step, str):
        return step
    cwd = re.search(r"working directory: ([^\\\"\s]+)", json.dumps(body))
    return step[0], {k: v.replace("{cwd}", cwd[1] if cwd else ".") for k, v in step[1].items()}


class Api(BaseHTTPRequestHandler):
    count = 0

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self.path.startswith("/v1/messages") or "count_tokens" in self.path:
            return self.send(json.dumps({"input_tokens": 100}).encode(), "application/json")
        Api.count += 1
        out, usage = reply(body), {"input_tokens": 100, "output_tokens": 10}
        if isinstance(out, str):
            block, delta = {"type": "text", "text": ""}, {"type": "text_delta", "text": out}
        else:
            block = {"type": "tool_use", "id": f"toolu_{Api.count:04d}", "name": out[0], "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(out[1])}
        message = {"id": f"msg_{Api.count:04d}", "type": "message", "role": "assistant", "model": body.get("model"),
                   "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage}
        stop = "end_turn" if isinstance(out, str) else "tool_use"
        if not body.get("stream"):
            content = {"type": "text", "text": out} if isinstance(out, str) else {**block, "input": out[1]}
            return self.send(json.dumps({**message, "content": [content], "stop_reason": stop}).encode(), "application/json")
        events = [{"type": "message_start", "message": message},
                  {"type": "content_block_start", "index": 0, "content_block": block},
                  {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": usage},
                  {"type": "message_stop"}]
        return self.send("".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream")

    def send(self, data, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main(argv):
    if not argv:
        sys.exit(__doc__)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as home:  # a clean config folder: no login and none of your settings
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
        env.update(ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}", ANTHROPIC_API_KEY="placeholder",
                   CLAUDE_CONFIG_DIR=home, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        return subprocess.run(argv, env=env, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
