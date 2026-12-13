"""iDIRECTORCode UI server by Billy Fouts. Stdlib only.
Serves index.html and POST /api/run connected to the real Python
executor (director_code.run_agent) on a fresh sandbox demo repo.
Run: python3 server.py [port]
"""
import json
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from director_code import public_report, run_agent

HERE = Path(__file__).resolve().parent
APP = "def add(a, b):\n    return a - b\n"
TEST = ("from app import add\n\n\ndef main():\n"
        "    assert add(2, 3) == 5\n    assert add(-1, 1) == 0\n")
RUNS = {"resolved": 0, "unresolved": 0, "denied": 0}


def run_demo(issue, brain_reply=""):
    with tempfile.TemporaryDirectory() as root:
        Path(root, "app.py").write_text(APP)
        Path(root, "test_app.py").write_text(TEST)
        brain = (lambda prompt: brain_reply) if brain_reply else None
        report = run_agent(root, issue, brain=brain,
                           brain_name="ui-brain-reply" if brain else "")
        out = public_report(report)
        out["app_py_after"] = Path(root, "app.py").read_text()
        RUNS[out["status"]] = RUNS.get(out["status"], 0) + 1
        return out


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, (HERE / "index.html").read_bytes(),
                       "text/html; charset=utf-8")
        elif self.path == "/api/health":
            self._send(200, json.dumps(
                {"ok": True, "name": "iDIRECTORCode",
                 "creator": "Billy Fouts", "runs": RUNS}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/api/run":
            self._send(404, json.dumps({"error": "not found"}))
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._send(400, json.dumps({"error": "bad json"}))
            return
        result = run_demo(str(payload.get("issue", "")),
                          str(payload.get("brain_reply", "")))
        self._send(200, json.dumps(result))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    print(f"iDIRECTORCode UI by Billy Fouts on http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
