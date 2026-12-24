"""python run.py [thread-url]   Finished fetches are cached, so rerunning resumes."""
import argparse, sys
from cdrecover import archives, discourse, recover, report
from cdrecover.fetch import Fetcher

DEFAULT = "https://www.chiefdelphi.com/t/2027-game-predictions-biocore-presented-by-haas/519808"


def main(argv=None, fetcher=None):
    a = argparse.ArgumentParser()
    a.add_argument("url", nargs="?", default=DEFAULT)
    a.add_argument("--refresh", action="store_true", help="re-read the live thread and archive indexes now")
    a.add_argument("--offline", action="store_true", help="use only what is already cached")
    a.add_argument("--max-snapshots", type=int, default=0, help="cap Wayback page downloads (0 = all)")
    a.add_argument("--cache", default="cache")
    a.add_argument("--data", default="data")
    a.add_argument("--out", default="output")
    o = a.parse_args(argv)
    base, slug, tid = discourse.parse_topic_url(o.url)
    f = fetcher or Fetcher(o.cache, o.offline)
    age = 0 if o.refresh else 6 * 3600
    snaps = f"{o.data}/{base.split('//')[1].replace(':', '_')}-{tid}"

    live = discourse.fetch_live(f, base, tid, age)
    status = {"Live thread": f"{len(live.posts)} posts" if live.available else f"unavailable: {live.reason}"}
    if live.available:
        status["Edit history"] = f"{len(live.revisions)} earlier versions; not public for {live.revisions_refused} posts"
        if live.history_problem:
            status["Edit history"] += f"; {live.history_problem}"
    print("live:", status["Live thread"], flush=True)
    wb, status["Wayback Machine"] = archives.wayback(f, base, slug, tid, age, o.max_snapshots)
    print("wayback:", status["Wayback Machine"], flush=True)
    at, status["archive.today"] = archives.archive_today(f, base, slug, tid, age)
    print("archive.today:", status["archive.today"], flush=True)
    local = discourse.load_snapshots(snaps, live.fetched_at, o.url)
    status["Earlier runs of this tool"] = f"{len(local)} saved copies"
    status["Google and Bing cache"] = "not checked: both services were shut down in 2024"

    items, gaps = recover.recover(live, wb + at + local, base, slug, tid)
    discourse.save_snapshot(live, snaps)
    report.write(o.out, live, items, gaps, status, o.url)
    print(f"{len(items)} recovered items, {len(gaps)} missing numbers -> {o.out}/report.html")
    return 0 if live.available else 2


if __name__ == "__main__":
    sys.exit(main())
