"""Central rotating diagnostics log for the VALORANT Session Monitor."""
import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ValorantSessionMonitor"
LOG_DIR = DATA_DIR / "logs"
LOG_PATH = LOG_DIR / "monitor.log"

LOGGER = logging.getLogger("ValorantSessionMonitor")
LOGGER.setLevel(logging.DEBUG)
LOGGER.propagate = False

if not LOGGER.handlers:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        LOG_PATH, maxBytes=3 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s.%(msecs)03d | %(levelname)s | %(threadName)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))
    LOGGER.addHandler(handler)


def event(component, name, level=logging.INFO, **details):
    """Write one structured event without collecting screenshots or command lines."""
    try:
        payload = json.dumps(details, ensure_ascii=False, sort_keys=True, default=str)
        LOGGER.log(level, "%s.%s | %s", component, name, payload)
    except Exception:
        LOGGER.exception("debug_log.event failed for %s.%s", component, name)


def exception(component, name):
    """Write the active exception and traceback."""
    LOGGER.exception("%s.%s", component, name)


def open_log_file():
    """Open the current log file in the user's default text editor."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    LOG_PATH.touch(exist_ok=True)
    if os.name == "nt":
        os.startfile(str(LOG_PATH))
    else:
        raise OSError("Opening the debug log from the dashboard is supported on Windows.")
