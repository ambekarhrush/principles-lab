"""The morning brief (Step 11): what changed at the latest close, written by the analyst and
checked like any answer (P11).

A scheduled job (`.github/workflows/morning-brief.yml`, or `make brief` locally) runs:

1. the data build (P1): download, validate, snapshot. A failed download or blocking finding
   gives a dated "no brief" entry with the reason. Nothing is briefed from older data.
2. the engines (P10), by loading the snapshot. Engines that fail their checks: no brief.
3. a fixed set of five tool calls, chosen by code, not the model, so every brief covers the
   same ground: the day's return and the year to date against 60/40, risk now, what changed
   risk over the last few trading days, and the regime.
4. the analyst writes a short brief from those results, with no tools offered. Its numbers
   are checked exactly as an answer's are; a failing brief gets the analyst's retry. If it
   still fails, or the model cannot be reached, a facts-only brief written by code from the
   same results is published instead, labelled so, after passing the same number check; if
   even that fails, the day has no brief. A sentence that fails the check is never published.

Every run adds one row to `briefs/runs.csv`, with how it was started. An unexpected error is
logged as status "error" with the exception's type only (its message could carry a key), and
fails the job; so does a brief that cost more than config.BRIEF_MAX_COST_USD. Only a failure
to write the log itself leaves no row; the Actions history still lists that run. A blocked
data day is the system working: it is recorded and the job passes.

Run: python -m agent.brief
"""

from __future__ import annotations

import csv
import json
import os
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from agent import llm
from agent.analyst import USAGE_KEYS, _retry_message, system_prompt
from agent.verify import Issue, trace, verify
from plab import config

ROOT = Path(__file__).resolve().parents[1]
BRIEF_DIR = ROOT / config.BRIEF_DIR
RUN_FIELDS = ("run_at", "trigger", "brief_date", "snapshot", "status", "reason", "seconds",
              "cost_usd")
NAMES = {"environment_risk_parity": "All Weather", "sixty_forty": "60/40"}
BRIEFED = ("verified", "facts_only")  # statuses that are a brief, not a missing one

REQUEST = """Write this morning's risk brief for an investment team, from the tool results
below only. Today's close is {date}.

- At most {words} words. Start with a one-sentence bold headline: what mattered most.
- Then three or four short bullet points: the day and the year to date against 60/40; risk
  now and its largest contributor; what changed risk since {date_from}, split into holdings
  and markets as the tool gives it; the regime.
- Every number cites its tool result, as the contract says. No forecasts, no advice.
- This is a brief, not an answer to a question: do not end with a verdict line.

Tool results, each with its citation id:
{results}"""


@dataclass
class Brief:
    date: str
    snapshot: str
    status: str  # verified | facts_only | no_brief
    text: str
    numbers_traced: int = 0  # numbers matched to a tool field (P10: not counted in a page)
    calls: list[dict] = field(default_factory=list)
    matched: list[tuple] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)  # why the written brief failed, if it did
    draft: str = ""  # the model's last draft when the facts were published instead
    retried: bool = False
    reason: str = ""  # why there is no brief, or why the facts were published
    model: str = ""
    usage: dict = field(default_factory=lambda: dict.fromkeys(USAGE_KEYS, 0))
    cost: float = 0.0
    seconds: float = 0.0
    data: dict = field(default_factory=dict)  # the data build behind it, from its manifest
    written_at: str = ""


# --- the facts ------------------------------------------------------------------------------


def plan(registry) -> list[tuple[str, dict]]:
    """The five calls, with dates set by code from the snapshot's trading days."""
    days = registry.portfolio.days
    last = days[-1]
    back = days[max(0, len(days) - 1 - config.BRIEF_RISK_CHANGE_DAYS)]
    s = config.BRIEF_STRATEGY
    return [
        ("get_performance", {"strategy": s, "start": str(last.date())}),  # from the prior close
        ("get_performance", {"strategy": s, "start": f"{last.year}-01-01"}),
        ("get_risk", {"strategy": s}),
        ("explain_risk_change", {"strategy": s, "date_from": str(back.date())}),
        ("get_regime", {}),
    ]


