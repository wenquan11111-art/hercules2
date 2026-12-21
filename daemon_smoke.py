"""Create, then verify and remove, an API-only run across a Compose recreation."""

import json
import os
import subprocess
import sys
import threading
from http.cookiejar import CookieJar
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen
from uuid import uuid4

daemon = json.loads((Path(os.environ["HERCULES_HOME"]) / "daemon.json").read_text())
base = f"http://127.0.0.1:{daemon['port']}"
state = Path("/work/.hercules/docker-smoke.json")


def api(path, data=None, method=None):
    request = Request(
        base + "/api/" + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={"Authorization": f"Bearer {daemon['token']}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urlopen(request, timeout=5) as response:
            return json.load(response) if response.status != 204 else None
    except HTTPError as exc:
        raise RuntimeError(f"{request.method or request.get_method()} {path}: HTTP {exc.code}: {exc.read(400).decode(errors='replace')}") from None


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/ready" else 404)
        self.end_headers()

    def log_message(self, *_args):
        pass


def create():
    if state.exists():
        raise RuntimeError("verify the previous smoke run before creating another")
    login_url = subprocess.check_output(["hercules", "ui", "--print"], text=True).strip().splitlines()[-1]
    with build_opener(HTTPCookieProcessor(CookieJar())).open(login_url, timeout=5) as response:
        assert response.status == 200 and "text/html" in response.headers["Content-Type"]
    print("Authenticated UI returned HTML")

    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as fixture:
        thread = threading.Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        try:
            case = {
                "id": f"docker-smoke-{uuid4().hex}",
                "title": "Docker smoke: local HTTP",
                "status": "ready",
                "environment": {"base_url": f"http://127.0.0.1:{fixture.server_port}"},
                "steps": [{"action": "Check local fixture readiness", "api": {"method": "GET", "path": "/ready", "expect": {"status": 200}}}],
            }
            saved = api("cases", {"test_case": case})
            run_id = api("runs", {"case_path": saved["path"], "decider": "stub"})["run_id"]
            state.write_text(json.dumps({"name": saved["name"], "id": case["id"], "run_id": run_id}))
            until = monotonic() + 25
            while monotonic() < until:
                rerun = api(f"runs/{run_id}")
                status = rerun["status"]
                if status == "passed":
                    print("Daemon worker ran a saved case: passed")
                    return
                if status not in {"queued", "running"}:
                    raise RuntimeError(f"Smoke run ended with status {status}")
                sleep(0.25)
            raise TimeoutError("Smoke run did not finish")
        finally:
            fixture.shutdown()
            thread.join()


def verify():
    saved = json.loads(state.read_text())
    assert api(f"cases/{saved['name']}")["test_case"]["id"] == saved["id"]
    assert api(f"runs/{saved['run_id']}")["status"] == "passed"
    print("Saved case and passed run survived container recreation")
    api(f"runs/{saved['run_id']}", method="DELETE")
    api(f"cases/{saved['name']}", method="DELETE")
    state.unlink()


if __name__ == "__main__":
    {"create": create, "verify": verify}[sys.argv[1]]()
