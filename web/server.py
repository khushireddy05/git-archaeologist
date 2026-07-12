"""Zero-dependency web backend for the detective board.

Uses only the Python stdlib (http.server). Serves one static page and one
Server-Sent-Events endpoint that runs the real bisect engine + explainer and
streams every test result as it happens. Swap-in for FastAPI later if desired.

Run:  python3 web/server.py   ->  http://localhost:8000
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from archaeologist.agent.explainer import build_explainer  # noqa: E402
from archaeologist.config import Settings  # noqa: E402
from archaeologist.domain.models import Commit  # noqa: E402
from archaeologist.engine.bisect import BisectEngine  # noqa: E402
from archaeologist.engine.test_runner import TestRunner  # noqa: E402
from archaeologist.publish.fix_planner import build_fix_plan  # noqa: E402
from archaeologist.publish.publisher import build_publisher  # noqa: E402
from archaeologist.tools.git_cli import GitCLI  # noqa: E402

INDEX = (Path(__file__).parent / "index.html").read_text()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            body = INDEX.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif u.path == "/api/run":
            self._run(parse_qs(u.query))
        elif u.path == "/api/openpr":
            self._openpr(parse_qs(u.query))
        else:
            self.send_response(404)
            self.end_headers()

    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _openpr(self, q):
        repo = (q.get("repo") or [""])[0]
        sha = (q.get("sha") or [""])[0]
        mode = (q.get("mode") or ["mock"])[0]
        try:
            git = GitCLI(repo)
            original = git.current_ref()
            try:
                info = git.commit_info(sha)
                culprit = Commit(sha=info["sha"], author=info["author"],
                                 date=info["date"], message=info["subject"])
                plan = build_fix_plan(git, culprit, "the failing test")
                self._json(build_publisher(mode).open_pr(plan))
            finally:
                git.checkout(original)
        except Exception as e:
            self._json({"error": str(e)})

    # --- SSE helpers ---------------------------------------------------------
    def _open_stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        # large reconnect delay so a closed stream doesn't auto-re-run the bisect
        self.wfile.write(b"retry: 3600000\n\n")
        self.wfile.flush()

    def _sse(self, event, data):
        self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
        self.wfile.flush()

    # --- the run ------------------------------------------------------------
    def _run(self, q):
        self._open_stream()
        try:
            repo = (q.get("repo") or [""])[0].strip()
            good = (q.get("good") or [""])[0].strip()
            test = (q.get("test") or [""])[0].strip()
            mode = (q.get("explainer") or ["auto"])[0]

            if not repo:  # no inputs -> build & bisect the built-in demo
                from fixtures.build_demo_repo import build
                info = build(str(ROOT / "demo-app"))
                repo, good, test = info["repo"], info["good"], info["test"]
                self._sse("log", {"msg": "Built demo repo with a planted bug."})

            git = GitCLI(repo)
            runner = TestRunner(git, repo, test, timeout=60)
            original = git.current_ref()
            try:
                good_sha, bad_sha = git.resolve(good), git.resolve("HEAD")
                commits = git.list_commits(good_sha, bad_sha)
                self._sse("init", {
                    "good": good_sha[:7], "bad": bad_sha[:7],
                    "commits": [{"sha": c.sha[:7], "msg": c.message} for c in commits],
                })

                vb = runner.run_at(bad_sha)
                self._sse("test", {"sha": bad_sha[:7], "verdict": vb.verdict.value,
                                   "remaining": len(commits)})
                if vb.verdict.value != "bad":
                    self._sse("error", {"msg": "Test passes at HEAD — no bug to find."})
                    return
                vg = runner.run_at(good_sha)
                self._sse("test", {"sha": good_sha[:7], "verdict": vg.verdict.value,
                                   "remaining": len(commits)})
                if vg.verdict.value != "good":
                    self._sse("error", {"msg": "Test also fails at --good; pick an earlier commit."})
                    return

                self._sse("log", {"msg": "Searching history…"})
                engine = BisectEngine(
                    git, runner,
                    on_test=lambda c, v, span: self._sse(
                        "test", {"sha": c.sha[:7], "verdict": v.verdict.value, "remaining": span}),
                )
                culprit = engine.find(good_sha, bad_sha)
                diff = git.get_diff(culprit.sha)

                self._sse("log", {"msg": "Analyzing culprit…"})
                explainer = build_explainer(mode, Settings())
                explanation, fix = explainer.explain(diff, vb.output, culprit.message)
                self._sse("culprit", {
                    "sha": culprit.sha[:7], "full_sha": culprit.sha, "repo": repo,
                    "base": original, "message": culprit.message,
                    "author": culprit.author, "date": culprit.date,
                    "diff": diff, "explanation": explanation, "fix": fix,
                    "explainer": type(explainer).__name__.replace("Explainer", "").lower(),
                })
            finally:
                git.checkout(original)
        except BrokenPipeError:
            pass
        except Exception as e:  # surface any error to the UI
            try:
                self._sse("error", {"msg": str(e)})
            except Exception:
                pass


def main():
    port = int(os.environ.get("PORT", "8000"))
    print(f"🕵️  Detective board:  http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
