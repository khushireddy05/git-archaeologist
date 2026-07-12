<div align="center">

# 🕵️ GIT Archaeologist

### Find the commit that introduced a bug — then explain it and open the fix.

*Guided `git bisect` with an LLM layer. The AI proposes; the test runs decide.*

<img src="docs/preview.svg" alt="GIT Archaeologist — detective board UI" width="820" />

</div>

---

## The idea in one line

You give it a repo and a failing test. It walks history with **binary search**,
running the test at each step until it pins the **exact commit** that introduced
the regression — then an LLM explains *why* that change broke things and prepares
a one-click **revert PR**.

> **The principle that makes it trustworthy:**
> the LLM *proposes* which commits to look at; the **test run** *disposes*.
> Every conclusion is verified by actually running the test — nothing is
> hallucinated. **Correctness never depends on the model.**

---

## Why it's interesting

`git bisect` already finds the bad commit — but it's blind (every commit is
equally suspicious) and it never tells you *why*. GIT Archaeologist adds a brain
in two places, without ever letting the model be wrong:

- 🧠 **Smarter search** — the LLM reads the diffs and prioritises suspicious
  commits (the one touching `auth.py` over the one touching the README), often
  finding the culprit in fewer test runs.
- 💡 **Explanation + fix** — once the culprit is *proven*, the LLM explains the
  root cause and suggests a fix. `git bisect` can't do this.
- 📬 **One-click contribution** — prepares a revert PR (a real, correct fix,
  since the culprit is proven), turning "triage a regression" into "open a PR."

---

## Screenshots

> The image at the top is a UI preview. Running the app yourself takes ~5 seconds
> (below). To add real screenshots, drop PNGs into `docs/` and reference them here.

| Investigating (live) | Verdict + fix |
| --- | --- |
| Commit dots flip 🟢/🔴 as each is tested | Culprit, diff, explanation, suggested fix, Open-PR |

---

## How it works

```
failing test ─► confirm it fails at HEAD, passes at a known-good commit
             ─► binary search the range:  pick a commit ─► RUN THE TEST ─► narrow
             ─► first BAD commit  =  the culprit           (verified, not guessed)
             ─► LLM explains the culprit's diff  +  suggests a fix
             ─► prepare a revert PR  (mock preview, or real via GitHub MCP)
```

Two parts, deliberately separated:

- **`engine/`** — the deterministic core: binary search + test verification.
  **No AI.** Delete the `agent/` folder and it still finds the bug.
- **`agent/`** — the optional LLM layer: ranks suspects, explains the culprit.

---

## Is it "just a demo"? — No. It's a working tool with a free demo mode.

Everything runs **out of the box for $0**, using a built-in repo with a planted
bug and offline "mock" modes. Flip two switches and it works for real:

| Capability | Demo (default, free) | Real |
| --- | --- | --- |
| Find the culprit | ✅ real bisect on any local repo | ✅ same |
| Explain the culprit | 🧩 heuristic (offline, no key) | 🤖 Claude — set `ANTHROPIC_API_KEY`, use `--explainer claude` |
| Open the fix PR | 🧾 preview only (no login, nothing posted) | 📬 real PR — GitHub token + `--open-pr github` |

So the repo is honest: it *demonstrates* end-to-end at zero cost, and it *works*
end-to-end once you add a key/token.

---

## Quickstart

```bash
git clone https://github.com/khushireddy05/git-archaeologist
cd git-archaeologist
```

### 1. The web "detective board" (best demo) — no install

```bash
python3 web/server.py        # open http://localhost:8000
```
Click **Investigate** (leave inputs blank to use the built-in demo), watch the
timeline narrow to the culprit, then click **Open PR**.

### 2. The CLI

```bash
PYTHONPATH=src python3 fixtures/build_demo_repo.py    # builds a repo with a planted bug
# it prints a ready-to-run command; add:  --explainer mock --open-pr mock
```

### 3. The Git MCP server (needs Python ≥ 3.10)

```bash
python3.11 -m venv .venv && .venv/bin/pip install mcp
.venv/bin/python mcp_server/client_demo.py    # spawns the server, calls its tools
```

---

## The MCP angle (built, not just consumed)

This project ships a **custom read-only Git MCP server** (`mcp_server/`) that
exposes git as tools an LLM can *read* — `list_commits`, `get_diff`,
`commit_info`, `blame`. The destructive operations (checkout, running tests) are
**deliberately not exposed**; they stay in the deterministic engine.

> **Least privilege for agents:** the model can *look*, it can't *touch*. The
> tool bodies delegate to the same `GitCLI` the engine uses — one implementation
> of git access, consumed two ways.

Building the server (not just using one) demonstrates MCP from the **server
side** — the protocol, the tool schemas, the stdio transport.

---

## Opening real PRs (auth, honestly)

Clicking **Open PR** in the demo posts **nothing** and needs **no login** — it
prepares the revert branch locally and shows a preview. To open real PRs:

- **Your own repos (simple):** provide a GitHub **personal access token**, run a
  GitHub MCP server, and use `--open-pr github`. The tool acts as you — no
  per-click login.
- **Anyone → their repo (a real product):** would need **GitHub OAuth** so each
  visitor logs in and authorises the app. Intentionally out of scope here.

---

## Architecture

```
src/archaeologist/
├── domain/       Commit, BisectRange, TestVerdict, Culprit   (the vocabulary)
├── engine/       bisect.py, test_runner.py                    (deterministic — NO AI)
├── agent/        explainer.py  (MockExplainer + ClaudeExplainer)
├── tools/        git_port.py (interface) + git_cli.py         (the git seam)
├── publish/      fix_planner.py + publisher.py                (revert → PR)
└── cli/          main.py
mcp_server/       git_mcp_server.py + client_demo.py           (read-only Git MCP)
web/              server.py + index.html                       (detective board)
fixtures/         build_demo_repo.py                           (planted-bug repo)
```

Design choices worth noting: ports/adapters so mock↔real is a config flip;
correctness isolated from the LLM; least-privilege tool exposure over MCP.

---

## Tech

Python (stdlib-first — the core, CLI, web server, and demo all run on plain
`python3`), the Model Context Protocol (`mcp`), and the Anthropic SDK
(`claude-opus-4-8`) for the optional LLM layer.

---

## Roadmap

- [x] Deterministic bisect engine + CLI + planted-bug fixture
- [x] LLM culprit explanation + suggested fix (mock + Claude)
- [x] "Detective board" web UI (live timeline + verdict card)
- [x] Read-only Git **MCP server** + client demo
- [x] One-click fix PR (revert the culprit) — mock + GitHub MCP
- [ ] Point the Claude explainer *through* the MCP server (agent reads diffs itself)
- [ ] LLM suspect-ranking strategy

---

## Author

**Khushi Reddy Macha** — built as a portfolio project exploring agentic AI,
the Model Context Protocol, and grounded (verifiable) LLM tooling.

## License

MIT — see [LICENSE](LICENSE).
