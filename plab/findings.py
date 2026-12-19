"""The record every validation check produces (P1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str  # critical, high or medium
    subject: str  # ticker or macro series
    date: date | None
    detail: str
