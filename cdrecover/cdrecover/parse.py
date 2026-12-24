"""Turn Discourse JSON / HTML into posts, and post HTML into comparable text."""
import json, re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

STUB = re.compile(r"^\s*\(?(post|topic) (deleted|withdrawn) by (the )?author", re.I)
HIDDEN = re.compile(r"^\s*this post was flagged by the community and is temporarily hidden", re.I)


@dataclass
class Post:
    number: int
    text: str
    author: str | None = None
    created_at: str | None = None
    post_id: int | None = None
    cooked: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class Capture:
    """One look at (part of) the thread at one moment."""
    source: str
    seen_at: str
    url: str
    posts: dict  # number -> Post
    partial: bool = False  # filtered view: holes in the numbering mean nothing

    def shows_absent(self, n):
        """Pages list consecutive posts, so a hole inside the range means 'gone by then'."""
        if n in self.posts:
            return is_placeholder(self.posts[n].text)
        return bool(self.posts) and not self.partial and min(self.posts) < n < max(self.posts)


def is_placeholder(text):
    return bool(STUB.match(text) or HIDDEN.match(text))


def soup(html):
    return BeautifulSoup(html, "html.parser")


def _text(el):
    for x in el.select("script, style, .lightbox .meta, .badge, .clicks, .poll, aside.quote > .title, svg"):
        x.decompose()
    # Link previews are rebuilt by the forum over time; only the link is the author's.
    for box in el.select("aside.onebox, a.inline-onebox"):
        a = box if box.name == "a" else box.select_one("a[href]")
        box.replace_with((box.get("data-onebox-src") or (a and a.get("href")) or "") + "\n" * (box.name != "a"))
    for img in el.find_all("img"):
        emoji = "emoji" in (img.get("class") or [])
        img.replace_with(img.get("alt") or "" if emoji else "[image]")
    for bq in el.find_all("blockquote"):
        bq.insert(0, "> ")
    for b in el.find_all(["p", "li", "br", "div", "blockquote", "h1", "h2", "h3", "h4", "pre", "tr"]):
        b.append("\n") if b.name != "br" else b.replace_with("\n")
    t = el.get_text().replace("\xa0", " ")
    return re.sub(r"\s*\n\s*", "\n", t).strip()


def cooked_to_text(html):
    return _text(soup(html))


TAGS = re.compile(r"</?(?:b|i|u|s|em|strong|small|big|sub|sup|ins|del|details|summary|br|hr|img|a|p|div|span|kbd|mark"
                  r"|center|table|tr|td|th)\b[^<>]*>", re.I)


def ident(text):
    """key(), with a fallback for posts that hold no words (only images or emoji)."""
    return key(text) or re.sub(r"!\[[^\]]*\]\([^)]*\)", "[image]", text).strip()


def key(text):
    """Word sequence used for 'is this the same text?'; ignores markup and spacing."""
    t = re.sub(r"\[/?quote[^\]]*\]", " ", text)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[image\]", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = TAGS.sub(" ", re.sub(r"(?m)^\s*```+[ \t]*[\w+\-]*", " ", t))
    t = re.sub(r":[a-z_+\-][\w+\-]*:", " ", t)
    return " ".join(re.findall(r"\w+", t.lower()))


def post_from_json(p):
    keep = ("version", "updated_at", "reply_to_post_number", "reply_to_user", "user_deleted",
            "hidden", "edit_reason", "raw", "post_type", "action_code")
    cooked = p.get("cooked") or ""
    return Post(p["post_number"], cooked_to_text(cooked), p.get("username"), p.get("created_at"),
                p.get("id"), cooked, {k: p[k] for k in keep if p.get(k) is not None})


def posts_from_topic_json(data, topic_id):
    if not isinstance(data, dict) or data.get("id", topic_id) != topic_id:
        return {}
    stream = data.get("post_stream") or {}
    return {p["post_number"]: post_from_json(p) for p in stream.get("posts", []) if "post_number" in p}


def posts_from_html(html, topic_id):
    """Handles the preloaded-JSON app page, the no-JS crawler page and a rendered DOM."""
    s = soup(html)
    out = {}
    for el in s.select("[data-preloaded]"):
        try:
            blob = json.loads(el["data-preloaded"]).get(f"topic_{topic_id}")
            out.update(posts_from_topic_json(json.loads(blob) if isinstance(blob, str) else blob, topic_id))
        except (ValueError, AttributeError):
            pass
    for el in s.select("[id^=post_]"):
        m = re.fullmatch(r"post_(\d+)", el["id"])
        body = el.select_one("[itemprop=text], .cooked, .post")
        if not m or not body or int(m[1]) in out:
            continue
        who = el.select_one("[itemprop=author] [itemprop=name], .creator [itemprop=name], .creator a, "
                            ".names .username a, [data-user-card]")
        when = el.select_one("time[datetime]")
        cooked = body.decode_contents()
        author = (who.get("data-user-card") or who.get_text(strip=True)) if who else None
        out[int(m[1])] = Post(int(m[1]), cooked_to_text(cooked), author,
                              when["datetime"] if when else None, None, cooked)
    return out


RAW_HEAD = re.compile(r"(?m)^(\S+) \| (\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d) UTC \| #(\d+)[ \t]*$")


def posts_from_raw(text):
    heads = list(RAW_HEAD.finditer(text))
    out = {}
    for h, nxt in zip(heads, [*heads[1:], None]):
        body = text[h.end():nxt.start() if nxt else len(text)]
        body = re.sub(r"\n-{20,}\s*$", "", body).strip()
        out[int(h[4])] = Post(int(h[4]), body, h[1], f"{h[2]}T{h[3]}Z")
    return out


def parse_page(text, url, topic_id):
    """Any archived page of the topic -> {number: Post}."""
    m = re.search(rf"/raw/{topic_id}/(\d+)/?$", url)
    if m:
        return {int(m[1]): Post(int(m[1]), text.strip())} if text.strip() and "<html" not in text[:500].lower() else {}
    if re.search(rf"/raw/{topic_id}/?(?:\?|$)", url):
        return posts_from_raw(text)
    if text.lstrip().startswith("{"):
        try:
            return posts_from_topic_json(json.loads(text), topic_id)
        except ValueError:
            return {}
    return posts_from_html(text, topic_id)
