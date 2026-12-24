"""Wayback Machine and archive.today -> list of Capture."""
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlsplit

from .fetch import SourceUnavailable
from .parse import Capture, parse_page


def iso(ts):
    return datetime.strptime(ts[:14], "%Y%m%d%H%M%S").strftime("%Y-%m-%dT%H:%M:%SZ")


def is_partial(url):
    """Any query other than a page number may filter the posts shown."""
    return bool(re.search(r"\?(?!page=\d+$)", url))


def cdx_urls(base, slug, topic_id):
    host = urlsplit(base).netloc
    paths = [f"/t/{slug}/{topic_id}"] if slug else []
    paths += [f"/t/{topic_id}", f"/raw/{topic_id}"]
    return ["https://web.archive.org/cdx/search/cdx?url=" + quote(host + p, safe="/") +
            "&matchType=prefix&output=json&filter=statuscode:200&fl=timestamp,original,digest" for p in paths]


def parse_cdx(rows, topic_id):
    """-> {digest: [(timestamp, url), ...] oldest first}. Identical bytes are fetched once,
    but every timestamp is kept: it proves the content was still up then."""
    ours = re.compile(rf"/(?:t|raw)/(?:[^/]+/)?{topic_id}(?=[/.?#]|$)")
    out = {}
    for ts, url, digest in rows[1:]:
        if ours.search(url) and not re.search(r"\.rss|/print", url):
            out.setdefault(digest, set()).add((ts, url))
    return {d: sorted(v) for d, v in out.items()}


def wayback(f, base, slug, topic_id, max_age, limit=0):
    """Returns (captures, status line)."""
    groups, notes = {}, []
    try:
        for u in cdx_urls(base, slug, topic_id):
            r = f.get(u, max_age)
            if r.status != 200:
                notes.append(f"index returned HTTP {r.status}")
                continue
            for d, v in parse_cdx(r.json() or [[]], topic_id).items():
                groups[d] = sorted(set(groups.get(d, [])) | set(v))
    except (SourceUnavailable, ValueError) as e:
        notes.append(str(e))
    todo = sorted(groups.values())
    if limit and len(todo) > limit:
        notes.append(f"limited to {limit} of {len(todo)} distinct pages")
        todo = todo[:limit]
    captures, empty, failed, refused, row = [], 0, 0, 0, 0
    for seen in todo:
        ts, url = seen[0]
        try:
            r = f.get(f"https://web.archive.org/web/{ts}id_/{url}")
        except SourceUnavailable as e:
            failed += 1
            if "web.archive.org" in f.dead:
                notes.append(str(e))
                break
            continue
        if r.status != 200:
            refused, row = refused + 1, row + 1
            if row >= 3 and r.status in (401, 403):
                notes.append(f"stopped after 3 refusals in a row (HTTP {r.status})")
                break
            continue
        row = 0
        posts = parse_page(r.text, url, topic_id)
        if not posts:   # maybe a cached error page: ask again at most once a day
            try:
                posts = parse_page(f.get(r.url, 86400).text, url, topic_id)
            except SourceUnavailable:
                pass
        if not posts:
            empty += 1
            continue
        captures += [Capture("wayback", iso(t), f"https://web.archive.org/web/{t}/{u}", posts, is_partial(u))
                     for t, u in seen]
    line = f"{len(groups)} distinct archived pages, {len(captures)} dated captures parsed"
    if empty:
        line += f", {empty} pages held no readable posts"
    if refused:
        line += f", {refused} not served"
    if failed:
        line += f", {failed} failed"
    return captures, "; ".join([line, *notes])


def parse_timemap(text):
    out = []
    for m in re.finditer(r'<([^>]+)>;\s*rel="[^"]*\bmemento\b[^"]*";\s*datetime="([^"]+)"', text):
        when = parsedate_to_datetime(m[2]).astimezone(timezone.utc)
        out.append((when.strftime("%Y-%m-%dT%H:%M:%SZ"), m[1]))
    return sorted(set(out))


def archive_today(f, base, slug, topic_id, max_age):
    thread = f"{base}/t/{slug + '/' if slug else ''}{topic_id}"
    captures, unread = [], 0
    try:
        r = f.get(f"https://archive.ph/timemap/{thread}", max_age)
        if r.status == 404:
            return [], "no snapshots"
        if r.status != 200:
            return [], f"refused automated access (HTTP {r.status})"
        found = parse_timemap(r.text)
        for when, url in found:
            url = re.sub(r"^https?://archive\.\w+/", "https://archive.ph/", url)
            r = f.get(url)
            if r.status in (401, 403):
                return captures, f"{len(captures)} snapshots parsed; then refused (HTTP {r.status})"
            posts = parse_page(r.text, url, topic_id)
            if not posts:
                posts = parse_page(f.get(url, 86400).text, url, topic_id)
            if posts:
                captures.append(Capture("archive-today", when, url, posts))
            else:
                unread += 1
    except SourceUnavailable as e:
        return captures, f"{len(captures)} snapshots parsed; {e}"
    return captures, f"{len(found)} snapshots listed, {len(captures)} parsed, {unread} unreadable"
