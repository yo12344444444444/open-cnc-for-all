#!/usr/bin/env python3
"""Build one MP4 with every match a team played, cut from event livestream VODs.

Default target: Team 6104 at the 2026 FIRST Israel Off Season (TBA key 2026isios),
cut from the two FIRST Israel livestreams (Day 1 = Dec 7, Day 2 = Dec 8).

Pipeline (per stream day):
  1. Download a small low-res, video-only copy of the stream (for scanning only).
  2. Auto-calibrate: OCR ~30 full frames to find WHERE the scoreboard text
     "Qualification N" sits, then crop to that strip so OCR is fast.
  3. Scan the whole day (keyframe-only decode, one frame every --step seconds),
     OCR the strip in parallel, and locate every qualification match on screen.
  4. Matches that OCR missed are placed by interpolating the schedule drift from
     the matches it did find (falls back to stream start time + schedule).
  5. Download only the needed sections in high quality, add a title card, and
     concatenate into one MP4 with chapters (one chapter per match).

Needs on PATH: ffmpeg + ffprobe, tesseract (OCR), yt-dlp (or `pip install yt-dlp`).
Python standard library only.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_CSV = HERE.parent / "data" / "2026isios_matches.csv"
DEFAULT_STREAMS = {
    "2026-12-07": "https://www.youtube.com/watch?v=3KCvXGgTzYk",  # Off Season | Day 1
    "2026-12-08": "https://www.youtube.com/watch?v=Dv9GUuERYiA",  # Off Season | Day 2
}
FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
]
QUAL_RE = re.compile(r"qual\w*\W{0,3}(?:match\W{0,3})?#?\s*(\d{1,3})", re.I)
OCR_ENV = dict(os.environ, OMP_THREAD_LIMIT="1")
OF_RE = re.compile(r"\b(\d{1,3})\s*(?:of|/)\s*(\d{2,3})\b", re.I)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, text=True, **kw)


def hms(sec: float) -> str:
    sec = max(0, int(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


# --------------------------------------------------------------------------- data
def load_matches(csv_path: Path, team: str) -> tuple[list[dict], int]:
    rows = list(csv.DictReader(open(csv_path, newline="", encoding="utf-8")))
    n_quals = sum(r["comp_level"] == "qm" for r in rows)
    mine = []
    for r in rows:
        slots = [r[k] for k in ("red1", "red2", "red3", "blue1", "blue2", "blue3")]
        if team not in slots:
            continue
        i = slots.index(team)
        color = "red" if i < 3 else "blue"
        us, them = (int(r["red_score"]), int(r["blue_score"]))[:: 1 if color == "red" else -1]
        r = dict(r, color=color, station=i % 3 + 1, partners=[t for t in slots[i // 3 * 3: i // 3 * 3 + 3] if t != team],
                 opponents=slots[3:] if color == "red" else slots[:3], us=us, them=them,
                 result="WIN" if us > them else "LOSS" if us < them else "TIE")
        mine.append(r)
    return mine, n_quals


def label(r: dict) -> str:
    lvl = {"qm": "Qual", "sf": "Semifinal", "f": "Final"}.get(r["comp_level"], r["comp_level"])
    num = r["match_number"] if r["comp_level"] == "qm" else f'{r["set_number"]}-{r["match_number"]}'
    return f"{lvl} {num}"


def sched_epoch(r: dict, tz: str) -> float:
    t = dt.datetime.strptime(f'{r["scheduled_date"]} {r["scheduled_time"]}', "%Y-%m-%d %I:%M %p")
    try:
        from zoneinfo import ZoneInfo
        return t.replace(tzinfo=ZoneInfo(tz)).timestamp()
    except Exception:  # Windows without tzdata: Israel is UTC+2 in December
        return t.replace(tzinfo=dt.timezone(dt.timedelta(hours=2))).timestamp()


# ------------------------------------------------------------------------- yt-dlp
def ytdlp_cmd() -> list[str]:
    exe = shutil.which("yt-dlp")
    return [exe] if exe else [sys.executable, "-m", "yt_dlp"]


def stream_info(url: str, extra: list[str]) -> dict:
    out = run(ytdlp_cmd() + extra + ["--skip-download", "-J", url], capture_output=True).stdout
    return json.loads(out)


def download_scan_copy(url: str, dest_stem: Path, height: int, extra: list[str]) -> Path:
    done = sorted(dest_stem.parent.glob(dest_stem.name + ".*"))
    done = [p for p in done if p.suffix in (".mp4", ".webm", ".mkv")]
    if done:
        log(f"  scan copy already downloaded: {done[0].name}")
        return done[0]
    fmt = f"bv*[height<={height}][vcodec^=avc1]/bv*[height<={height}]/wv*/w"
    log(f"  downloading low-res scan copy (<= {height}p, video only)...")
    run(ytdlp_cmd() + extra + ["-f", fmt, "-N", "8", "--no-part", "-o", str(dest_stem) + ".%(ext)s", url])
    return next(p for p in sorted(dest_stem.parent.glob(dest_stem.name + ".*")) if p.suffix in (".mp4", ".webm", ".mkv"))


# ---------------------------------------------------------------------------- OCR
def probe(path: Path) -> dict:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
               "-of", "json", str(path)], capture_output=True).stdout
    return json.loads(out)


def ocr(img: Path, psm: str = "11", tsv: bool = False) -> str:
    cmd = ["tesseract", str(img), "stdout", "--psm", psm, "-l", "eng"] + (["tsv"] if tsv else [])
    try:  # one thread per tesseract: we parallelise across frames instead (much faster overall)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=OCR_ENV)
    except subprocess.TimeoutExpired:
        return ""
    return r.stdout


def parse_match_number(text: str, n_quals: int) -> int | None:
    for m in QUAL_RE.finditer(text):
        n = int(m.group(1))
        if 1 <= n <= n_quals:
            return n
    for m in OF_RE.finditer(text):
        n, total = int(m.group(1)), int(m.group(2))
        if total == n_quals and 1 <= n <= n_quals:
            return n
    return None


def calibrate_crop(video: Path, duration: float, work: Path, threads: int, samples: int = 36) -> str | None:
    """Find where 'Qualification' text is drawn; return an ffmpeg crop expression (fractions of frame)."""
    cal = work / "calib"
    cal.mkdir(exist_ok=True)
    times = [duration * (0.05 + 0.9 * i / (samples - 1)) for i in range(samples)]

    def grab(i_t):
        i, t = i_t
        p = cal / f"c{i:03d}.png"
        if not p.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.1f}", "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=1024:-2,format=gray", str(p)], capture_output=True)
        return p

    with ThreadPoolExecutor(threads) as ex:
        imgs = [p for p in ex.map(grab, enumerate(times)) if p.exists()]
        tsvs = list(ex.map(lambda p: ocr(p, tsv=True), imgs))
    boxes = []
    for p, t in zip(imgs, tsvs):
        w_img = h_img = None
        for line in t.splitlines()[1:]:
            f = line.split("\t")
            if len(f) < 12:
                continue
            if f[0] == "1":  # page level row gives image size
                w_img, h_img = int(f[8]), int(f[9])
            if re.match(r"qual", f[11], re.I) and w_img:
                l, tp, w, h = map(int, f[6:10])
                boxes.append((l / w_img, tp / h_img, (l + w) / w_img, (tp + h) / h_img))
    if not boxes:
        return None
    boxes.sort(key=lambda b: b[1])
    mid = boxes[len(boxes) // 2]  # robust: median-ish box by vertical position
    near = [b for b in boxes if abs(b[1] - mid[1]) < 0.08]
    x0 = max(0.0, min(b[0] for b in near) - 0.05)
    x1 = min(1.0, max(b[2] for b in near) + 0.30)  # room for " 12 of 69"
    hgt = max(b[3] - b[1] for b in near)
    y0 = max(0.0, min(b[1] for b in near) - 1.5 * hgt)
    y1 = min(1.0, max(b[3] for b in near) + 1.5 * hgt)
    log(f"  calibrated scoreboard strip: x {x0:.2f}-{x1:.2f}, y {y0:.2f}-{y1:.2f} ({len(near)} hits)")
    return f"crop=iw*{x1 - x0:.3f}:ih*{y1 - y0:.3f}:iw*{x0:.3f}:ih*{y0:.3f}"


def scan(video: Path, work: Path, step: float, n_quals: int, threads: int, crop: str | None) -> list[tuple[float, int]]:
    """Return [(stream_seconds, qual_number)] detections."""
    frames = work / "frames"
    cache = work / "detections.json"
    if cache.exists():
        return [tuple(x) for x in json.load(open(cache))]
    frames.mkdir(exist_ok=True)
    vf = f"fps=1/{step}," + (crop + "," if crop else "") + "scale=1400:-2,format=gray"
    log(f"  extracting 1 frame / {step:g}s (keyframes only)...")
    t0 = time.time()
    run(["ffmpeg", "-v", "error", "-y", "-skip_frame", "nokey", "-i", str(video), "-vf", vf,
         "-q:v", "3", str(frames / "f%06d.jpg")])
    imgs = sorted(frames.glob("f*.jpg"))
    log(f"  {len(imgs)} frames in {time.time() - t0:.0f}s; OCR on {threads} threads...")
    t0 = time.time()
    psm = "6" if crop else "11"
    with ThreadPoolExecutor(threads) as ex:
        texts = list(ex.map(lambda p: ocr(p, psm), imgs))
    det = []
    for i, txt in enumerate(texts):
        n = parse_match_number(txt, n_quals)
        if n:
            det.append(((i + 0.5) * step, n))
    log(f"  OCR done in {time.time() - t0:.0f}s: {len(det)} frames show a qualification number")
    json.dump(det, open(cache, "w"))
    shutil.rmtree(frames, ignore_errors=True)
    return det


def clusters_by_match(det: list[tuple[float, int]], gap: float = 90.0, min_hits: int = 3) -> dict[int, tuple[float, float]]:
    """For each match number keep the longest contiguous on-screen run -> (start, end)."""
    by: dict[int, list[float]] = {}
    for t, n in det:
        by.setdefault(n, []).append(t)
    out = {}
    for n, ts in by.items():
        ts.sort()
        runs, cur = [], [ts[0]]
        for t in ts[1:]:
            if t - cur[-1] > gap:
                runs.append(cur)
                cur = []
            cur.append(t)
        runs.append(cur)
        best = max(runs, key=lambda r: (len(r), r[-1] - r[0]))
        if len(best) >= min_hits:
            out[n] = (best[0], best[-1])
    # Sanity: match order must follow time order; drop outliers that break monotonicity.
    keep = sorted(out)
    ends = [out[n][1] for n in keep]
    good = set()
    for i, n in enumerate(keep):
        before = sum(e > ends[i] for e in ends[:i])
        after = sum(e < ends[i] for e in ends[i + 1:])
        if before + after <= max(1, len(keep) // 10):
            good.add(n)
    return {n: out[n] for n in good}


def place_matches(targets: list[dict], found: dict[int, tuple[float, float]], day_rows_sched: dict[int, float],
                  stream_start: float | None, args) -> dict[str, dict]:
    """Decide clip [start,end] (stream seconds) for each target match."""
    # drift model: stream_end_of_match - scheduled_epoch, known at found matches
    anchors = sorted((day_rows_sched[n], found[n][1] - day_rows_sched[n]) for n in found if n in day_rows_sched)
    plan = {}
    for r in targets:
        n = int(r["match_number"])
        if r["comp_level"] == "qm" and n in found:
            s, e = found[n]
            start = max(s - args.pad_before, e - args.max_clip)
            plan[r["key"]] = dict(start=start, end=e + args.pad_after, how="ocr")
            continue
        se = sched_epoch(r, args.tz)
        if anchors:
            xs = [a[0] for a in anchors]
            i = bisect.bisect_left(xs, se)
            if i == 0:
                off = anchors[0][1]
            elif i == len(anchors):
                off = anchors[-1][1]
            else:
                (x0, y0), (x1, y1) = anchors[i - 1], anchors[i]
                off = y0 + (y1 - y0) * (se - x0) / (x1 - x0)
            end = se + off
            how = "interpolated"
        elif stream_start:
            end = se - stream_start + 300  # match ends ~5 min after its slot starts if on time
            how = "schedule-only"
        else:
            log(f"  !! cannot place {r['key']}: no OCR anchors and no stream start time")
            continue
        plan[r["key"]] = dict(start=end - args.max_clip - args.uncertain_extra, end=end + args.pad_after + args.uncertain_extra, how=how)
    return plan


# ------------------------------------------------------------------------ cutting
def fetch_section(src: str, is_url: bool, start: float, end: float, out_stem: Path, height: int, extra: list[str]) -> Path:
    have = [p for p in out_stem.parent.glob(out_stem.name + ".*") if p.suffix in (".mp4", ".mkv", ".webm")]
    if have:
        return have[0]
    if not is_url:
        out = out_stem.with_suffix(".mkv")
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", src, "-c", "copy", str(out)])
        return out
    fmt = f"bv*[height<={height}]+ba/b[height<={height}]/b"
    run(ytdlp_cmd() + extra + ["-f", fmt, "--download-sections", f"*{start:.0f}-{end:.0f}", "--force-keyframes-at-cuts",
                               "--merge-output-format", "mkv", "-N", "4", "-o", str(out_stem) + ".%(ext)s", src])
    return next(p for p in out_stem.parent.glob(out_stem.name + ".*") if p.suffix in (".mp4", ".mkv", ".webm"))


def encode_clip(raw: Path, out: Path, title: str, work: Path, font: str | None, size: str, title_secs: float) -> None:
    if out.exists():
        return
    has_audio = any(s.get("codec_type") == "audio" for s in probe(raw).get("streams", []))
    w, h = size.split("x")
    (work / f"{out.stem}.txt").write_text(title, encoding="utf-8")
    base = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30"
    dtxt = (f",drawtext=textfile={out.stem}.txt" + (":fontfile=font.ttf" if font else "") +
            f":fontsize=h/18:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=24:x=(w-tw)/2:y=h/12:enable='lt(t,{title_secs})'")
    inputs = ["-i", raw.name] + ([] if has_audio else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"])
    tail = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest", out.name]
    maps = ["-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0"]
    for vf in (base + dtxt, base):  # retry without the title if drawtext/font is unavailable
        r = subprocess.run(["ffmpeg", "-v", "error", "-y"] + inputs + ["-vf", vf] + maps + tail, cwd=work,
                           capture_output=True, text=True)
        if r.returncode == 0:
            return
        log(f"  encode retry without title ({r.stderr.strip()[-200:]})")
    raise RuntimeError(f"ffmpeg failed for {raw}")


def concat(clips: list[tuple[Path, str]], out: Path, work: Path) -> list[dict]:
    lst = work / "concat.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p, _ in clips), encoding="utf-8")
    meta, chapters, t = [";FFMETADATA1\n"], [], 0.0
    for p, title in clips:
        d = float(probe(p)["format"]["duration"])
        meta.append(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(t * 1000)}\nEND={int((t + d) * 1000)}\ntitle={title}\n")
        chapters.append(dict(title=title, start=round(t, 2), end=round(t + d, 2)))
        t += d
    (work / "chapters.txt").write_text("".join(meta), encoding="utf-8")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-i", "chapters.txt",
         "-map", "0", "-map_metadata", "1", "-c", "copy", "-movflags", "+faststart", str(out.resolve())], cwd=work)
    return chapters


# ---------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--team", default="6104")
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="TBA match CSV for the event")
    ap.add_argument("--stream", action="append", default=[], metavar="DATE=URL_OR_FILE",
                    help="override a day's source, e.g. 2026-12-07=day1.mp4 (repeatable)")
    ap.add_argument("--stream-start", action="append", default=[], metavar="DATE=ISO8601",
                    help="stream start time for local files (only used if OCR finds nothing)")
    ap.add_argument("--days", nargs="*", help="only these dates (YYYY-MM-DD), default: all days the team played")
    ap.add_argument("--out", type=Path, default=Path("6104_2026isios_all_matches.mp4"))
    ap.add_argument("--work", type=Path, default=Path("work_2026isios"))
    ap.add_argument("--scan-height", type=int, default=360)
    ap.add_argument("--height", type=int, default=1080, help="quality of the final clips")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--step", type=float, default=4.0, help="seconds between scanned frames")
    ap.add_argument("--pad-before", type=float, default=10.0)
    ap.add_argument("--pad-after", type=float, default=12.0)
    ap.add_argument("--max-clip", type=float, default=240.0, help="max seconds kept before the scoreboard disappears")
    ap.add_argument("--uncertain-extra", type=float, default=60.0, help="extra seconds each side for non-OCR placements")
    ap.add_argument("--manual", type=Path, help='JSON {"2026isios_qm5": [start_sec, end_sec], ...} overrides')
    ap.add_argument("--threads", type=int, default=max(2, (os.cpu_count() or 4)))
    ap.add_argument("--tz", default="Asia/Jerusalem")
    ap.add_argument("--font", help="TTF font for title cards")
    ap.add_argument("--no-crop", action="store_true", help="OCR full frames (slower) instead of the calibrated strip")
    ap.add_argument("--detect-only", action="store_true", help="find matches + print YouTube links, no video output")
    ap.add_argument("--yt-dlp-arg", action="append", default=[],
                    help="extra yt-dlp args, e.g. --yt-dlp-arg=--cookies-from-browser --yt-dlp-arg=chrome")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe", "tesseract"):
        if not shutil.which(tool):
            sys.exit(f"missing '{tool}' on PATH — see README.md")
    streams = dict(DEFAULT_STREAMS)
    streams.update(dict(s.split("=", 1) for s in args.stream))
    starts = {k: dt.datetime.fromisoformat(v).timestamp() for k, v in (s.split("=", 1) for s in args.stream_start)}
    manual = json.load(open(args.manual)) if args.manual else {}
    args.work.mkdir(parents=True, exist_ok=True)

    mine, n_quals = load_matches(args.csv, args.team)
    all_rows = list(csv.DictReader(open(args.csv, newline="", encoding="utf-8")))
    log(f"Team {args.team}: {len(mine)} matches ({n_quals} quals at event)")
    for r in mine:
        log(f"  {label(r):<14} {r['scheduled_date']} {r['scheduled_time']:>8}  {r['color']:<4} {r['us']}-{r['them']} {r['result']}")

    plan: dict[str, dict] = {}
    for day in sorted({r["scheduled_date"] for r in mine}):
        if args.days and day not in args.days:
            continue
        src = streams.get(day)
        is_url = bool(src) and src.startswith("http")
        if not src or (not is_url and not Path(src).exists()):
            log(f"!! no stream/file for {day} ({src}); skipping that day")
            continue
        dwork = args.work / day
        dwork.mkdir(exist_ok=True)
        log(f"== {day}: {src}")
        stream_start = starts.get(day)
        if is_url:
            info_p = dwork / "info.json"
            if not info_p.exists():
                json.dump(stream_info(src, args.yt_dlp_arg), open(info_p, "w"))
            info = json.load(open(info_p))
            stream_start = stream_start or info.get("release_timestamp") or info.get("timestamp")
            video = download_scan_copy(src, dwork / "scan", args.scan_height, args.yt_dlp_arg)
        else:
            video = Path(src)
        duration = float(probe(video)["format"]["duration"])
        crop = None if args.no_crop else calibrate_crop(video, duration, dwork, args.threads)
        if not crop and not args.no_crop:
            log("  calibration found no 'Qualification' text; scanning full frames")
        det = scan(video, dwork, args.step, n_quals, args.threads, crop)
        found = clusters_by_match(det)
        log(f"  located {len(found)} qualification matches on screen: {sorted(found)}")
        day_sched = {int(r["match_number"]): sched_epoch(r, args.tz) for r in all_rows
                     if r["comp_level"] == "qm" and r["scheduled_date"] == day}
        targets = [r for r in mine if r["scheduled_date"] == day]
        for key, p in place_matches(targets, found, day_sched, stream_start, args).items():
            plan[key] = dict(p, day=day, src=src, is_url=is_url)

    for key, (s, e) in manual.items():
        if key in plan:
            plan[key].update(start=float(s), end=float(e), how="manual")

    rows_by_key = {r["key"]: r for r in mine}
    report = []
    for key in sorted(plan, key=lambda k: (plan[k]["day"], plan[k]["start"])):
        p, r = plan[key], rows_by_key[key]
        p["start"] = max(0.0, p["start"])
        link = f'{p["src"]}&t={int(p["start"])}s' if p["is_url"] else f'{p["src"]} @ {hms(p["start"])}'
        report.append(dict(match=key, label=label(r), day=p["day"], start=round(p["start"], 1), end=round(p["end"], 1),
                           placed_by=p["how"], color=r["color"], station=r["station"], partners=r["partners"],
                           opponents=r["opponents"], score=f'{r["us"]}-{r["them"]}', result=r["result"], link=link))
        log(f"{label(r):<14} {hms(p['start'])} -> {hms(p['end'])}  [{p['how']}]  {link}")
    json.dump(report, open(args.work / "matches_found.json", "w"), indent=2)
    if args.detect_only:
        log(f"detect-only: wrote {args.work / 'matches_found.json'}")
        return

    font = args.font or next((f for f in FONT_CANDIDATES if Path(f).exists()), None)
    if font:
        shutil.copy(font, args.work / "font.ttf")
    clipdir = args.work

    def build(item):
        p = plan[item["match"]]
        raw = fetch_section(p["src"], p["is_url"], p["start"], p["end"], clipdir / f"raw_{item['match']}", args.height, args.yt_dlp_arg)
        title = f"{item['label']}  |  {args.team} {item['color'].upper()}  |  {item['score']} {item['result']}"
        if item["placed_by"] != "ocr":
            title += "  (approx. time)"
        enc = clipdir / f"clip_{item['match']}.mp4"
        encode_clip(raw, enc, title, clipdir, font, args.size, 6)
        return enc, f"{item['label']} - {item['score']} {item['result']}"

    log(f"downloading + encoding {len(report)} clips...")
    with ThreadPoolExecutor(3) as ex:
        clips = list(ex.map(build, report))
    chapters = concat(clips, args.out, args.work)
    for item, ch in zip(report, chapters):
        item["compilation_start"], item["compilation_end"] = ch["start"], ch["end"]
    seg = args.out.with_suffix(".segments.json")
    json.dump(report, open(seg, "w"), indent=2)
    log(f"DONE -> {args.out.resolve()}  ({hms(chapters[-1]['end'])} long, chapters embedded)")
    log(f"segments -> {seg.resolve()}")


if __name__ == "__main__":
    main()
