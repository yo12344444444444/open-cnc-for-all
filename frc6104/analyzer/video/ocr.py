"""Bumper-number OCR (tesseract via pytesseract, or rapidocr-onnxruntime if installed)."""
from __future__ import annotations

import difflib
import re
import shutil
from typing import Any

import cv2
import numpy as np


class BumperOcr:
    def __init__(self, engine: str = "auto", upscale: float = 3.0):
        self.upscale = upscale
        self.engine = "none"
        self._rapid = None
        if engine in ("auto", "rapidocr"):
            try:
                from rapidocr_onnxruntime import RapidOCR  # type: ignore

                self._rapid = RapidOCR()
                self.engine = "rapidocr"
            except Exception:  # not installed
                if engine == "rapidocr":
                    raise
        if self.engine == "none" and engine in ("auto", "tesseract"):
            try:
                import pytesseract  # noqa: F401

                if shutil.which("tesseract"):
                    self.engine = "tesseract"
            except ImportError:
                pass

    @property
    def available(self) -> bool:
        return self.engine != "none"

    def preprocess(self, crop: np.ndarray) -> list[np.ndarray]:
        """White digits on a coloured bumper -> black text on white, upscaled."""
        if crop.size == 0:
            return []
        big = cv2.resize(crop, None, fx=self.upscale, fy=self.upscale, interpolation=cv2.INTER_CUBIC)
        hsv = cv2.cvtColor(big, cv2.COLOR_BGR2HSV)
        white = cv2.inRange(hsv, (0, 0, 150), (179, 90, 255))
        white = cv2.morphologyEx(white, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        a = cv2.copyMakeBorder(255 - white, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
        gray = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY)
        _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        b = cv2.copyMakeBorder(otsu, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
        return [a, b]

    def read(self, crop: np.ndarray) -> list[str]:
        out: list[str] = []
        if self.engine == "rapidocr" and self._rapid is not None:
            res, _ = self._rapid(cv2.resize(crop, None, fx=self.upscale, fy=self.upscale))
            for item in res or []:
                out += re.findall(r"\d{2,5}", str(item[1]))
            return out
        if self.engine == "tesseract":
            import pytesseract

            for img in self.preprocess(crop):
                for psm in (7, 8):
                    txt = pytesseract.image_to_string(
                        img, config=f"--psm {psm} -c tessedit_char_whitelist=0123456789")
                    out += re.findall(r"\d{2,5}", txt)
                if out:
                    break
        return out


def bumper_crop(frame: np.ndarray, box: np.ndarray, scale: float, pad: float = 0.25) -> np.ndarray:
    """Crop an analysis-resolution box from a full-resolution frame, with padding."""
    h, w = frame.shape[:2]
    b = box * scale
    bw, bh = b[2] - b[0], b[3] - b[1]
    x0 = int(max(0, b[0] - pad * bw))
    x1 = int(min(w, b[2] + pad * bw))
    y0 = int(max(0, b[1] - pad * bh))
    y1 = int(min(h, b[3] + pad * bh))
    return frame[y0:y1, x0:x1]


def match_team(text: str, candidates: list[int]) -> tuple[int | None, float]:
    """Fuzzy-match an OCR string against candidate team numbers."""
    best, best_s = None, 0.0
    for c in candidates:
        cs = str(c)
        if text == cs:
            return c, 1.0
        s = 0.9 if (cs in text and len(text) - len(cs) <= 1) else difflib.SequenceMatcher(None, text, cs).ratio()
        if s > best_s:
            best, best_s = c, s
    return (best, best_s) if best_s >= 0.75 else (None, best_s)


def vote(readings: list[str], candidates: list[int]) -> dict[int, int]:
    votes: dict[int, int] = {}
    for r in readings:
        t, _ = match_team(r, candidates)
        if t is not None:
            votes[t] = votes.get(t, 0) + 1
    return votes


def ocr_summary(votes: dict[int, Any]) -> str:
    return ", ".join(f"{k}:{v}" for k, v in sorted(votes.items(), key=lambda kv: -kv[1])) or "none"
