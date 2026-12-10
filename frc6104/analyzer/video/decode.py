"""Fast frame access through ffmpeg pipes (hwaccel, downscale + fps sampling in ffmpeg)."""
from __future__ import annotations

import json
import queue
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np


@dataclass(frozen=True)
class VideoInfo:
    path: str
    width: int
    height: int
    fps: float
    duration: float

    def analysis_size(self, width: int) -> tuple[int, int]:
        w = min(int(width), self.width) if width else self.width
        w -= w % 2
        h = int(round(self.height * w / self.width))
        h -= h % 2
        return w, h


def require_ffmpeg() -> None:
    for exe in ("ffmpeg", "ffprobe"):
        if shutil.which(exe) is None:
            raise RuntimeError(f"{exe} not found on PATH; install ffmpeg (e.g. apt install ffmpeg)")


def probe(path: str | Path) -> VideoInfo:
    require_ffmpeg()
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
           "stream=width,height,r_frame_rate,avg_frame_rate,duration:format=duration", "-of", "json", str(path)]
    d = json.loads(subprocess.run(cmd, capture_output=True, check=True, text=True).stdout)
    st = d["streams"][0]

    def rate(s: str) -> float:
        n, _, m = s.partition("/")
        return float(n) / float(m or 1) if float(m or 1) else 0.0

    fps = rate(st.get("avg_frame_rate", "0/1")) or rate(st.get("r_frame_rate", "0/1")) or 30.0
    dur = float(st.get("duration") or d.get("format", {}).get("duration") or 0.0)
    return VideoInfo(str(path), int(st["width"]), int(st["height"]), fps, dur)


def _ffmpeg_cmd(path: str, start: float, duration: float | None, vf: str, hwaccel: str, threads: int) -> list[str]:
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    if hwaccel and hwaccel != "none":
        cmd += ["-hwaccel", hwaccel]
    cmd += ["-threads", str(threads)]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]  # input seeking: fast, keyframe-accurate then exact decode
    cmd += ["-i", path]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-an", "-sn", "-vf", vf, "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    return cmd


def iter_batches(
    path: str | Path,
    sample_fps: float,
    width: int,
    start: float = 0.0,
    duration: float | None = None,
    batch: int = 32,
    hwaccel: str = "auto",
    threads: int = 2,
    info: VideoInfo | None = None,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield (times[N], frames[N,H,W,3] uint8 BGR) at `sample_fps`, downscaled by ffmpeg.

    A reader thread keeps the pipe drained so ffmpeg decoding overlaps Python processing.
    If hardware decoding fails, it retries once in software.
    """
    info = info or probe(path)
    w, h = info.analysis_size(width)
    vf = f"fps={sample_fps},scale={w}:{h}:flags=area"
    frame_bytes = w * h * 3
    for accel in ([hwaccel, "none"] if hwaccel and hwaccel != "none" else ["none"]):
        cmd = _ffmpeg_cmd(str(path), start, duration, vf, accel, threads)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=frame_bytes * 4)
        q: queue.Queue[np.ndarray | None] = queue.Queue(maxsize=4)

        def reader() -> None:
            assert proc.stdout is not None
            while True:
                buf = proc.stdout.read(frame_bytes * batch)
                if not buf:
                    break
                n = len(buf) // frame_bytes
                if n == 0:
                    break
                q.put(np.frombuffer(buf[: n * frame_bytes], dtype=np.uint8).reshape(n, h, w, 3))
            q.put(None)

        th = threading.Thread(target=reader, daemon=True)
        th.start()
        idx = 0
        got_any = False
        while True:
            arr = q.get()
            if arr is None:
                break
            got_any = True
            times = start + (idx + np.arange(len(arr))) / sample_fps
            idx += len(arr)
            yield times, arr
        th.join()
        proc.wait()
        if got_any or proc.returncode == 0:
            return
    raise RuntimeError(f"ffmpeg could not decode {path}")


def grab_frame(path: str | Path, t: float, width: int | None = None, hwaccel: str = "none",
               info: VideoInfo | None = None) -> np.ndarray | None:
    """Grab one frame at time t (full resolution unless width is given)."""
    info = info or probe(path)
    w, h = info.analysis_size(width or info.width)
    vf = f"scale={w}:{h}"
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    if hwaccel and hwaccel != "none":
        cmd += ["-hwaccel", hwaccel]
    cmd += ["-ss", f"{max(t, 0):.3f}", "-i", str(path), "-frames:v", "1", "-an", "-vf", vf,
            "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    out = subprocess.run(cmd, capture_output=True).stdout
    if len(out) < w * h * 3:
        return None
    return np.frombuffer(out[: w * h * 3], dtype=np.uint8).reshape(h, w, 3)


def grab_frames(path: str | Path, times: list[float], width: int | None = None, workers: int = 4) -> dict[float, np.ndarray]:
    info = probe(path)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        frames = list(ex.map(lambda t: grab_frame(path, t, width, info=info), times))
    return {t: f for t, f in zip(times, frames) if f is not None}


class VideoWriter:
    """Pipe BGR frames into ffmpeg/libx264."""

    def __init__(self, path: str | Path, width: int, height: int, fps: float, crf: int = 23):
        require_ffmpeg()
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
               "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", f"{fps}", "-i", "pipe:0",
               "-c:v", "libx264", "-preset", "ultrafast", "-crf", str(crf), "-pix_fmt", "yuv420p", str(path)]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, frame: np.ndarray) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(np.ascontiguousarray(frame).tobytes())

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait()