def gather(registry) -> list[dict]:
    """Run the planned calls; each result carries a citation id, T1 to T5."""
    calls = []
    for i, (name, args) in enumerate(plan(registry), start=1):
        result = registry.call(name, args)
        calls.append({"id": f"T{i}", "tool": name, "inputs": args, "result": result})
    return calls


def _pct(x: float, digits: int = 2) -> str:
    return f"{x * 100:.{digits}f}%"


def _points(x: float) -> str:
    return f"{x * 100:+.2f} points"


def facts_only(calls: list[dict]) -> str:
    """The brief written by code from the same results, each line cited. Published when the
    analyst's brief fails its check; the first line says what it is."""
    got = {c["id"]: c["result"].get("data") for c in calls}
    lines = ["**Facts only: written by code from this morning's tool results.**"]
    name = NAMES.get(config.BRIEF_STRATEGY, config.BRIEF_STRATEGY)
    bench = NAMES.get(config.ATTRIBUTION_BENCHMARK, config.ATTRIBUTION_BENCHMARK)
    if day := got.get("T1"):
        lines.append(
            f"- On {day['period']['end']}, {name} returned {_pct(day['strategy']['total_return'])}"
            f" against {_pct(day['benchmark']['total_return'])} for {bench} [T1]."
        )
    if year := got.get("T2"):
        lines.append(
            f"- Since {year['period']['start']}: {_pct(year['strategy']['total_return'])} against "
            f"{_pct(year['benchmark']['total_return'])} [T2]."
        )
    if r := got.get("T3"):
        lines.append(
            f"- Volatility is {_pct(r['volatility'])} a year; the one-day 99% VaR is "
            f"{_pct(r['var_99']['historical'])} of NAV (historical) [T3]."
        )
        if r.get("top_contributors"):
            top = r["top_contributors"][0]
            lines.append(
                f"- {top['asset']} carries the most risk: {_pct(top['share'], 1)} of it [T3].")
    if c := got.get("T4"):
        lines.append(
            f"- Since {c['date_from']}, volatility went from {_pct(c['before'])} to "
            f"{_pct(c['after'])}: {_points(c['exposure'])} from holdings and "
            f"{_points(c['market'])} from markets [T4]."
        )
    if g := got.get("T5"):
        regime = (g["regime"] or "not labelled").replace("_", " ")
        lines.append(
            f"- Regime: {regime}, with growth {g['growth']['direction']} and inflation "
            f"{g['inflation']['direction']} in the latest labelled month [T5]."
        )
    errors = [f"{c['id']} {c['tool']}: {c['result']['error']}" for c in calls
              if "error" in c["result"]]
    lines += [f"- A tool refused: {e} [{e.split()[0]}]." for e in errors]
    return "\n".join(lines)


# --- writing --------------------------------------------------------------------------------


def check(text: str, results: dict[str, dict]) -> list[Issue]:
    """The answer's number check (P11), plus the brief's length."""
    issues = verify(text, results)
    words = len(text.split())
    if words > config.BRIEF_MAX_WORDS:
        issues.append(Issue(str(words), "", f"{words} words; the limit is "
                                            f"{config.BRIEF_MAX_WORDS} words"))
    return issues


def _request(calls: list[dict], registry) -> str:
    last = registry.portfolio.days[-1]
    back = next(c["inputs"]["date_from"] for c in calls if c["tool"] == "explain_risk_change")
    results = "\n".join(json.dumps({"citation": c["id"], **c["result"]}, default=str)
                        for c in calls)
    return REQUEST.format(date=last.date(), words=config.BRIEF_MAX_WORDS, date_from=back,
                          results=results)


