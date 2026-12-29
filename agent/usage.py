"""Token use, watched for irregular increases instead of capped (P11, change log 0.16).

Hrush chose no hard spend limit: the account cap is set for headroom. Code watches instead.
It reads the analyst's answer logs (data/answers/, one JSON per answer, named
YYYYMMDD-HHMMSS-...) and flags two things:

- a day whose median tokens per answer exceeds config.USAGE_SPIKE_FACTOR times the median
  over the previous config.USAGE_BASELINE_DAYS days of answers;
- a single answer using more than that multiple of the median answer.

Neither is judged until config.USAGE_MIN_BASELINE answers exist to take a median of; below
that a "spike" is noise. Medians, not means, so one heavy answer cannot hide or create one.

Run: python -m agent.usage (make usage). Exits 1 when anything is flagged, so it can run on
a schedule and alert.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timedelta
from pathlib import Path

from agent.analyst import ANSWERS_DIR, USAGE_KEYS
from plab import config


def split(bill: dict) -> dict[str, int] | None:
    """One request's tokens by kind, from the service's own `usage`: read again from its cache,
    new, spent thinking, and written as the answer. Thinking is counted inside the completion, so
    it is taken out. None if nothing was reported, as after a failed request."""
    if not any(bill.get(k) for k in USAGE_KEYS):
        return None
    cached, new, written = (bill.get(k, 0) for k in USAGE_KEYS)
    thinking = (bill.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    thinking = min(thinking, written)
    return {"cached": cached, "new": new, "thinking": thinking, "answer": written - thinking}


def tokens(log: dict) -> int:
    """Every token the answer used: cache hits, cache misses and output (reasoning included)."""
    return sum(int((log.get("usage") or {}).get(key, 0)) for key in USAGE_KEYS)


def load(folder: Path = ANSWERS_DIR) -> list[dict]:
    """Answer logs in time order, each with its day ("YYYYMMDD") from the file name."""
    logs = []
    for path in sorted(Path(folder).glob("*.json")):
        log = json.loads(path.read_text())
        log["day"] = path.name[:8]
        logs.append(log)
    return logs


def daily(logs: list[dict]) -> dict[str, list[int]]:
    """Tokens of each answer, by day."""
    out: dict[str, list[int]] = {}
    for log in logs:
        out.setdefault(log["day"], []).append(tokens(log))
    return out


def _date(day: str) -> datetime:
    return datetime.strptime(day, "%Y%m%d")


def day_spikes(days: dict[str, list[int]], factor: float = config.USAGE_SPIKE_FACTOR,
               window: int = config.USAGE_BASELINE_DAYS,
               min_baseline: int = config.USAGE_MIN_BASELINE) -> list[tuple[str, float, float]]:
    """(day, median tokens per answer, baseline median) for each day above factor x the
    median of the answers in the `window` days before it."""
    flagged = []
    for day, values in sorted(days.items()):
        start = _date(day) - timedelta(days=window)
        baseline = [v for d, vs in days.items() if start <= _date(d) < _date(day) for v in vs]
        if len(baseline) < min_baseline:
            continue
        median, base = statistics.median(values), statistics.median(baseline)
        if median > factor * base:
            flagged.append((day, median, base))
    return flagged


def answer_spikes(logs: list[dict], factor: float = config.USAGE_SPIKE_FACTOR,
                  min_baseline: int = config.USAGE_MIN_BASELINE) -> list[dict]:
    """Answers using more than factor x the median answer's tokens."""
    if len(logs) < min_baseline:
        return []
    median = statistics.median(tokens(log) for log in logs)
    return [log for log in logs if tokens(log) > factor * median]


def main(folder: Path = ANSWERS_DIR) -> int:
    logs = load(folder)
    days = daily(logs)
    print(f"{len(logs)} answers over {len(days)} days in {folder}")
    for day, values in sorted(days.items()):
        print(f"  {day}: {len(values)} answers, median {statistics.median(values):,.0f} tokens")
    heavy_days, heavy = day_spikes(days), answer_spikes(logs)
    for day, median, base in heavy_days:
        print(f"flagged day {day}: median {median:,.0f} tokens per answer, "
              f"{median / base:.1f}x the previous {config.USAGE_BASELINE_DAYS} days ({base:,.0f})")
    for log in heavy:
        print(f"flagged answer {log['day']}: {tokens(log):,} tokens: "
              f"{log.get('question', '')[:70]}")
    return 1 if heavy_days or heavy else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
