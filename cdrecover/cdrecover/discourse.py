"""Live thread: every visible post, numbering gaps, public edit history."""
import json, re
from dataclasses import dataclass, field
from pathlib import Path

from .fetch import SourceUnavailable
from .parse import Capture, Post, post_from_json, posts_from_topic_json, soup

BATCH = 20


@dataclass
class Revision:
    number: int           # post number
    before: str
    after: str
    edited_at: str | None
    editor: str | None
    reason: str | None
    url: str
    rev: int


@dataclass
class Live:
    available: bool
    reason: str = ""
    title: str = ""
    fetched_at: str = ""
    highest: int = 0
    posts: dict = field(default_factory=dict)
    unreturned: list = field(default_factory=list)   # ids listed by the server but not served
    revisions: list = field(default_factory=list)
    revisions_refused: int = 0
    history_problem: str = ""
    problems: list = field(default_factory=list)

    def gaps(self):
        top = max([self.highest, *self.posts], default=0)
        return [n for n in range(1, top + 1) if n not in self.posts]


def parse_topic_url(url):
    m = re.match(r"(https?://[^/]+)/t/(?:([^/]+)/)?(\d+)(?:[/?.#]|$)", url)
    if not m:
        raise ValueError(f"Not a Discourse thread URL: {url}")
    return m[1], m[2] or "", int(m[3])


def columns(table_html):
    """Discourse's side_by_side_markdown diff table -> (old text, new text)."""
    old, new = [], []
    for tr in soup(table_html).select("tr"):
        td = tr.find_all("td", recursive=False)
        if len(td) != 2:
            continue
        for cell, other, side in ((td[0], td[1], old), (td[1], td[0], new)):
            # An empty cell beside a changed one means the line doesn't exist on this side.
            if cell.get_text() or not (other.get("class") or []):
                side.append(cell.get_text().rstrip("\n"))
    return "\n".join(old).strip(), "\n".join(new).strip()


def parse_revision(d, post_number, url):
    table = (d.get("body_changes") or {}).get("side_by_side_markdown")
    if not table:
        return None
    before, after = columns(table)
    if before == after:   # title/category/wiki-only edit
        return None
    return Revision(post_number, before, after, d.get("created_at"),
                    d.get("acting_user_name") or d.get("username"), d.get("edit_reason"), url,
                    d.get("current_revision") or 0)


def fetch_live(f, base, topic_id, max_age):
    try:
        page = f.get(f"{base}/t/{topic_id}.json", max_age)
    except SourceUnavailable as e:
        return Live(False, str(e))
    if page.status != 200:
        return Live(False, f"thread returned HTTP {page.status}")
    try:
        data = page.json()
    except ValueError:
        return Live(False, "thread did not return JSON (login or challenge page?)")
    live = Live(True, title=data.get("title", ""), fetched_at=page.fetched_at,
                highest=data.get("highest_post_number") or 0, posts=posts_from_topic_json(data, topic_id))
    ids = data["post_stream"].get("stream", [])
    have = {p.post_id for p in live.posts.values()}
    todo = [i for i in ids if i not in have]
    try:
        for i in range(0, len(todo), BATCH):
            q = "&".join(f"post_ids[]={x}" for x in todo[i:i + BATCH])
            r = f.get(f"{base}/t/{topic_id}/posts.json?{q}", max_age)
            for p in r.json()["post_stream"]["posts"] if r.status == 200 else []:
                live.posts[p["post_number"]] = post_from_json(p)
                have.add(p["id"])
    except (SourceUnavailable, ValueError) as e:
        live.problems.append(f"post pages: {e}")
    live.unreturned = [i for i in ids if i not in have]
    _fetch_revisions(f, base, live, max_age)
    return live


def _fetch_revisions(f, base, live, max_age):
    refused_in_a_row = 0
    for p in [p for p in live.posts.values() if p.extra.get("version", 1) > 1]:
        ref, seen = "latest", set()
        try:
            while ref and ref not in seen:
                seen.add(ref)
                url = f"{base}/posts/{p.post_id}/revisions/{ref}.json"
                r = f.get(url, max_age if ref == "latest" else None)
                if r.status != 200:
                    live.revisions_refused += 1   # history not public for this post: respect it
                    refused_in_a_row += 1
                    break
                refused_in_a_row = 0
                d = r.json()
                rev = parse_revision(d, p.number, url)
                if rev:
                    live.revisions.append(rev)
                ref = d.get("previous_revision")
        except (SourceUnavailable, ValueError) as e:
            live.history_problem = str(e)
            break
        if refused_in_a_row >= 3:
            live.history_problem = "stopped after 3 refusals in a row"
            break


def save_snapshot(live, folder):
    """Keep each complete look at the live thread, so later deletions are caught exactly."""
    if not live.available or live.unreturned or live.problems:
        return
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (live.fetched_at.replace(":", "") + ".json")
    if not out.exists():
        out.write_text(json.dumps({"seen_at": live.fetched_at,
                                   "posts": [p.__dict__ for p in live.posts.values()]}), "utf-8")


def load_snapshots(folder, before, url):
    out = []
    for p in sorted(Path(folder).glob("*.json")):
        d = json.loads(p.read_text("utf-8"))
        if d["seen_at"] < before:
            out.append(Capture("local-snapshot", d["seen_at"], url,
                               {x["number"]: Post(**x) for x in d["posts"]}))
    return out
