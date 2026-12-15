"""Shared types."""
from dataclasses import dataclass
from enum import Enum

State = Enum("State", "UNKNOWN MAIN_MENU LOBBY QUEUE MATCH_FOUND LOADING BUY_PHASE "
                      "ACTIVE_ROUND ROUND_END OVERTIME MATCH_END POST_MATCH")


@dataclass
class Reading:
    value: str
    conf: float
    region: str
    ts: float
