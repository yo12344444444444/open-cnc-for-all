"""SYNTHETIC fixtures written from Discourse/CDX/Memento formats, not captured pages. See HUMAN_TODO.md."""
import json, sys
from html import escape
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).parents[1]))
import run
from cdrecover import archives, discourse, fetch, parse, quotes, report
from cdrecover.fetch import Fetcher, Page, SourceUnavailable

B, T = "https://forum.test", 77
URL = f"{B}/t/my-thread/{T}"


def post(n, html, **kw):
    return {"id": 1000 + n, "post_number": n, "username": f"user{n}", "cooked": html,
            "created_at": f"2026-01-{n:02d}T00:00:00.000Z", "version": 1, **kw}


def topic(posts, stream=None, highest=None):
    return {"id": T, "title": "My <thread>", "highest_post_number": highest or max(p["post_number"] for p in posts),
            "post_stream": {"posts": posts, "stream": stream or [p["id"] for p in posts]}}


def quote(n, text):
    return (f'<aside class="quote" data-username="user{n}" data-post="{n}" data-topic="{T}"><div class="title">user{n}:</div>'
            f'<blockquote><p>{text}</p></blockquote></aside><p>I agree</p>')


def crawler(posts):
    return "<html><body>" + "".join(
        f'<div id="post_{p["post_number"]}" itemprop="comment" class="topic-body crawler-post"><div class="crawler-post-meta">'
        f'<span class="creator" itemprop="author"><a href="/u/x"><span itemprop="name">{p["username"]}</span></a></span>'
        f'<time datetime="{p["created_at"]}">x</time></div><div class="post" itemprop="text">{p["cooked"]}</div></div>'
        for p in posts) + "</body></html>"


def rev(cur, prev, rows, at):
    trs = "".join(f"<tr>{a}{b}</tr>" for a, b in rows)
    return {"created_at": at, "current_revision": cur, "previous_revision": prev, "acting_user_name": "user2",
            "body_changes": {"side_by_side_markdown": f'<table class="markdown">{trs}</table>'}}


class Fake:
    def __init__(self, pages):
        self.pages, self.dead, self.asked = pages, {}, []

    def get(self, url, max_age=None):
        self.asked.append(url)
        v = self.pages.get(url, 404)
        if isinstance(v, Exception):
            raise v
        if isinstance(v, int):
            return Page(url, v, "", "2026-03-01T00:00:00Z")
        return Page(url, 200, v if isinstance(v, str) else json.dumps(v), "2026-03-01T00:00:00Z")


ORIG4 = "<p>secret &amp; <b>bold</b> prediction about water</p>"


@pytest.fixture
def world():
    live1 = [post(1, "<p>start</p>"), post(2, "<p>new text here</p>", version=2)]
    live2 = [post(5, quote(4, "secret &amp; bold prediction") + quote(6, "x"), reply_to_post_number=4, reply_to_user={"username": "user4"}),
             post(7, quote(3, "vanished words only quoted")),
             post(8, quote(1, "something user1 never wrote now")), post(9, "<p>end</p>")]
    old = [post(1, "<p>start</p>"), post(2, "<p>new text here</p>"), post(4, ORIG4), post(5, "<p>five original</p>")]
    pages = {f"{B}/t/{T}.json": topic(live1, [1001, 1002, 1005, 1007, 1008, 1009], 9),
             f"{B}/t/{T}/posts.json?post_ids[]=1005&post_ids[]=1007&post_ids[]=1008&post_ids[]=1009": topic(live2),
             f"{B}/posts/1002/revisions/latest.json": rev(2, None, [
                 ("<td>same</td>", "<td>same</td>"), ("<td></td>", "<td></td>"),
                 ('<td class="diff-del">old &lt;b&gt; <del>text</del></td>', '<td class="diff-ins">new <ins>text</ins></td>'),
                 ("<td></td>", '<td class="diff-ins">added</td>')], "2026-01-15T10:00:00.000Z")}
    cdx = archives.cdx_urls(B, "my-thread", T)
    pages[cdx[0]] = [["timestamp", "original", "digest"], ["20260110000000", URL, "AAA"], ["20260112000000", URL, "AAA"],
                     ["20260120000000", URL + "?page=1", "BBB"], ["20260111000000", URL + "8", "OTHER"]]
    pages[cdx[1]] = pages[cdx[2]] = []
    pages[f"https://web.archive.org/web/20260110000000id_/{URL}"] = crawler(old)
    pages[f"https://web.archive.org/web/20260120000000id_/{URL}?page=1"] = crawler([p for p in old if p["post_number"] != 4])
    return pages