def write(registry, client, calls: list[dict]) -> Brief:
    """The analyst's brief if it passes the check (after the retry), else the facts."""
    started = time.monotonic()
    pf = registry.portfolio
    results = {c["id"]: c["result"] for c in calls}
    out = Brief(date=pf.as_of, snapshot=pf.snapshot, status="", text="", calls=calls)
    messages = [{"role": "system", "content": system_prompt()},
                {"role": "user", "content": _request(calls, registry)}]
    text, issues = None, []
    try:
        for attempt in range(1 + config.ANALYST_RETRIES):
            if attempt:
                out.retried = True
                messages.append({"role": "user", "content": _retry_message(issues)})
            reply = client.chat(messages, [])
            out.model = reply.get("model", out.model)
            for key in USAGE_KEYS:
                out.usage[key] += (reply.get("usage") or {}).get(key, 0)
            message = reply["choices"][0].get("message") or {}
            text = message.get("content") or ""
            messages.append({"role": "assistant", "content": text,
                             "reasoning_content": message.get("reasoning_content") or ""})
            issues = check(text, results)
            if not issues:
                break
    except llm.LLMError as exc:
        out.reason = f"the model could not be used: {exc}"
        text, issues = None, []
    out.cost = llm.cost(out.usage)
    if text and not issues:
        out.status, out.text = "verified", text
    else:
        out.status, out.text = "facts_only", facts_only(calls)
        out.draft, out.issues = text or "", issues
        out.reason = out.reason or "the written brief failed its number check"
        wrong = verify(out.text, results)
        if wrong:  # never publish a sentence that fails the check, even one written by code
            found = "; ".join(f"{i.number}: {i.reason}" for i in wrong)
            out.status, out.text = "no_brief", ""
            out.reason += f"; the facts-only brief also failed its number check ({found})"
    out.matched = trace(out.text, results) if out.text else []
    out.numbers_traced = len(out.matched)
    out.seconds = time.monotonic() - started
    return out


# --- the scheduled run ----------------------------------------------------------------------


def newest_manifest(data_dir: Path | None = None) -> dict:
    """The latest data build's manifest, passed or not (a blocked build is briefed as such)."""
    from plab import data

    folder = (data_dir or data.DATA_DIR) / "manifests"
    found = [json.loads(p.read_text()) for p in folder.glob("*.json")]
    return max(found, key=lambda m: m["downloaded_at"])


def _load(snapshot: str):  # pragma: no cover - runs every engine on the full history
    from plab import tools

    return tools.Registry(tools.Portfolio.load(snapshot=snapshot))


def _data_summary(m: dict) -> dict:
    return {"snapshot": m["snapshot_hash"], "as_of": m["as_of"], "passed": m["passed"],
            "excused": len(m.get("excused", [])), "checks_not_run": m.get("checks_not_run", []),
            "downloaded_at": m.get("downloaded_at")}


def render(b: Brief) -> str:
    """The brief as Markdown, for reading on GitHub."""
    head = f"# Morning brief, {b.date}\n\n"
    if b.status == "no_brief":
        return head + f"No brief today: {b.reason}.\n"
    label = {"verified": "Written by the research agent; "
                         "every number checked against a tool result.",
             "facts_only": f"Facts only ({b.reason}); written by code from the tool results."}
    calls = "\n".join(f"- [{c['id']}] `{c['tool']}` {json.dumps(c['inputs'])}" for c in b.calls)
    return (head + f"_{label[b.status]}_\n\n{b.text.strip()}\n\n---\n\nSnapshot `{b.snapshot}`, "
            f"prices to {b.date}. Back-test, not live returns.\n\nTool calls:\n{calls}\n")


def _save(folder: Path, b: Brief) -> None:
    (folder / f"{b.date}.json").write_text(json.dumps(asdict(b), indent=2, default=str) + "\n")
    (folder / f"{b.date}.md").write_text(render(b))


