"""Region based OCR. Regions are fractions of the window so any resolution works."""
import os
import re
import time

import cv2
import pytesseract

from debug_log import event, exception
from tracker.models import Reading

MIN_CONF = 0.6
for path in ("C:/Program Files/Tesseract-OCR/tesseract.exe",):
    if os.path.exists(path):
        pytesseract.pytesseract.tesseract_cmd = path

REGIONS = {
    "nav": (0.03, 0.0, 0.09, 0.08),
    "button": (0.40, 0.82, 0.56, 0.90),
    "banner": (0.42, 0.12, 0.58, 0.27),
    "center": (0.25, 0.28, 0.75, 0.60),
    "mode": (0.00, 0.32, 0.15, 0.39),
    "score_a": (0.415, 0.025, 0.445, 0.08),
    "score_b": (0.558, 0.025, 0.585, 0.08),
    "timer": (0.475, 0.025, 0.525, 0.08),
    "health": (0.29, 0.925, 0.36, 0.975),
    "credits": (0.95, 0.95, 0.98, 0.985),
}


def read(frame, name, digits=False):
    started = time.perf_counter()
    try:
        h, w = frame.shape[:2]
        x0, y0, x1, y1 = REGIONS[name]
        crop = frame[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        if crop.size == 0:
            result = Reading("", 0.0, name, time.time())
            event("ocr", "empty_region", level=30, region=name)
            return result

        img = cv2.cvtColor(crop, cv2.COLOR_BGRA2GRAY)
        img = cv2.resize(img, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        img = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        if img.mean() < 127:
            img = 255 - img

        config = "--psm 6" if name in ("banner", "center", "mode", "nav") else "--psm 7"
        if digits:
            config += " -c tessedit_char_whitelist=0123456789:"
        data = pytesseract.image_to_data(
            img, config=config, output_type=pytesseract.Output.DICT
        )
        words = [(text, float(confidence))
                 for text, confidence in zip(data["text"], data["conf"])
                 if text.strip() and float(confidence) >= 0]
        confidence = (sum(value for _, value in words) / len(words) / 100
                      if words else 0.0)
        result = Reading(" ".join(text for text, _ in words).upper(),
                         confidence, name, time.time())

        event("ocr", "region_read", region=name, value=result.value,
              confidence=round(result.conf, 4), digits=digits,
              duration_ms=round((time.perf_counter() - started) * 1000, 2))
        return result

    except Exception:
        exception("ocr", f"region_read_failed_{name}")
        raise


def number(reading):
    return int(reading.value) if reading and reading.conf >= MIN_CONF and reading.value.isdigit() else None


def clock(reading):
    match = reading and reading.conf >= MIN_CONF and re.fullmatch(
        r"(\d):(\d\d)", reading.value.replace(" ", "")
    )
    return int(match[1]) * 60 + int(match[2]) if match else None