def go(tmp_path, pages, name="output"):
    f = Fake(pages)
    code = run.main([URL, "--data", str(tmp_path / "data"), "--out", str(tmp_path / name)], f)
    return code, json.loads((tmp_path / name / "recovered.json").read_text("utf-8")), f


def pick(d, n, method=None):
    return [i for i in d["items"] if i["post_number"] == n and (not method or i["methods"][0]["method"] == method)]


def test_end_to_end(tmp_path, world):
    code, d, f = go(tmp_path, world)
    assert code == 0 and d["live_complete"]
    (four,) = pick(d, 4)
    assert (four["kind"], four["confidence"], four["author"]) == ("deleted", "medium", "user4")
    assert "secret & bold prediction about water" in four["text"]
    # Same bytes seen again on the 12th: the window tightens without a second download.
    assert (four["gone_after"], four["gone_before"]) == ("2026-01-12T00:00:00Z", "2026-01-20T00:00:00Z")
    assert not any("20260112" in u or "778" in u for u in f.asked)
    (r,) = pick(d, 2)
    assert r["text"] == "same\n\nold <b> text" and r["replaced_by"] == "same\n\nnew text\nadded"
    assert r["date_exact"] and r["confidence"] == "high"
    assert pick(d, 5)[0]["kind"] == "edited"
    (three,) = pick(d, 3)
    assert three["excerpt"] and three["confidence"] == "low" and three["kind"] == "deleted"
    assert pick(d, 1)[0]["kind"] == "edited"
    gaps = {g["post_number"]: g for g in d["missing_numbers"]}
    assert set(gaps) == {3, 4, 6} and gaps[4]["author_hint"] == "user4" and not gaps[6]["content_recovered"]


def test_live_down_claims_nothing(tmp_path, world):
    world[f"{B}/t/{T}.json"] = SourceUnavailable("blocked")
    code, d, _ = go(tmp_path, world)
    assert code == 2 and d["items"] == [] and "blocked" in (tmp_path / "output/SUMMARY.md").read_text()


def test_incomplete_live_is_flagged_and_not_saved(tmp_path, world):
    world[next(u for u in world if "posts.json" in u)] = SourceUnavailable("429")
    _, d, _ = go(tmp_path, world)
    assert not d["live_complete"] and not (tmp_path / "data").exists()
    assert "incomplete" in (tmp_path / "output/report.html").read_text("utf-8")


def test_earlier_run_catches_later_deletion(tmp_path, world):
    go(tmp_path, world)
    snap = next((tmp_path / "data").rglob("*.json"))
    d = json.loads(snap.read_text("utf-8"))
    d["seen_at"] = "2026-02-01T00:00:00Z"
    snap.write_text(json.dumps(d), "utf-8")
    u = next(u for u in world if "posts.json" in u)
    world[u]["post_stream"]["posts"][-1]["cooked"] = "<p>(post deleted by author)</p>"
    _, d, _ = go(tmp_path, world)
    (nine,) = pick(d, 9)
    assert nine["kind"] == "deleted" and nine["text"] == "end" and nine["confidence"] == "high"


def test_refused_history_is_respected(tmp_path, world):
    world[f"{B}/posts/1002/revisions/latest.json"] = 403
    _, d, _ = go(tmp_path, world)
    assert not pick(d, 2) and "not public for 1" in d["sources"]["Edit history"]


def test_report_escapes_untrusted_text(tmp_path, world):
    world[f"https://web.archive.org/web/20260110000000id_/{URL}"] = crawler([post(1, "<p>start</p>"), post(4, "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"), post(5, "z")])
    go(tmp_path, world)
    h = (tmp_path / "output/report.html").read_text("utf-8")
    assert "<script>alert" not in h and "&lt;script&gt;alert" in h


