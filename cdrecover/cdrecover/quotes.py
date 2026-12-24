"""Text that survives only because someone quoted it."""
import re
from dataclasses import dataclass

from .parse import cooked_to_text, key, soup


@dataclass
class Quote:
    target: int
    author: str | None
    text: str
    by_number: int
    quoted_at: str | None
    url: str


def extract(post, topic_id, url):
    out = []
    if "quote" not in post.cooked:
        return out
    for aside in soup(post.cooked).select("aside.quote[data-post]"):
        if aside.get("data-topic", str(topic_id)) != str(topic_id) or not aside["data-post"].isdigit():
            continue
        body = soup(str(aside.find("blockquote") or ""))
        for nested in body.select("aside.quote"):
            nested.decompose()
        inner = body.find("blockquote")
        text = cooked_to_text(inner.decode_contents()) if inner else ""
        if key(text):
            out.append(Quote(int(aside["data-post"]), aside.get("data-username"), text,
                             post.number, post.created_at, url))
    return out


def missing_part(quote_text, known_keys, min_words):
    """True if some run of the quote (split where the quoter elided) is in no known version.
    Plain substring test, because quotes often start or stop mid-word."""
    for part in re.split(r"\.{3,}|…|\[[^\]]{0,20}\]|\n", quote_text):
        k = key(part)
        if len(k.split()) >= min_words and not any(k in t for t in known_keys):
            return True
    return False
