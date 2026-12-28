"""How well a reader's records agree with the labels (P12, Step D6). No files, no model.

    labels + readings + the size of each group -> weighted rates, each with a 95% range

**Weights.** Close titles were drawn more often than their share, so a headline counts as many
times as the stories it stands for: its group's size divided by the number drawn from it.

**Ranges.** The headlines of each group are redrawn at random, with replacement, 2,000 times.
The middle 95% of the results is one range. Every reader is scored on the same redraws, so two of
them can be compared headline by headline.

**With few headlines** that range is too narrow, and it has no width at all when everything
succeeds: 11 of 11 is not proof of 100%. So a second range is worked out with Wilson's formula, on
the "effective" count: how many equally weighted headlines would tell us as much as these do. A
proportion is given the lowest low and the highest high of the two. F1 and the difference between
two F1s are not proportions of headlines, so they keep the first range, unless it has no width.

**When a group holds no example at all,** the true share may still be up to about 3 in the number
looked at (the "rule of three", 95% confidence).

A refused reading, one whose record broke the rules twice, counts as not listed. It is never
dropped. A failed request is not a reading, and a run that holds one is not scored.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from plab import config

METRICS = ("important_listed", "important_as_important", "precision", "recall", "f1",
           "market_and_direction", "severity_exact", "severity_within_one")
NO_READING = -1  # the severity of a refused or failed reading
# These follow from "95%" and are not settings.
TAILS = (2.5, 97.5)
Z = 1.959964  # normal distribution, 95% two-sided
RULE_OF_THREE = 3.0
DIGITS = 6  # so another computer's last decimal does not change a stored result

Terms = tuple[np.ndarray, np.ndarray, int, int]  # successes, chances, and the counts to show


def check_record(record: Mapping) -> None:
    """Refuse a label or reading that is not in the agreed shape. Only fixed names pass, so no
    word of a headline can be published through a driver."""
    severity, drivers = record["severity"], record["drivers"]
    known = {*config.LIVE_DRIVERS, "company:other",
             *(f"company:{t}" for t in config.LIVE_COMPANIES)}
    if severity is not None and (type(severity) is not int or not 0 <= severity <= 3):
        raise ValueError("severity must be 0 to 3")
    for name, direction in drivers:
        if name not in known or direction not in (1, -1):
            raise ValueError("a driver is not on the list, or its direction is not 1 or -1")
    if len(drivers) > config.LIVE_MAX_DRIVERS or bool(severity) != bool(drivers):
        raise ValueError("a listed headline has one or two drivers, and any other has none")


@dataclass(frozen=True)
class Frame:
    """The labelled headlines in a fixed order, so the redraws do not depend on file order."""

    ids: tuple[str, ...]
    group: np.ndarray
    weight: np.ndarray
    read: np.ndarray  # whether the free filter lets it through to the reader
    severity: np.ndarray
    drivers: tuple[frozenset, ...]
    groups: dict[str, dict[str, int]]  # population and drawn

    def only_read(self) -> Frame:
        keep = np.flatnonzero(self.read)
        return Frame(tuple(self.ids[i] for i in keep), self.group[keep], self.weight[keep],
                     self.read[keep], self.severity[keep], tuple(self.drivers[i] for i in keep),
                     self.groups)


def frame(sample: Sequence[Mapping], groups: Mapping[str, Mapping[str, int]],
          labels: Mapping[str, Mapping]) -> Frame:
    """Join the sample (id, group, read), the group sizes and the labels. ValueError on a gap."""
    rows = sorted(sample, key=lambda r: (r["group"], r["id"]))
    ids = [r["id"] for r in rows]
    if len(set(ids)) < len(ids) or set(ids) != set(labels):
        raise ValueError("the labels and the sample are not the same headlines")
    for name in {*groups, *(r["group"] for r in rows)}:
        size, drawn = groups[name]["population"], groups[name]["drawn"]
        if drawn != sum(r["group"] == name for r in rows) or drawn > size or (size and not drawn):
            raise ValueError(f"the count drawn from the group {name!r} does not fit the sample")
    for label in labels.values():
        check_record(label)
        if label["severity"] is None:
            raise ValueError("a label needs a severity")
    return Frame(
        tuple(ids), np.array([r["group"] for r in rows]),
        np.array([groups[r["group"]]["population"] / groups[r["group"]]["drawn"] for r in rows]),
        np.array([bool(r["read"]) for r in rows]),
        np.array([labels[i]["severity"] for i in ids]),
        tuple(_drivers(labels[i]) for i in ids),
        {name: dict(size) for name, size in groups.items()})


def _drivers(record: Mapping) -> frozenset:
    return frozenset((name, direction) for name, direction in record["drivers"])


@dataclass(frozen=True)
class Pass:
    """One reader's records, once through the headlines, in the frame's order."""

    severity: np.ndarray
    drivers: tuple[frozenset, ...]


def one_pass(at: Frame, readings: Sequence[Mapping]) -> Pass:
    by_id = {r["id"]: r for r in readings}
    if len(by_id) < len(readings) or set(by_id) != set(at.ids):
        raise ValueError("a pass needs exactly one reading for every headline read")
    for r in readings:
        check_record(r)
    return Pass(np.array([NO_READING if by_id[i]["severity"] is None else by_id[i]["severity"]
                          for i in at.ids]), tuple(_drivers(by_id[i]) for i in at.ids))


# --- ranges --------------------------------------------------------------------------------------


def redraw(at: Frame) -> np.ndarray:
    """How often each headline is drawn (columns) in each resample (rows), group by group."""
    chance = np.random.default_rng(config.LIVE_EVAL_SEED)
    times = np.zeros((config.LIVE_EVAL_BOOTSTRAPS, len(at.ids)))
    for name in sorted(set(at.group)):
        where = np.flatnonzero(at.group == name)
        times[:, where] = chance.multinomial(len(where), np.full(len(where), 1 / len(where)),
                                             size=len(times))
    return times


def wilson(share: float, count: float) -> tuple[float, float]:
    """Wilson's 95% range for a share seen in `count` headlines."""
    middle = (share + Z**2 / (2 * count)) / (1 + Z**2 / count)
    half = Z / (1 + Z**2 / count) * np.sqrt(
        share * (1 - share) / count + Z**2 / (4 * count**2))
    return max(0.0, float(middle - half)), min(1.0, float(middle + half))