def test_page_formats_agree():
    blob = escape(json.dumps({f"topic_{T}": json.dumps(topic([post(4, ORIG4)]))}), quote=True)
    pages = [f'<div id="data-preloaded" data-preloaded="{blob}"></div>', crawler([post(4, ORIG4)]), json.dumps(topic([post(4, ORIG4)])),
             f'<article id="post_4"><div class="names"><span class="username"><a>user4</a></span></div><div class="cooked">{ORIG4}</div></article>']
    got = [parse.parse_page(p, URL, T)[4] for p in pages]
    assert len({(g.text, g.author) for g in got}) == 1
    assert parse.parse_page("raw *md*", f"{B}/raw/{T}/4", T)[4].text == "raw *md*"
    assert parse.parse_page(json.dumps({**topic([post(4, "x")]), "id": 5}), URL, T) == {}


def test_key_ignores_markup():
    assert parse.key("**Hi** [there](http://x) :smile: ![a](b)") == parse.key("Hi there\n[image]")


def test_quote_elision_and_nesting():
    assert not quotes.missing_part("one two ... five six", {"one two three four five six"}, 1)
    p = parse.Post(9, "", cooked=quote(4, "outer " + quote(3, "inner")))
    assert {(q.target, q.text) for q in quotes.extract(p, T, "")} >= {(3, "inner")}


def test_timemap():
    t = ('<http://archive.md/x>; rel="original",\n<http://archive.md/20260102030405/http://x>; rel="first memento"; '
         'datetime="Fri, 02 Jan 2026 03:04:05 GMT"')
    assert archives.parse_timemap(t) == [("2026-01-02T03:04:05Z", "http://archive.md/20260102030405/http://x")]


def test_robots():
    r = "User-agent: *\nDisallow: /u/\nDisallow: /t/*/*.rss\nAllow: /u/ok\n\nUser-agent: bad\nDisallow: /\n"
    assert [fetch.robots_allows(r, p) for p in ("/t/a/1.json", "/u/x", "/u/ok", "/t/a/1.rss")] == [True, False, True, False]


class Session:
    def __init__(self, replies):
        self.headers, self.replies, self.n = {}, replies, 0

    def get(self, url, timeout):
        self.n += 1
        code, hdr = (404, {}) if url.endswith("robots.txt") else self.replies.pop(0)
        return type("R", (), {"status_code": code, "headers": hdr, "text": "ok", "encoding": None})()


def test_fetch_backoff_cache_and_breaker(tmp_path):
    waits = []
    s = Session([(429, {"Retry-After": "7"}), (200, {})])
    f = Fetcher(tmp_path, session=s, sleep=waits.append)
    assert f.get("https://h.test/a").text == "ok" and 7 in waits
    n = s.n
    f.get("https://h.test/a")
    assert s.n == n
    s.replies = [(429, {"Retry-After": "9999"})]
    for _ in range(2):
        with pytest.raises(SourceUnavailable):
            f.get("https://h.test/b")
    assert s.n == n + 1
    with pytest.raises(SourceUnavailable):
        Fetcher(tmp_path, offline=True, session=s).get("https://h.test/new")


def test_bad_url():
    assert discourse.parse_topic_url(URL + "/12?u=x") == (B, "my-thread", T)
    with pytest.raises(ValueError):
        discourse.parse_topic_url("https://x.test/c/5")


# --- regressions from the fresh review ---
from cdrecover.discourse import Live, Revision
from cdrecover.parse import Capture, Post
from cdrecover.recover import recover


def P(n, html, **extra):
    return Post(n, parse.cooked_to_text(html), f"user{n}", None, 1000 + n, html, extra)


def cap(day, posts, partial=False):
    return Capture("wayback", f"2026-02-{day:02d}T00:00:00Z", "https://w.test", {p.number: p for p in posts}, partial)


def merge(live_posts, caps, **kw):
    live = Live(True, fetched_at="2026-03-01T00:00:00Z", highest=9, posts={p.number: p for p in live_posts}, **kw)
    return recover(live, caps, B, "s", T)


@pytest.mark.parametrize("html", ['<p><img src="a.png"></p>', '<p><img class="emoji" alt=":smile:"></p>'])
def test_wordless_post_is_not_an_edit(html):
    assert merge([P(1, html)], [cap(1, [P(1, html)])])[0] == []


def test_withdrawn_then_restored_is_not_deleted():
    r = Revision(1, "hello there", "(post deleted by author)", "2026-02-01T00:00:00Z", None, None, "", 2)
    assert merge([P(1, "<p>hello there</p>")], [], revisions=[r])[0] == []


