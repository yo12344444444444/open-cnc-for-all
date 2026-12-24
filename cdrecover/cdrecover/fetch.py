"""Polite HTTP: robots.txt, per-host throttle, back-off, disk cache."""
import hashlib, json, re, time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

UA = "CDRecover/0.1 (personal research; reads one thread, cached and throttled)"
AGENT_TOKEN = "cdrecover"
DELAY = {"web.archive.org": 5.0, "archive.ph": 10.0}
DEFAULT_DELAY = 2.0
MAX_WAIT = 300  # a server asking for longer than this ends the source for this run


class SourceUnavailable(Exception):
    """This host can't be used now (blocked, rate-limited out, robots, network)."""


@dataclass
class Page:
    url: str
    status: int
    text: str
    fetched_at: str
    content_type: str = ""

    def json(self):
        return json.loads(self.text)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def retry_seconds(value):
    """Retry-After is either seconds or an HTTP date."""
    if value.strip().isdigit():
        return int(value)
    try:
        return max(0, int((parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()))
    except (TypeError, ValueError):
        return None


def _rule_regex(path):
    end = path.endswith("$")
    body = "".join(".*" if c == "*" else re.escape(c) for c in path.rstrip("$"))
    return re.compile(body + ("$" if end else ""))


def robots_allows(robots_txt, target, agent=AGENT_TOKEN):
    """RFC 9309 matching (longest rule wins, * and $ supported)."""
    groups, names, rules, in_rules = {}, [], [], True
    for line in robots_txt.splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        field, value = (s.strip() for s in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if in_rules:
                names, in_rules = [], False
            names.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif field in ("allow", "disallow"):
            in_rules = True
            for n in names:
                if value:
                    groups[n].append((field == "allow", value))
    rules = groups.get(agent, groups.get("*", []))
    hits = [(len(p), ok) for ok, p in rules if _rule_regex(p).match(target)]
    return max(hits)[1] if hits else True


class Fetcher:
    def __init__(self, cache_dir="cache", offline=False, session=None, sleep=time.sleep):
        self.dir, self.offline, self.sleep = Path(cache_dir), offline, sleep
        self.s = session or requests.Session()
        self.s.headers["User-Agent"] = UA
        self.last, self.dead, self.robots, self.fails = {}, {}, {}, {}
        self.network_calls = 0

    def _path(self, url):
        host = urlsplit(url).netloc.replace(":", "_")
        return self.dir / host / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")

    def get(self, url, max_age=None):
        """max_age in seconds; None = cached copy is good forever.
        Returns any 2xx/4xx page (caller decides); raises SourceUnavailable otherwise."""
        p = self._path(url)
        if p.exists():
            page = Page(**json.loads(p.read_text("utf-8")))
            age = time.time() - datetime.fromisoformat(page.fetched_at.replace("Z", "+00:00")).timestamp()
            if self.offline or max_age is None or age < max_age:
                return page
        host = urlsplit(url).netloc
        if self.offline:
            raise SourceUnavailable(f"{host}: not in cache (offline run)")
        if host in self.dead:
            raise SourceUnavailable(self.dead[host])
        self._check_robots(url)
        page = self._request(url)
        # Refusals are not cached, so a later run can try again.
        if page.status < 400 or page.status in (404, 410):
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(page.__dict__), "utf-8")
            tmp.replace(p)
        return page

    def _check_robots(self, url):
        u = urlsplit(url)
        if u.netloc not in self.robots:
            r = self._request(f"{u.scheme}://{u.netloc}/robots.txt")
            self.robots[u.netloc] = r.text if r.status < 300 else ""
        target = u.path + (f"?{u.query}" if u.query else "")
        if not robots_allows(self.robots[u.netloc], target):
            raise SourceUnavailable(f"{u.netloc}: robots.txt disallows {u.path}")

    def _kill(self, host, why):
        self.dead[host] = f"{host}: {why}"
        raise SourceUnavailable(self.dead[host])

    def _request(self, url, tries=4):
        host = urlsplit(url).netloc
        delay = DELAY.get(host, DEFAULT_DELAY)
        why = ""
        for attempt in range(tries):
            wait = self.last.get(host, 0) + delay - time.monotonic()
            if wait > 0:
                self.sleep(wait)
            try:
                self.network_calls += 1
                r = self.s.get(url, timeout=60)
            except requests.exceptions.ProxyError:
                self._kill(host, "blocked by this machine's proxy / network policy")
            except requests.RequestException as e:
                why, pause = type(e).__name__, 10 * 2 ** attempt
            else:
                if r.status_code != 429 and r.status_code < 500:
                    if "charset" not in r.headers.get("Content-Type", "").lower():
                        r.encoding = "utf-8"
                    self.fails[host] = 0
                    return Page(url, r.status_code, r.text, now_iso(), r.headers.get("Content-Type", ""))
                why = f"HTTP {r.status_code}"
                asked = retry_seconds(r.headers.get("Retry-After", ""))
                pause = 15 * 2 ** attempt if asked is None else asked
                if pause > MAX_WAIT:
                    self._kill(host, f"{why}, asks to wait {pause}s; rerun later")
            finally:
                self.last[host] = time.monotonic()
            if attempt < tries - 1:
                self.sleep(pause)
        if why == "HTTP 429":
            self._kill(host, "still rate-limited after back-off; rerun later")
        self.fails[host] = self.fails.get(host, 0) + 1
        if self.fails[host] >= 3:
            self._kill(host, f"{why} on 3 pages in a row; rerun later")
        raise SourceUnavailable(f"{host}: {why} for {url}")