def _effective(weights: np.ndarray) -> float:
    """The number of equally weighted headlines that would be as informative (Kish)."""
    return float(weights.sum() ** 2 / (weights**2).sum())


def _divide(top: np.ndarray, bottom: np.ndarray) -> np.ndarray:
    """nan where there is nothing beneath."""
    return np.divide(top, bottom, out=np.full(len(top), np.nan), where=bottom > 0)


def _resampled(passes: Sequence[Terms], weight: np.ndarray, times: np.ndarray) -> np.ndarray:
    """The average rate over the passes, in each resample. nan if any pass has nothing beneath."""
    return np.mean([_divide(times @ (weight * good), times @ (weight * of))
                    for good, of, _, _ in passes], axis=0)


def _middle(values: np.ndarray) -> tuple[float, float] | None:
    values = values[~np.isnan(values)]
    if not len(values):
        return None
    low, high = np.percentile(values, TAILS)
    return float(low), float(high)


def _rate(passes: Sequence[Terms], weight: np.ndarray, times: np.ndarray,
          proportion: bool = True) -> dict:
    """The average over the passes, its range, each pass, and the counts behind each pass."""
    each = [float((weight * good).sum() / (weight * of).sum()) if of.any() else None
            for good, of, _, _ in passes]
    out = {"value": None, "low": None, "high": None, "range": None, "effective": None,
           "each": [_round(v) for v in each],
           "k": [k for _, _, k, _ in passes], "n": [n for *_, n in passes]}
    usable = [p for p, v in zip(passes, each, strict=True) if v is not None]
    if not usable:
        return out  # nothing beneath: no rate, rather than 0% or 100%
    value = float(np.mean([v for v in each if v is not None]))
    count = min(_effective((weight * of)[of > 0]) for _, of, _, _ in usable)
    found, how = _middle(_resampled(usable, weight, times)), "resampled"
    other = wilson(value, count)
    if found is None or (not proportion and found[1] - found[0] < 10**-DIGITS):
        found, how = other, "wilson"
    elif proportion:
        found, how = _wider(found, other), "wider of two"
    return {**out, "value": _round(value), "low": _round(found[0]), "high": _round(found[1]),
            "range": how, "effective": round(count, 1)}


