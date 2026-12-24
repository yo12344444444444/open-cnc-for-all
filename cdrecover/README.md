# CDRecover

Finds posts that were deleted from a Discourse forum thread, and earlier versions of edited posts, using public sources only.

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py                      # the default thread, or: python run.py <thread-url>
```

Open `output/report.html`. Counts are in `output/SUMMARY.md`, data in `output/recovered.json`.

- Fetches are cached, so rerunning resumes. `--refresh` re-reads the live thread now.
- Every complete run also saves a copy of the live thread. Rerun now and then: anything deleted after your first run is then recovered exactly.
- `--offline` uses only the cache. `--max-snapshots 20` does a quick first pass.

| Method | Confidence | What it gives |
|---|---|---|
| Edit history | high | Exact old text and edit time, where the forum makes history public |
| Earlier runs of this tool | high | Exact text, dates bounded by your runs |
| Wayback Machine, archive.today | medium | Text at capture time, dates bounded by captures |
| Quotes in other posts | low | Excerpts only; the person quoting may have changed them |

A missing post number usually means a deletion, but moved posts and staff-only notes leave the same hole.

## Rules
Public sources only, for private reading. Don't repost recovered text or use it against anyone. The tool obeys robots.txt, throttles itself, and stops at refusals. `cache/`, `data/` and `output/` hold forum content and are git-ignored.
