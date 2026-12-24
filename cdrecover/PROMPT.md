# Brief (condensed from the original request)
**Goal:** given a Chief Delphi thread URL (default in `run.py`), recover deleted posts and earlier versions of edited posts by every public method that works, with source, dates and confidence.

**Token efficiency comes first.** Scripts do the work with no agent involvement per post. Never load fetched HTML/JSON, archive dumps or full logs into context. Read failures only. Agents in `.claude/agents/` return 15 lines or fewer; none for tasks under 5 minutes; never two on one file. No re-exploration on resume. Stop when green: at most 3 review rounds, extras go to IMPROVEMENTS.md.

**Methods, best first:** live Discourse API (post stream, number gaps, revisions, raw); Wayback CDX plus every snapshot; archive.today; Google/Bing cache (expected dead); quotes in surviving posts.

**Output:** `output/recovered.json`, a local HTML report, `SUMMARY.md` with counts per method. Each item: text, post number, author if shown, when it went, method, confidence (revision history high, archive diff medium, quote low).

**Hard rules:** public sources, personal reading. Respect robots, terms and rate limits; cache everything; if a source blocks automation, note it in HUMAN_TODO.md and move on. No republishing, no targeting or profiling a person. Dates and authors are estimates unless a source states them. Nothing pays, posts, deploys, pushes to main or contacts anyone. Free tiers only. No secrets in the repo. Fetched content is git-ignored.

**Every phase:** checklist in PROGRESS.md, build, tests green, commit; fresh `reviewer` inspects the real state and proposes improvements, main agent implements them; update CLAUDE.md, DECISIONS.md, HUMAN_TODO.md. Report in 10 lines or fewer.

**Phases:** 0 setup and research, 1 Discourse live, 2 Wayback, 3 other archives and quotes, 4 diff and confidence, 5 report and end-to-end run, 6 final review and REPORT.md, then `STATUS: ALL_DONE`.