def _wider(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    return min(a[0], b[0]), max(a[1], b[1])


def _round(x: float | None) -> float | None:
    return None if x is None else round(float(x), DIGITS)


# --- one reader ----------------------------------------------------------------------------------


def _terms(at: Frame, got: Pass) -> dict[str, Terms]:
    """For each metric, which headlines are chances and which are successes."""
    important = at.severity >= config.LIVE_EVAL_IMPORTANT
    labelled, listed = at.severity >= 1, got.severity >= 1
    both, either = labelled & listed, labelled | listed
    same = np.array([a == b for a, b in zip(at.drivers, got.drivers, strict=True)], dtype=bool)
    given = got.severity != NO_READING  # no reading is never "within one" of a label
    off = np.abs(at.severity - got.severity)

    def share(good: np.ndarray, of: np.ndarray) -> Terms:
        good = good & of
        return good.astype(float), of.astype(float), int(good.sum()), int(of.sum())

    return {
        "important_listed": share(listed, important),
        "important_as_important": share(got.severity >= config.LIVE_EVAL_IMPORTANT, important),
        "precision": share(labelled, listed),
        "recall": share(listed, labelled),
        # F1 = 2 x both / (labelled + listed). Shown as: listed by both, of those listed by either.
        "f1": (2.0 * both, labelled.astype(float) + listed, int(both.sum()), int(either.sum())),
        "market_and_direction": share(same, both),
        "severity_exact": share(given & (off == 0), either),
        "severity_within_one": share(given & (off <= 1), either),
    }


def _opposite(at: Frame, got: Pass) -> int:
    """Headlines where the reader has a labelled market going the other way."""
    return sum(any((name, -way) in b and (name, -way) not in a and (name, way) not in b
                   for name, way in a)
               for a, b in zip(at.drivers, got.drivers, strict=True))


def score(at: Frame, passes: Sequence[Sequence[Mapping]], times: np.ndarray) -> dict:
    """Every metric for one reader. With several repeats the value is their average, and the range
    comes from redrawing headlines, not readings: a repeat is not a new headline."""
    got = [one_pass(at, p) for p in passes]
    terms = [_terms(at, g) for g in got]
    return {"metrics": {m: _rate([t[m] for t in terms], at.weight, times, m != "f1")
                        for m in METRICS},
            "wrong_direction": [_opposite(at, g) for g in got],
            "no_reading": [int((g.severity == NO_READING).sum()) for g in got],
            "no_reading_on_zero": [int(((g.severity == NO_READING) & (at.severity == 0)).sum())
                                   for g in got]}


def repeats_agree(at: Frame, passes: Sequence[Sequence[Mapping]], times: np.ndarray) -> dict | None:
    """The share of headlines given the same severity and drivers in every repeat; None with one.

    Most headlines are severity 0 every time, which flatters the first share. The second counts
    only those that at least one repeat listed. A headline without a reading never agrees."""
    if len(passes) < 2:
        return None
    got = [one_pass(at, p) for p in passes]
    severity = np.array([g.severity for g in got])
    same = (severity == severity[0]).all(axis=0) & (severity[0] != NO_READING) & np.array(
        [len(set(d)) == 1 for d in zip(*(g.drivers for g in got), strict=True)])

    def share(of: np.ndarray) -> dict:
        good = same & of
        return _rate([(good.astype(float), of.astype(float), int(good.sum()), int(of.sum()))],
                     at.weight, times)

    return {"all": share(np.ones(len(at.ids), dtype=bool)),
            "listed_at_least_once": share((severity >= 1).any(axis=0))}


# --- two readers ---------------------------------------------------------------------------------


def compare(at: Frame, passes: Sequence[Sequence[Mapping]], others: Sequence[Sequence[Mapping]],
            times: np.ndarray) -> dict:
    """The first reader's F1 less the second's, on the same headlines and the same redraws."""
    sides = [[_terms(at, one_pass(at, p))["f1"] for p in side] for side in (passes, others)]
    a, b = (_rate(side, at.weight, times, False) for side in sides)
    if a["value"] is None or b["value"] is None:
        return {"difference": None, "low": None, "high": None, "higher": False,
                "range_includes_zero": None}
    gap = a["value"] - b["value"]
    found = _middle(_resampled(sides[0], at.weight, times)
                    - _resampled(sides[1], at.weight, times))
    if gap and (found is None or found[1] - found[0] < 10**-DIGITS):
        # The same gap in every redraw, for example 100% against 0%: use each side's own range.
        found = a["low"] - b["high"], a["high"] - b["low"]
    low, high = found or (0.0, 0.0)
    return {"difference": _round(gap), "low": _round(low), "high": _round(high),
            "higher": gap > 0, "range_includes_zero": bool(low <= 0 <= high)}


def against_baseline(at: Frame, model: Sequence[Sequence[Mapping]],
                     keyword: Sequence[Sequence[Mapping]], times: np.ndarray) -> dict:
    """P12: without a higher F1 than the keyword reader, the model does not earn its cost."""
    found = compare(at, model, keyword, times)
    return {**found, "earns_its_cost": found["higher"]}


# --- the free filter -----------------------------------------------------------------------------


def most_unseen(groups: Sequence[Mapping[str, int]]) -> float:
    """The most stories, at 95% confidence, that groups can hold when none was found in any.

    One group: 3 in the number drawn. Several: their bounds are not added, because it is unlikely
    that every group had bad luck at once. The three are spent where a headline stands for most.
    A group drawn in full has nothing unseen."""
    left, total = RULE_OF_THREE, 0.0
    for g in sorted(groups, key=lambda g: -g["population"] / g["drawn"]):
        if g["population"] > g["drawn"]:
            share = min(1.0, left / g["drawn"])
            left -= share * g["drawn"]
            total += share * g["population"]
    return total


def filter_loss(at: Frame) -> dict:
    """What the free filter dropped, estimated from the headlines labelled in the dropped groups."""
    times = redraw(at)
    dropped = sorted({str(g) for g in at.group[~at.read]})
    out: dict = {"dropped_groups": {g: dict(at.groups[g]) for g in dropped}}
    for kind, least in (("listable", 1), ("important", config.LIVE_EVAL_IMPORTANT)):
        hit = at.severity >= least
        for g in dropped:
            here = hit & (at.group == g)
            if here.any():
                low, high = _middle(times @ (at.weight * here))
            else:
                low, high = 0.0, most_unseen([at.groups[g]])
            out["dropped_groups"][g][kind] = {
                "found": int(here.sum()), "lost": _round((at.weight * here).sum()),
                "low": _round(low), "high": _round(high)}
        out[kind] = _kept_and_lost(at, hit, times, most_unseen(
            [at.groups[g] for g in dropped if not (hit & (at.group == g)).any()]))
    return out


def _kept_and_lost(at: Frame, hit: np.ndarray, times: np.ndarray, unseen: float) -> dict:
    """Stories kept and lost, and the filter's recall: kept / (kept + lost). Its range is the wider
    of two, as above, and its worst case adds what may be hidden in groups where nothing was
    found."""
    kept, lost = at.weight * (hit & at.read), at.weight * (hit & ~at.read)
    out = {"found_kept": int((kept > 0).sum()), "found_lost": int((lost > 0).sum()),
           "kept": _round(kept.sum()), "lost": _round(lost.sum()),
           "lost_low": None, "lost_high": None, "recall": None, "recall_low": None,
           "recall_high": None, "share_lost": None}
    k, gone = times @ kept, times @ lost
    out["lost_low"] = _round(np.percentile(gone, TAILS[0]))
    out["lost_high"] = _round(np.percentile(gone, TAILS[1]) + unseen)
    if hit.any():
        recall = float(kept.sum() / (kept.sum() + lost.sum()))
        worst, best = _middle(_divide(k, k + gone + unseen)), _middle(_divide(k, k + gone))
        low, high = _wider((worst[0], best[1]), wilson(recall, _effective(at.weight[hit])))
        out |= {"recall": _round(recall), "share_lost": _round(1 - recall),
                "recall_low": _round(low), "recall_high": _round(high)}
    return out


# --- two sets of labels --------------------------------------------------------------------------


def agreement(a: Mapping[str, Mapping], b: Mapping[str, Mapping]) -> dict:
    """How often two labellers agree. Counts of headlines, not weighted: it describes the labels.

    Kappa is the agreement on listed-or-not beyond what chance would give (1 is perfect, 0 is
    chance). Most headlines are not listed, so the plain share is high whoever labels them."""
    if set(a) != set(b) or not a:
        raise ValueError("the two sets of labels are not for the same headlines")
    pairs = [(a[i], b[i]) for i in sorted(a)]
    for pair in pairs:
        for label in pair:
            check_record(label)
    listed = [(x["severity"] >= 1, y["severity"] >= 1) for x, y in pairs]
    both = [p for p, (x, y) in zip(pairs, listed, strict=True) if x and y]

    def share(good: Sequence[bool]) -> dict:
        return {"value": _round(sum(good) / len(good)) if good else None,
                "k": sum(good), "n": len(good)}

    out = {"severity": share([x["severity"] == y["severity"] for x, y in pairs]),
           "listed": share([x == y for x, y in listed]),
           "drivers": share([_drivers(x) == _drivers(y) for x, y in both])}
    seen = out["listed"]["k"] / len(pairs)
    p, q = (sum(side) / len(pairs) for side in zip(*listed, strict=True))
    chance = p * q + (1 - p) * (1 - q)
    return {**out, "kappa": _round((seen - chance) / (1 - chance)) if chance < 1 else None}


def labellers(rows: Sequence[Mapping], labels: Mapping[str, Mapping]) -> dict:
    """The two labellers' agreement, and how many headlines the third settled. Some of those are
    headlines where the two stored labels are the same, so they are counted as well."""
    first, second = ({r["id"]: r[who] for r in rows} for who in ("first", "second"))
    if set(first) != set(labels) or len(first) < len(rows):
        raise ValueError("the two labellers did not label the same headlines as the sample")
    settled = [r["id"] for r in rows if r["settled_by_third"]]
    return {**agreement(first, second), "settled": len(settled),
            "settled_though_same": sum(
                first[i]["severity"] == second[i]["severity"]
                and _drivers(first[i]) == _drivers(second[i]) for i in settled)}


# --- everything ----------------------------------------------------------------------------------


def score_all(sample: Sequence[Mapping], groups: Mapping, labels: Mapping[str, Mapping],
              readings: Sequence[Mapping], labelled_by: Sequence[Mapping], extra: str) -> dict:
    """Every result of a run, from what the run stores. `readings` has rows for the readers
    "model" (several repeats), "keyword" and `extra`: the same model with its other setting, once.

    A failed request says nothing about the model, so a run that holds one is not scored. If
    the extra pass is not complete, or holds no record at all, `<extra>_missing` says so and
    everything else is scored as usual."""
    if any(r["reader"] == "model" and r.get("failed") for r in readings):
        raise ValueError("a failed request is not a reading: the run is not finished")
    whole = frame(sample, groups, labels)
    at = whole.only_read()
    times = redraw(at)
    passes: dict[str, dict[int, list]] = {}
    for r in readings:
        passes.setdefault(r["reader"], {}).setdefault(r["repeat"], []).append(r)
    by = {who: [found[n] for n in sorted(found)] for who, found in passes.items()}
    pass_ = by.pop(extra, [[]])[0]
    missing = None
    if len(pass_) < len(at.ids) or any(r.get("failed") for r in pass_):
        missing = "unanswered"
    elif all(r["severity"] is None for r in pass_):
        missing = "unusable"
    else:
        by[extra] = [pass_]
    return {
        "readers": {who: score(at, p, times) for who, p in sorted(by.items())},
        "against_keyword": against_baseline(at, by["model"], by["keyword"], times),
        f"{extra}_missing": missing,
        f"{extra}_less_model": (None if missing
                                else compare(at, by[extra], by["model"], times)),
        "repeats": repeats_agree(at, by["model"], times),
        "filter": filter_loss(whole),
        "labelled": {"read": len(at.ids), "stories_read": _round(at.weight.sum()),
                     "listable": int((at.severity >= 1).sum()),
                     "important": int((at.severity >= config.LIVE_EVAL_IMPORTANT).sum())},
        "label_agreement": labellers(labelled_by, labels),
    }