def _log(folder: Path, row: dict) -> None:
    path = folder / "runs.csv"
    new = not path.exists()
    with open(path, "a", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=RUN_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)


def run(
    folder: Path = BRIEF_DIR,
    client=None,
    *,
    data_main: Callable[[list[str]], int] | None = None,
    manifest: Callable[[], dict] = newest_manifest,
    load: Callable[[str], object] = _load,
    now: str | None = None,
    trigger: str | None = None,
) -> int:
    """One run. Returns the job's exit code (1 when a person should look). `trigger` is how it
    was started: GitHub's event name (schedule, workflow_dispatch) in the workflow, else
    "local"; only scheduled runs count as running unattended."""
    trigger = trigger or os.environ.get("GITHUB_EVENT_NAME") or "local"
    started = time.monotonic()
    now = now or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if data_main is None:  # pragma: no cover - the real download
        from plab import data

        data_main = data.main

    def log(date: str, snapshot: str, status: str, reason: str = "", cost: float = 0.0):
        row = {"run_at": now, "trigger": trigger, "brief_date": date, "snapshot": snapshot,
               "status": status, "reason": reason,
               "seconds": f"{time.monotonic() - started:.0f}", "cost_usd": f"{cost:.4f}"}
        _log(folder, row)
        print("run logged: " + ", ".join(f"{k}={v}" for k, v in row.items() if v))

    def no_brief(reason: str, m: dict | None = None) -> int:
        b = Brief(date=now[:10], snapshot=(m or {}).get("snapshot_hash", ""), status="no_brief",
                  text="", reason=reason, data=_data_summary(m) if m else {}, written_at=now)
        if not _is_brief(folder / f"{b.date}.json"):  # never overwrite a day's real brief
            _save(folder, b)
        log(b.date, b.snapshot, "no_brief", reason)
        return 0

    try:
        return _steps(folder, client, data_main, manifest, load, now, log, no_brief)
    except Exception as exc:  # logged by type only: a message could carry a key
        log(now[:10], "", "error", type(exc).__name__)
        return 1


def _is_brief(path: Path) -> bool:
    return path.exists() and json.loads(path.read_text())["status"] in BRIEFED


def _steps(folder, client, data_main, manifest, load, now, log, no_brief) -> int:
    """The run's steps, in order; `run` logs whatever happens."""
    code = data_main([])
    if code == 2:
        return no_brief("the data download failed (the job log has the vendor's message)")
    m = manifest()
    if code != 0:
        found = "; ".join(f"{f['rule']} {f['subject']}: {f['detail']}" for f in m["blocking"])
        return no_brief(f"data validation blocked the snapshot ({found})", m)
    if _is_brief(folder / f"{m['as_of']}.json"):
        log(m["as_of"], m["snapshot_hash"], "no_new_data", "no close since the last brief")
        return 0
    try:
        registry = load(m["snapshot_hash"])
    except ValueError as exc:
        return no_brief(f"the engines did not pass their checks ({exc})", m)
    b = write(registry, client, gather(registry))
    b.data, b.written_at = _data_summary(m), now
    _save(folder, b)
    over = b.cost > config.BRIEF_MAX_COST_USD
    reason = b.reason + ("; " if b.reason and over else "")
    reason += f"over budget: ${b.cost:.4f} > ${config.BRIEF_MAX_COST_USD}" if over else ""
    log(b.date, b.snapshot, b.status, reason, b.cost)
    return 1 if over else 0


class _NoKey:
    """Stands in for the model when its key is missing: the facts are still published."""

    def chat(self, messages, tools):
        raise llm.LLMError(f"{config.LLM_KEY_NAME} is not set")


def main() -> int:  # pragma: no cover - needs the network
    from plab import data

    try:
        client = llm.DeepSeek(data.read_key(config.LLM_KEY_NAME, ROOT / ".env"))
    except data.DownloadError:
        client = _NoKey()
    return run(BRIEF_DIR, client)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
