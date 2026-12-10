"""Image <-> field homography: load/save JSON, scale to analysis resolution, calibrate.

JSON format (one file per camera position):
{
  "image_size": [1920, 1080],                  # resolution the points were clicked at
  "image_points": [[x, y], ...],               # >= 4 pixel points
  "field_points": [[X, Y], ...],               # matching field coords in metres
  "note": "optional"
}
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np


@dataclass
class Homography:
    H: np.ndarray                 # image(px at image_size) -> field(m)
    image_size: tuple[int, int]
    reproj_rmse_m: float = 0.0

    @staticmethod
    def from_points(image_pts: Any, field_pts: Any, image_size: tuple[int, int]) -> "Homography":
        ip = np.asarray(image_pts, np.float64).reshape(-1, 2)
        fp = np.asarray(field_pts, np.float64).reshape(-1, 2)
        if len(ip) < 4 or len(ip) != len(fp):
            raise ValueError("need >= 4 matching image/field points")
        H, _ = cv2.findHomography(ip, fp, method=0 if len(ip) == 4 else cv2.RANSAC, ransacReprojThreshold=0.3)
        if H is None:
            raise ValueError("homography estimation failed (points collinear?)")
        proj = cv2.perspectiveTransform(ip[None], H)[0]
        rmse = float(np.sqrt(((proj - fp) ** 2).sum(1).mean()))
        return Homography(H, (int(image_size[0]), int(image_size[1])), rmse)

    @staticmethod
    def load(path: str | Path) -> "Homography":
        d = json.loads(Path(path).read_text())
        return Homography.from_points(d["image_points"], d["field_points"], tuple(d["image_size"]))

    @staticmethod
    def save(path: str | Path, image_pts: Any, field_pts: Any, image_size: tuple[int, int], note: str = "") -> None:
        Path(path).write_text(json.dumps({
            "image_size": list(image_size), "image_points": np.asarray(image_pts).tolist(),
            "field_points": np.asarray(field_pts).tolist(), "note": note}, indent=2))

    def scaled_to(self, width: int, height: int) -> "Homography":
        sx, sy = self.image_size[0] / width, self.image_size[1] / height
        S = np.diag([sx, sy, 1.0])  # analysis px -> calibration px
        return Homography(self.H @ S, (width, height), self.reproj_rmse_m)

    def img_to_field(self, pts: np.ndarray) -> np.ndarray:
        pts = np.asarray(pts, np.float64).reshape(-1, 2)
        if len(pts) == 0:
            return pts
        return cv2.perspectiveTransform(pts[None], self.H)[0]

    def field_to_img(self, pts: np.ndarray) -> np.ndarray:
        pts = np.asarray(pts, np.float64).reshape(-1, 2)
        return cv2.perspectiveTransform(pts[None], np.linalg.inv(self.H))[0]

    def field_polygon(self, length: float, width: float, margin: float = 0.3) -> np.ndarray:
        corners = np.array([[-margin, -margin], [length + margin, -margin],
                            [length + margin, width + margin], [-margin, width + margin]])
        return self.field_to_img(corners)


def landmark_presets(length: float, width: float) -> dict[str, tuple[float, float]]:
    """Easy-to-click field landmarks (field coords in metres, blue-wall origin)."""
    return {
        "blue_wall_corner_y0": (0.0, 0.0),
        "blue_wall_corner_yW": (0.0, width),
        "red_wall_corner_y0": (length, 0.0),
        "red_wall_corner_yW": (length, width),
        "center_line_y0": (length / 2, 0.0),
        "center_line_yW": (length / 2, width),
    }


def calibrate(video: str, t: float, out: str, length: float, width: float) -> None:
    """Interactive helper: click points on a frame, then type the field coordinates.

    Uses an OpenCV window when a GUI build of OpenCV is available (`pip install
    opencv-python`); otherwise saves the frame as PNG and asks for pixel coordinates on
    the terminal (read them off in any image viewer).
    """
    from .decode import grab_frame, probe

    info = probe(video)
    frame = grab_frame(video, t, info=info)
    if frame is None:
        raise SystemExit(f"could not read a frame at t={t}s from {video}")
    presets = landmark_presets(length, width)
    print("Field landmarks you can type by name instead of coordinates:")
    for k, v in presets.items():
        print(f"  {k:24s} -> {v}")
    img_pts: list[list[float]] = []
    gui = True
    try:
        clicks: list[tuple[int, int]] = []
        vis = frame.copy()

        def on_mouse(ev: int, x: int, y: int, *_: Any) -> None:
            if ev == cv2.EVENT_LBUTTONDOWN:
                clicks.append((x, y))
                cv2.circle(vis, (x, y), 6, (0, 255, 255), 2)
                cv2.putText(vis, str(len(clicks)), (x + 8, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

        cv2.namedWindow("calibrate", cv2.WINDOW_NORMAL)
        cv2.setMouseCallback("calibrate", on_mouse)
        print("Click >= 4 field points (corners / centre-line ends), then press Enter in the window.")
        while True:
            cv2.imshow("calibrate", vis)
            k = cv2.waitKey(30) & 0xFF
            if k in (13, 10, 27):
                break
        cv2.destroyAllWindows()
        img_pts = [[float(x), float(y)] for x, y in clicks]
    except cv2.error:
        gui = False
    if not gui:
        png = Path(out).with_suffix(".frame.png")
        cv2.imwrite(str(png), frame)
        print(f"No GUI available. Saved the frame to {png} ({info.width}x{info.height}).")
        print("Enter pixel points as 'x,y' (blank line to finish):")
        while True:
            s = input(f"  image point {len(img_pts) + 1}: ").strip()
            if not s:
                break
            x, y = (float(v) for v in s.split(","))
            img_pts.append([x, y])
    field_pts = []
    for i, p in enumerate(img_pts, 1):
        s = input(f"field coords for point {i} at pixel {p} ('X,Y' metres or landmark name): ").strip()
        field_pts.append(list(presets[s]) if s in presets else [float(v) for v in s.split(",")])
    hom = Homography.from_points(img_pts, field_pts, (info.width, info.height))
    Homography.save(out, img_pts, field_pts, (info.width, info.height), note=f"from {video} t={t}")
    print(f"Saved {out}  (reprojection RMSE {hom.reproj_rmse_m:.3f} m)")
