"""Labels for the sampled headlines: checked, compared, settled and frozen (P12, Step D6).

Two Claude agents label every headline separately, under `agent/reading_rules.md`. Code finds
where they differ, a third agent settles those, and the result is written once. Nothing here
reads or compares with DeepSeek's readings.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from plab import config

NAMES = (*config.LIVE_DRIVERS, *(f"company:{t}" for t in config.LIVE_COMPANIES), "company:other")


def batch_text(rows: Iterable[dict]) -> str:
    """What a labeller is given: story numbers and headlines, nothing about their group."""
    return "".join(json.dumps({"id": r["id"], "headline": r["title"]}, ensure_ascii=False) + "\n"
                   for r in rows)


def checked(rows: list[dict], ids: list[str]) -> dict[str, dict]:
    """The labels by story, or ValueError naming the first that breaks the rulebook's shape."""
    out = {}
    for row in rows:
        story, severity, drivers = row.get("id"), row.get("severity"), row.get("drivers")
        if story in out:
            raise ValueError(f"{story} is labelled twice")
        if type(severity) is not int or not 0 <= severity <= 3:
            raise ValueError(f"{story}: severity {severity!r}")
        if not isinstance(drivers, list) or not all(
                isinstance(d, list) and len(d) == 2 and d[0] in NAMES and d[1] in (1, -1)
                for d in drivers):
            raise ValueError(f"{story}: drivers {drivers!r}")
        if len({d[0] for d in drivers}) != len(drivers):
            raise ValueError(f"{story}: one driver twice")
        if bool(severity) != bool(drivers) or len(drivers) > config.LIVE_MAX_DRIVERS:
            raise ValueError(f"{story}: severity {severity} with {len(drivers)} drivers")
        out[story] = {"id": story, "severity": severity, "drivers": sorted(drivers)}
    if set(out) != set(ids):
        raise ValueError(f"missing {sorted(set(ids) - set(out))[:5]}, "
                         f"not asked for {sorted(set(out) - set(ids))[:5]}")
    return out


def disputed(one: dict[str, dict], two: dict[str, dict]) -> list[str]:
    return [story for story in one if one[story] != two[story]]


def settle(one: dict[str, dict], two: dict[str, dict], third: dict[str, dict],
           again: Iterable[str] = ()) -> list[dict]:
    """The agreed labels, and the third agent's where the two differ or a second look was asked
    for (`again`)."""
    wanted = {*disputed(one, two), *again}
    if set(third) != wanted:
        raise ValueError(f"{len(wanted)} to settle but {len(third)} were settled")
    return [third.get(story, one[story]) for story in sorted(one)]


def freeze(rows: list[dict], path: Path) -> None:
    """Write the labels once. A second write is refused: labels do not change after scoring."""
    with Path(path).open("x") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
