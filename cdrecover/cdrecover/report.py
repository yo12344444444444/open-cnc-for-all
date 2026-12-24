"""recovered.json, SUMMARY.md and a single self-contained HTML page."""
import json, re
from collections import Counter
from difflib import SequenceMatcher
from html import escape
from pathlib import Path

LABEL = {"deleted": "Deleted post", "edited": "Earlier version", "hidden": "Hidden by flags"}
CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1c1e21;--mut:#5d636b;--line:#d9dce0;--del:#ffe0dc}
@media(prefers-color-scheme:dark){:root{--bg:#17191c;--fg:#e6e7e9;--mut:#a0a6ae;--line:#363a40;--del:#5b2620}}
body{background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem}
article{border-top:1px solid var(--line);padding:1rem 0}h1{font-size:1.5rem}h2{font-size:1.2rem;margin-top:2.5rem}
h3{font-size:1rem;margin:0}.m{color:var(--mut);font-size:.875rem;margin:.25rem 0}
.t{white-space:pre-wrap;overflow-wrap:anywhere;margin:.75rem 0}del{background:var(--del);text-decoration:none}
label{margin-right:1rem}table{border-collapse:collapse;width:100%;font-size:.875rem}td,th{text-align:left;padding:.3rem .5rem .3rem 0;border-bottom:1px solid var(--line);vertical-align:top}
.w{overflow-x:auto}.warn{border:1px solid var(--line);padding:.75rem;font-weight:600}
"""
JS = """
const boxes=[...document.querySelectorAll('input[data-f]')];
function go(){const on=boxes.filter(b=>b.checked).map(b=>b.dataset.f);
document.querySelectorAll('article').forEach(a=>a.hidden=!(on.includes(a.dataset.kind)&&on.includes(a.dataset.conf)))}
boxes.forEach(b=>b.onchange=go);
"""


def nice(ts):
    return ts[:16].replace("T", " ") + " UTC" if ts else "unknown"


def when(i):
    if i["date_exact"]:
        return f"Changed {nice(i['gone_after'])} (exact, from edit history)"
    return f"Disappeared between {nice(i['gone_after'])} and {nice(i['gone_before'])}"


def marked(old, new):
    """Old text with the words that didn't survive highlighted."""
    if not new:
        return escape(old)
    a, b = re.findall(r"\s+|[^\s]+", old), re.findall(r"\s+|[^\s]+", new)
    out = []
    for op, i1, i2, _, _ in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        t = escape("".join(a[i1:i2]))
        out.append(t if op == "equal" or not t.strip() else f"<del>{t}</del>")
    return "".join(out)


def _a(url, text):
    return f'<a href="{escape(url)}" rel="noreferrer">{escape(text)}</a>' if re.match(r"https?://", url or "") else escape(text)


def _article(i):
    kind = LABEL[i["kind"]] + (", quoted excerpt" if i["excerpt"] else "")
    methods = ", ".join(f"{_a(m['url'], m['method'])}: {m['confidence']}" for m in i["methods"])
    author = f"By {escape(i['author'])}" if i["author"] else "Author unknown"
    note = f'<p class="m">{escape(i["note"])}</p>' if i["note"] else ""
    return (f'<article data-kind="{i["kind"]}" data-conf="{i["confidence"]}">'
            f'<h3>{_a(i["live_url"], "Post #" + str(i["post_number"]))}: {kind}</h3>'
            f'<p class="m">{author}, posted {nice(i["created_at"])}. {when(i)}.</p>'
            f'<div class="t">{marked(i["text"], i["replaced_by"])}</div>{note}<p class="m">{methods}</p></article>')


def summary(live, items, gaps, status, url):
    deleted = {i["post_number"] for i in items if i["kind"] == "deleted"}
    by = Counter(i["methods"][0]["method"] for i in items)
    lines = ["# CDRecover summary", "", f"Thread: {url}", ""]
    if not live.available:
        lines += [f"**The live thread could not be read ({live.reason}).** Nothing can be called deleted "
                  "or edited without it, so there are no results.", ""]
    else:
        lines += [f"Compared with the live thread as of {nice(live.fetched_at)}.", "",
                  f"- Live posts read: {len(live.posts)}",
                  f"- Missing post numbers: {len(gaps)} ({sum(not g['content_recovered'] for g in gaps)} with no text found)",
                  f"- Deleted posts with text recovered: {len(deleted)}",
                  f"- Earlier versions of edited posts: {sum(i['kind'] == 'edited' for i in items)}",
                  f"- Posts hidden by flags with text recovered: {len({i['post_number'] for i in items if i['kind'] == 'hidden'})}", ""]
        if live.unreturned or live.problems:
            lines += [f"**The live read was incomplete** ({len(live.unreturned)} posts not served; "
                      f"{'; '.join(live.problems) or 'no error given'}). Missing numbers are not listed, and posts that could not be checked are left out. Rerun to finish.", ""]
        lines += ["## By best method", ""] + ([f"- {m}: {n}" for m, n in by.most_common()] or ["- none"]) + [""]
    lines += ["## Sources", ""] + [f"- {k}: {v}" for k, v in status.items()]
    return "\n".join(lines) + "\n"


def write(out, live, items, gaps, status, url):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "recovered.json").write_text(json.dumps(
        {"thread": url, "title": live.title, "live_fetched_at": live.fetched_at, "live_available": live.available,
         "live_complete": live.available and not (live.unreturned or live.problems),
         "sources": status, "items": items, "missing_numbers": gaps}, indent=1, ensure_ascii=False), "utf-8")
    (out / "SUMMARY.md").write_text(summary(live, items, gaps, status, url), "utf-8")
    warn = ""
    if not live.available:
        warn = f'<p class="warn">The live thread could not be read: {escape(live.reason)}. No comparison was possible.</p>'
    elif live.unreturned or live.problems:
        warn = '<p class="warn">The live read was incomplete, so missing numbers are not listed and posts that could not be checked are left out. Rerun to finish.</p>'
    count = Counter(i["kind"] for i in items) + Counter(i["confidence"] for i in items)
    boxes = "".join(f'<label><input type="checkbox" data-f="{f}" checked> {escape(t)} ({count[f]})</label>'
                    for f, t in [*LABEL.items(), ("high", "High"), ("medium", "Medium"), ("low", "Low")])
    rows = "".join(f"<tr><td>#{g['post_number']}</td><td>{'yes' if g['content_recovered'] else 'no'}</td>"
                   f"<td>{escape(g['author_hint'] or 'unknown')}</td><td>{', '.join('#%d' % r for r in g['replies']) or 'none'}</td>"
                   f"<td>{nice(g['posted_after'])} to {nice(g['posted_before'])}</td></tr>" for g in gaps)
    src = "".join(f"<tr><td>{escape(k)}</td><td>{escape(v)}</td></tr>" for k, v in status.items())
    (out / "report.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Recovered posts</title><style>{CSS}</style>
<h1>Recovered from: {_a(url, live.title or url)}</h1>
<p class="m">Compared with the live thread as of {nice(live.fetched_at)}. For private reading, not for reposting.</p>{warn}
<p>{boxes}</p>
{''.join(map(_article, items)) or '<p>No deleted or edited text was recovered.</p>'}
<h2>Missing post numbers</h2>
<p class="m">A missing number usually means a deleted post, but moved posts and staff-only notes leave the same hole.</p>
<div class="w"><table><tr><th>Post</th><th>Text found</th><th>Likely author</th><th>Replies still up</th><th>Posted between</th></tr>{rows}</table></div>
<h2>Sources checked</h2><div class="w"><table>{src}</table></div><script>{JS}</script></html>""", "utf-8")
