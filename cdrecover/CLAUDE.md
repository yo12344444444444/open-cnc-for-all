# CDRecover: orientation
Read this, PROGRESS.md and DECISIONS.md, then work. Full brief: PROMPT.md. This folder is self-contained; the rest of the repo is unrelated CNC CAD files, don't touch it.

Target: Windows, Python 3.11+, venv in `.venv`. Built and tested on Linux; not yet run on Windows.

| File | Does |
|---|---|
| `run.py` | Whole pipeline |
| `cdrecover/fetch.py` | HTTP: robots, throttle, back-off, cache, per-host breaker |
| `cdrecover/parse.py` | JSON/HTML to posts; `key()` decides "same text" |
| `cdrecover/discourse.py` | Live thread, edit history, local snapshots |
| `cdrecover/archives.py` | Wayback, archive.today |
| `cdrecover/quotes.py` | Quote mining |
| `cdrecover/recover.py` | Merge, diff, date bounds, confidence |
| `cdrecover/report.py` | JSON, SUMMARY.md, HTML |

Test: `python -m pytest -q --tb=short`. No live calls in tests.

Rules: never load fetched pages or recovered text into context; check counts with code. Never publish recovered content. Never get around a refusal: log it in HUMAN_TODO.md. Don't push.
