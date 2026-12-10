"""Robot detection: HSV bumper segmentation (default) or an ONNX YOLO model.

Detections are bumper/robot boxes in analysis-resolution pixels plus an alliance colour
(0 = red, 1 = blue). The colour detector processes a whole batch in one pass by stacking
frames vertically (with black separator rows) so each OpenCV call runs once per batch
instead of once per frame.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

RED, BLUE = 0, 1
COLOR_NAMES = {RED: "red", BLUE: "blue"}
COLOR_IDS = {"red": RED, "blue": BLUE}


@dataclass
class Detections:
    boxes: np.ndarray   # (N, 4) float32 x0, y0, x1, y1
    colors: np.ndarray  # (N,) int8
    scores: np.ndarray  # (N,) float32

    @staticmethod
    def empty() -> "Detections":
        return Detections(np.zeros((0, 4), np.float32), np.zeros(0, np.int8), np.zeros(0, np.float32))

    def __len__(self) -> int:
        return len(self.boxes)


def build_roi_mask(h: int, w: int, roi: list[float], exclude: list[list[float]],
                   polygon: np.ndarray | None = None) -> np.ndarray:
    mask = np.zeros((h, w), np.uint8)
    if polygon is not None and len(polygon) >= 3:
        cv2.fillPoly(mask, [np.round(polygon).astype(np.int32)], 255)
    else:
        x0, y0, x1, y1 = roi
        mask[int(y0 * h): int(np.ceil(y1 * h)), int(x0 * w): int(np.ceil(x1 * w))] = 255
    for x0, y0, x1, y1 in exclude:
        mask[int(y0 * h): int(np.ceil(y1 * h)), int(x0 * w): int(np.ceil(x1 * w))] = 0
    return mask


def color_masks_hsv(hsv: np.ndarray, cfg: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    red = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in cfg["red_ranges"]:
        red |= cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
    blue = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in cfg["blue_ranges"]:
        blue |= cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
    return red, blue


def bumper_color(frame: np.ndarray, box: np.ndarray, cfg: dict[str, Any]) -> tuple[int, float]:
    """Classify a robot box as red/blue by bumper pixels in its lower 60%."""
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = np.clip(box, 0, [w - 1, h - 1, w - 1, h - 1]).astype(int)
    y0 = int(y0 + 0.4 * (y1 - y0))
    if x1 <= x0 or y1 <= y0:
        return -1, 0.0
    hsv = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    r, b = color_masks_hsv(hsv, cfg)
    nr, nb = int(np.count_nonzero(r)), int(np.count_nonzero(b))
    tot = max(r.size, 1)
    if max(nr, nb) < 0.03 * tot:
        return -1, 0.0
    return (RED, nr / tot) if nr >= nb else (BLUE, nb / tot)


class ColorDetector:
    """HSV bumper segmentation + connected components, batch-vectorised."""

    def __init__(self, cfg: dict[str, Any], frame_hw: tuple[int, int], roi_mask: np.ndarray):
        self.cfg = cfg
        self.h, self.w = frame_hw
        self.pad = 8
        self.roi = roi_mask
        k = int(cfg.get("morph_kernel", 3))
        self.k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
        g = int(cfg.get("merge_gap_px", 6))
        self.k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (max(g, 1), max(g // 2, 1)))
        area = self.h * self.w
        self.min_area = cfg["min_area_frac"] * area
        self.max_area = cfg["max_area_frac"] * area

    def _components(self, mask: np.ndarray, n_frames: int, color: int) -> list[tuple[int, np.ndarray, float]]:
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.k_open)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.k_close)
        n, _, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if n <= 1:
            return []
        st = stats[1:]
        x, y, w, h, a = st[:, 0], st[:, 1], st[:, 2], st[:, 3], st[:, 4]
        aspect = w / np.maximum(h, 1)
        ok = (a >= self.min_area) & (a <= self.max_area) & (aspect >= self.cfg["min_aspect"]) & (aspect <= self.cfg["max_aspect"])
        stride = self.h + self.pad
        out = []
        for i in np.nonzero(ok)[0]:
            fi = int(y[i] // stride)
            if fi >= n_frames:
                continue
            y0 = y[i] - fi * stride
            box = np.array([x[i], y0, x[i] + w[i], y0 + h[i]], np.float32)
            fill = a[i] / max(w[i] * h[i], 1)
            out.append((fi, box, float(fill)))
        return out

    def detect_batch(self, frames: np.ndarray) -> list[Detections]:
        n = len(frames)
        stacked = np.zeros((n, self.h + self.pad, self.w, 3), np.uint8)
        stacked[:, : self.h] = frames
        big = stacked.reshape(n * (self.h + self.pad), self.w, 3)
        hsv = cv2.cvtColor(big, cv2.COLOR_BGR2HSV)
        red, blue = color_masks_hsv(hsv, self.cfg)
        roi = np.zeros((self.h + self.pad, self.w), np.uint8)
        roi[: self.h] = self.roi
        roi_big = np.tile(roi, (n, 1))
        red &= roi_big
        blue &= roi_big
        per: list[list[tuple[np.ndarray, int, float]]] = [[] for _ in range(n)]
        for color, m in ((RED, red), (BLUE, blue)):
            for fi, box, fill in self._components(m, n, color):
                per[fi].append((box, color, fill))
        out = []
        for items in per:
            if not items:
                out.append(Detections.empty())
                continue
            out.append(Detections(
                np.stack([b for b, _, _ in items]).astype(np.float32),
                np.array([c for _, c, _ in items], np.int8),
                np.array([s for _, _, s in items], np.float32),
            ))
        return out


class OnnxDetector:
    """Ultralytics YOLO (v5/v8/v11) exported to ONNX, run with onnxruntime.

    Supports outputs shaped (1, 4+nc, A) (v8/v11) or (1, A, 5+nc) (v5). The alliance colour
    comes from `class_colors` (class index -> "red"/"blue") when the model predicts
    coloured classes; otherwise it is measured from bumper pixels inside each box.
    """

    def __init__(self, model_path: str, cfg: dict[str, Any], roi_mask: np.ndarray,
                 class_colors: dict[int, str] | None = None, robot_classes: list[int] | None = None):
        import onnxruntime as ort

        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        providers = [p for p in ("CUDAExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider")
                     if p in ort.get_available_providers()]
        self.sess = ort.InferenceSession(model_path, so, providers=providers)
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        shp = inp.shape
        self.size = int(shp[2]) if isinstance(shp[2], int) else int(cfg.get("onnx_input", 640))
        self.cfg = cfg
        self.conf = float(cfg.get("onnx_conf", 0.35))
        self.iou = float(cfg.get("onnx_iou", 0.5))
        self.roi = roi_mask
        self.class_colors = {int(k): COLOR_IDS[v] for k, v in (class_colors or {}).items()}
        self.robot_classes = robot_classes

    def _letterbox(self, img: np.ndarray) -> tuple[np.ndarray, float, tuple[int, int]]:
        h, w = img.shape[:2]
        r = self.size / max(h, w)
        nh, nw = int(round(h * r)), int(round(w * r))
        canvas = np.full((self.size, self.size, 3), 114, np.uint8)
        top, left = (self.size - nh) // 2, (self.size - nw) // 2
        canvas[top: top + nh, left: left + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        return canvas, r, (left, top)

    def detect(self, frame: np.ndarray) -> Detections:
        img, r, (dx, dy) = self._letterbox(frame)
        blob = img[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.sess.run(None, {self.input_name: blob})[0][0]
        if out.shape[0] < out.shape[1]:          # (4+nc, A) -> (A, 4+nc)
            out = out.T
            boxes_c, cls_scores = out[:, :4], out[:, 4:]
        else:                                    # v5: (A, 5+nc) with objectness
            boxes_c, cls_scores = out[:, :4], out[:, 5:] * out[:, 4:5]
        cls = cls_scores.argmax(1)
        score = cls_scores.max(1)
        keep = score >= self.conf
        if self.robot_classes is not None:
            keep &= np.isin(cls, self.robot_classes)
        boxes_c, cls, score = boxes_c[keep], cls[keep], score[keep]
        if len(score) == 0:
            return Detections.empty()
        xyxy = np.empty_like(boxes_c)
        xyxy[:, 0] = (boxes_c[:, 0] - boxes_c[:, 2] / 2 - dx) / r
        xyxy[:, 1] = (boxes_c[:, 1] - boxes_c[:, 3] / 2 - dy) / r
        xyxy[:, 2] = (boxes_c[:, 0] + boxes_c[:, 2] / 2 - dx) / r
        xyxy[:, 3] = (boxes_c[:, 1] + boxes_c[:, 3] / 2 - dy) / r
        idx = cv2.dnn.NMSBoxes([[float(a), float(b), float(c - a), float(d - b)] for a, b, c, d in xyxy],
                               score.tolist(), self.conf, self.iou)
        idx = np.array(idx).reshape(-1)
        bx, cs, sc = [], [], []
        h, w = frame.shape[:2]
        for i in idx:
            b = xyxy[i]
            cx, cy = int(np.clip((b[0] + b[2]) / 2, 0, w - 1)), int(np.clip(b[3] - 1, 0, h - 1))
            if self.roi[cy, cx] == 0:
                continue
            col = self.class_colors.get(int(cls[i]))
            if col is None:
                col, _ = bumper_color(frame, b, self.cfg)
            if col < 0:
                continue
            bx.append(b)
            cs.append(col)
            sc.append(score[i])
        if not bx:
            return Detections.empty()
        return Detections(np.array(bx, np.float32), np.array(cs, np.int8), np.array(sc, np.float32))

    def detect_batch(self, frames: np.ndarray) -> list[Detections]:
        return [self.detect(f) for f in frames]
