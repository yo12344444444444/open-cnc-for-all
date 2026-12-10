"""Synthetic match video with known ground truth (robots, speeds, FUEL shots)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

W, H, FPS = 1280, 720, 30
DURATION = 50.0
MOVE_AT = 5.0            # robots sit still until AUTO starts here


@dataclass
class Robot:
    team: int
    color: str
    x0: float
    y: float
    speed: float          # px/s at 1280 wide, horizontal back-and-forth
    x_min: float = 140
    x_max: float = 1140
    shots: list[float] = field(default_factory=list)

    def pos(self, t: float) -> tuple[float, float]:
        if t < MOVE_AT:
            return self.x0, self.y
        span = self.x_max - self.x_min
        d = (self.x0 - self.x_min + self.speed * (t - MOVE_AT)) % (2 * span)
        x = self.x_min + (d if d <= span else 2 * span - d)
        return x, self.y


def burst(start: float, n: int, dt: float) -> list[float]:
    return [round(start + i * dt, 3) for i in range(n)]


def make_robots() -> list[Robot]:
    r = [
        Robot(6104, "red", 300, 210, 150, shots=burst(12, 5, 1 / 3) + burst(24, 5, 1 / 3) + burst(36, 5, 1 / 3)),
        Robot(3211, "red", 900, 440, 100, x_min=700, x_max=1140),
        Robot(11905, "red", 500, 670, 250, shots=burst(18, 6, 0.5) + burst(33, 6, 0.5)),
        Robot(5715, "blue", 900, 325, 200, shots=burst(15, 8, 0.25) + burst(25, 8, 0.25) + burst(35, 8, 0.25)),
        Robot(8223, "blue", 400, 555, 120),
        Robot(2679, "blue", 300, 440, 80, x_min=140, x_max=560),
    ]
    return r


BUMPER = {"red": (40, 40, 220), "blue": (220, 90, 30)}   # BGR
BALL = (0, 230, 255)                                       # yellow (BGR)


def render(path: Path) -> list[Robot]:
    robots = make_robots()
    rng = np.random.default_rng(0)
    base = np.full((H, W, 3), (60, 110, 60), np.uint8)
    base = cv2.add(base, rng.integers(0, 18, (H, W, 3), dtype=np.uint8))
    cv2.rectangle(base, (60, 60), (W - 60, H - 60), (200, 200, 200), 3)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "pipe:0", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-pix_fmt", "yuv420p", str(path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(int(DURATION * FPS)):
        t = f / FPS
        img = base.copy()
        for rb in robots:
            x, y = rb.pos(t)
            x, y = int(x), int(y)
            cv2.rectangle(img, (x - 45, y - 60), (x + 45, y + 10), (90, 90, 90), -1)       # robot body
            cv2.rectangle(img, (x - 55, y + 10), (x + 55, y + 45), BUMPER[rb.color], -1)  # bumper
            txt = str(rb.team)
            (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)
            cv2.putText(img, txt, (x - tw // 2, y + 28 + th // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
            for ts in rb.shots:   # each ball flies up-and-out for 1.2 s from the robot
                a = t - ts
                if 0 <= a <= 1.2:
                    sx, sy = rb.pos(ts)
                    bx = sx + 180 * a
                    by = sy - 70 - 420 * a + 260 * a * a
                    if 0 <= by < H:
                        cv2.circle(img, (int(bx), int(by)), 9, BALL, -1)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()
    return robots
