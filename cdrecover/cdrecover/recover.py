"""Merge every source, diff against live, bound the dates, label confidence."""
from .parse import ident, is_placeholder, key
from .quotes import extract, missing_part

CONFIDENCE = {"revision-history": "high", "local-snapshot": "high",
              "wayback": "medium", "archive-today": "medium", "quote-reconstruction": "low"}
RANK = {"high": 0, "medium": 1, "low": 2}


def _item(n, kind, text, **kw):
    base = dict(post_number=n, kind=kind, text=text, replaced_by=None, author=None, created_at=None,
                gone_after=None, gone_before=None, date_exact=False, methods=[], excerpt=False, note="")
    return {**base, **kw}


def _method(name, url, seen_at):
    return {"method": name, "confidence": CONFIDENCE[name], "url": url, "seen_at": seen_at}


def recover(live, captures, base, slug, topic_id):
    """-> (items, gaps). Empty unless live is readable: without it nothing can be called deleted."""
    if not live.available:
        return [], []
    link = lambda n: f"{base}/t/{slug or '-'}/{topic_id}/{n}"
    captures = sorted((c for c in captures if c.posts), key=lambda c: c.seen_at)
    items = []

    def is_gone(n, post_id=None):
        """True/False, or None when the live read was too incomplete to tell."""
        now = live.posts.get(n)
        if now:
            return is_placeholder(now.text) or bool(now.extra.get("user_deleted"))
        if live.unreturned and (post_id is None or post_id in live.unreturned):
            return None
        return True

    # 1. Edit history: exact text, exact time.
    final = {r.number: r for r in sorted(live.revisions, key=lambda r: r.rev)}
    for r in live.revisions:
        if is_placeholder(r.before) or not r.before:
            continue
        p = live.posts[r.number]
        # Changed back since, so nothing is lost. Compared exactly where possible: link-only edits count.
        if r.before == final[r.number].after or (
                is_placeholder(r.after) and ident(r.before) in (ident(p.text), ident(p.extra.get("raw", "")))):
            continue
        removed = is_placeholder(r.after) and is_gone(r.number)
        items.append(_item(r.number, "deleted" if removed else "edited", r.before,
                           replaced_by=None if is_placeholder(r.after) else r.after, author=p.author,
                           created_at=p.created_at, gone_after=r.edited_at, gone_before=r.edited_at,
                           date_exact=True, methods=[_method("revision-history", r.url, live.fetched_at)],
                           note=f"Edit reason: {r.reason}" if r.reason else ""))

    # 2. Archived captures vs live.
    for n in sorted({n for c in captures for n in c.posts}):
        seen = [(c, c.posts[n]) for c in captures if n in c.posts]
        real = [(c, p) for c, p in seen if not is_placeholder(p.text)]
        now = live.posts.get(n)
        gone = is_gone(n, next((p.post_id for _, p in seen if p.post_id), None))
        if gone is None:
            continue
        versions = {}
        for c, p in real:
            versions.setdefault(ident(p.text), []).append((c, p))
        newest = ident(real[-1][1].text) if real else None
        for k, obs in versions.items():
            if now and k in (ident(now.text), ident(now.extra.get("raw", ""))):
                continue
            last_c, last_p = obs[-1]
            deleted = gone and k == newest
            later = [c for c in captures if c.seen_at > last_c.seen_at and
                     (c.shows_absent(n) or (n in c.posts and ident(c.posts[n].text) != k))]
            methods = {}
            for c, _ in obs:  # newest sighting per source
                methods[c.source] = _method(c.source, c.url, c.seen_at)
            same = next((i for i in items if i["post_number"] == n and ident(i["text"]) == k), None)
            if same:
                same["methods"] += methods.values()
                continue
            following = [p for c, p in real if c.seen_at > last_c.seen_at]
            items.append(_item(
                n, ("hidden" if now and now.extra.get("hidden") else "deleted") if deleted else "edited", last_p.text,
                replaced_by=None if deleted else (following[0].text if following else now and now.text),
                author=last_p.author, created_at=last_p.created_at, gone_after=last_c.seen_at,
                gone_before=later[0].seen_at if later else live.fetched_at, methods=list(methods.values()),
                note="Hidden by community flags on the live site." if now and now.extra.get("hidden") else
                "Raw text compared with a rendered page; small differences may be formatting only."
                if now and not last_p.cooked else ""))

    # 3. Quotes of text no longer found in any known version.
    known = {}
    for n, p in live.posts.items():
        known.setdefault(n, set()).update({key(p.text), key(p.extra.get("raw", ""))})
    for c in captures:
        for n, p in c.posts.items():
            known.setdefault(n, set()).add(key(p.text))
    for i in items:
        known.setdefault(i["post_number"], set()).add(key(i["text"]))
    # Placeholders don't count as knowing the post.
    holders = [(p, link(p.number)) for p in live.posts.values()]
    holders += [(p, c.url) for c in captures for p in c.posts.values()]
    done = set()
    for p, url in holders:
        for q in extract(p, topic_id, url):
            if q.target >= q.by_number or (q.target, key(q.text)) in done:
                continue
            done.add((q.target, key(q.text)))
            gone = is_gone(q.target)
            if gone is not None and missing_part(q.text, known.get(q.target, set()), 1 if gone else 4):
                items.append(_item(
                    q.target, "deleted" if gone else "edited", q.text, excerpt=True, author=q.author,
                    gone_after=q.quoted_at, gone_before=live.fetched_at,
                    replaced_by=None, methods=[_method("quote-reconstruction", q.url, q.quoted_at)],
                    note=f"Excerpt quoted in post #{q.by_number}; the person quoting may have changed it."))

    for i in items:
        i["methods"].sort(key=lambda m: RANK[m["confidence"]])
        i["confidence"], i["live_url"] = i["methods"][0]["confidence"], link(i["post_number"])
    items.sort(key=lambda i: (i["post_number"], i["gone_before"] or ""))
    return items, _gaps(live, items)


def _gaps(live, items):
    """Numbers missing from the live thread, with whatever the neighbours reveal."""
    if live.unreturned:
        return []   # some numbers are merely unread
    have = {i["post_number"] for i in items}
    missing = sorted(set(live.gaps()) | {n for n in have if n not in live.posts})
    nums, out = sorted(live.posts), []
    for n in missing:
        prev = [x for x in nums if x < n]
        nxt = [x for x in nums if x > n]
        replies = [p for p in live.posts.values() if p.extra.get("reply_to_post_number") == n]
        who = {(p.extra.get("reply_to_user") or {}).get("username") for p in replies} - {None}
        out.append({"post_number": n, "content_recovered": n in have,
                    "author_hint": sorted(who)[0] if len(who) == 1 else None,
                    "replies": [p.number for p in replies],
                    "posted_after": live.posts[prev[-1]].created_at if prev else None,
                    "posted_before": live.posts[nxt[0]].created_at if nxt else None})
    return out