def test_unserved_posts_are_never_called_deleted():
    caps = [cap(1, [P(1, "a"), P(2, "b"), P(3, "c")])]
    items, gaps = merge([P(1, "a")], caps, unreturned=[1002])
    assert [i["post_number"] for i in items] == [3] and gaps == []   # 3's id is not among the unserved


def test_filtered_page_does_not_bound_the_date():
    caps = [cap(1, [P(1, "a"), P(2, "b"), P(3, "c")]), cap(5, [P(1, "a"), P(3, "c")], partial=True)]
    (i,), _ = merge([P(1, "a"), P(3, "c")], caps)
    assert i["gone_before"] == "2026-03-01T00:00:00Z"
    assert [archives.is_partial(URL + q) for q in ("", "?page=2", "?filter=summary", "?page=2&u=x")] == [False, False, True, True]


def test_rendering_differences_are_not_edits():
    raw = Post(1, "see <b>this</b>\n```python\nx = 1\n```")
    box = '<p>look</p><aside class="onebox" data-onebox-src="https://g.test/r">{} stars</aside>'
    live = [P(1, "<p>see <b>this</b></p><pre><code>x = 1\n</code></pre>"), P(2, box.format(12))]
    assert merge(live, [cap(1, [raw, P(2, box.format(10))])])[0] == []


def test_raw_topic_page():
    t = "ann | 2026-01-01 10:00:00 UTC | #1\n\nhi\n\n-------------------------\n\nbob | 2026-01-02 10:00:00 UTC | #3\n\nyo\n"
    got = parse.parse_page(t, f"{B}/raw/{T}?page=1", T)
    assert {n: (p.author, p.text) for n, p in got.items()} == {1: ("ann", "hi"), 3: ("bob", "yo")}


def test_quoters_cuts_are_not_edits():
    known = {parse.key("I think the game will involve lots of water this year")}
    assert not quotes.missing_part("hink the game will involve lots of wat", known, 4)
    assert not quotes.missing_part("I think the game [snip] lots of water this year", known, 4)
    assert quotes.missing_part("the game will certainly be about space", known, 4)


def test_host_dropped_after_repeated_failures(tmp_path):
    s = Session([(503, {})] * 40)
    f = Fetcher(tmp_path, session=s, sleep=lambda _: None)
    for i in range(5):
        with pytest.raises(SourceUnavailable):
            f.get(f"https://h.test/{i}")
    assert len(s.replies) == 40 - 12 and "h.test" in f.dead


def test_retry_after_date():
    assert fetch.retry_seconds("Wed, 01 Jan 2098 00:00:00 GMT") > fetch.MAX_WAIT
    assert fetch.retry_seconds("7") == 7 and fetch.retry_seconds("") is None


def test_wayback_stops_when_refused(world):
    cdx = archives.cdx_urls(B, "my-thread", T)
    world[cdx[0]] = [["h"] * 3] + [[f"202601{d:02d}000000", URL, f"D{d}"] for d in range(1, 11)]
    for d in range(1, 11):
        world[f"https://web.archive.org/web/202601{d:02d}000000id_/{URL}"] = 403
    f = Fake(world)
    got, line = archives.wayback(f, B, "my-thread", T, 0)
    assert got == [] and "403" in line and sum("id_/" in u for u in f.asked) == 3


def test_link_only_edit_is_kept_and_reverted_text_is_not():
    R = lambda rev, a, b: Revision(1, a, b, "2026-02-01T00:00:00Z", None, None, "", rev)
    link = [R(2, "see [this](http://a.test)", "see [this](http://b.test)")]
    assert len(merge([P(1, "<p>see <a>this</a></p>")], [], revisions=link)[0]) == 1
    back = [R(3, "typo", "fine"), R(2, "fine", "typo")]
    assert [i["text"] for i in merge([P(1, "<p>fine</p>")], [], revisions=back)[0]] == ["typo"]


def test_live_site_diff_table_classes():
    """Markup as served by Chief Delphi on 2026-12-24."""
    t = ('<table class="markdown"><tr><td class="--previous">(<del>old</del>)</td><td class="--current"><ins>new </ins>(x)</td></tr>'
         '<tr><td></td><td class="--current"><ins>more</ins></td></tr></table>')
    assert discourse.columns(t) == ("(old)", "new (x)\nmore")
