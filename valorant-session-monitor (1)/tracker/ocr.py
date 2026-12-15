"""Region based OCR. Regions are fractions of the window so any resolution works."""
import os
import re
import time

import cv2
import pytesseract

from tracker.models import Reading

MIN_CONF = 0.6
for path in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",):
    if os.path.exists(path):
        pytesseract.pytesseract.tesseract_cmd = path

REGIONS = {
    "nav": (0.03, 0.0, 0.09, 0.05), "button": (0.42, 0.89, 0.58, 0.95),
    "banner": (0.42, 0.12, 0.58, 0.27), "center": (0.25, 0.28, 0.75, 0.60),
    "mode": (0.04, 0.40, 0.14, 0.43), "score_a": (0.415, 0.025, 0.445, 0.08),
    "score_b": (0.558, 0.025, 0.585, 0.08), "timer": (0.475, 0.025, 0.525, 0.08),
    "health": (0.29, 0.925, 0.36, 0.975), "credits": (0.95, 0.95, 0.98, 0.985),
}


def read(frame, name, digits=False):
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = REGIONS[name]
    img = cv2.cvtColor(frame[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)], cv2.COLOR_BGRA2GRAY)
    img = cv2.resize(img, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    img = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    if img.mean() < 127:
        img = 255 - img
    config = "--psm 6" if name in ("banner", "center") else "--psm 7"
    if digits:
        config += " -c tessedit_char_whitelist=0123456789:"
    data = pytesseract.image_to_data(img, config=config, output_type=pytesseract.Output.DICT)
    words = [(t, float(c)) for t, c in zip(data["text"], data["conf"]) if t.strip() and float(c) >= 0]
    conf = sum(c for _, c in words) / len(words) / 100 if words else 0.0
    return Reading(" ".join(t for t, _ in words).upper(), conf, name, time.time())


def number(r):
    return int(r.value) if r and r.conf >= MIN_CONF and r.value.isdigit() else None


def clock(r):
    m = r and r.conf >= MIN_CONF and re.fullmatch(r"(\d):(\d\d)", r.value.replace(" ", ""))
    return int(m[1]) * 60 + int(m[2]) if m else None
