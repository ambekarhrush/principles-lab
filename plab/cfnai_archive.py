"""First-release CFNAI-MA3 values, 2007 to 2011, from the Chicago Fed's release PDFs (P2).

ALFRED's vintages of CFNAIMA3 begin on 2011-05-23. Before that, the only record of what
was known at the time is the Chicago Fed's monthly news release. Each one prints the
three-month average for the latest six months (and the year-ago month) as of release day.

`make cfnai-archive` downloads the releases, reads those tables and writes
data/reference/cfnai_ma3_releases.csv, which is committed with a source URL on every row.
The data build merges it in front of ALFRED and checks the two agree on the release they
share (May 2011). If they don't, the build blocks.
"""

from __future__ import annotations

import calendar
import io
import re
import urllib.request
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from plab import config
from plab.findings import Finding

SOURCE = "Chicago Fed release"
MONTH_TOKEN = re.compile(r"\b([A-Z][a-z]{2})[a-z]?\.?\s*[’'](\d\d)\b")
MA3_ROW = re.compile(r"CFNAI-MA3\s+Current\s+([^\n]+)")
VALUE = re.compile(r"[–+-]?\d+\.\d\d")
RELEASE_DATE = re.compile(r"as of the\s+([A-Z][a-z]+\s+\d{1,2},\s+\d{4}),\s+release")
MONTHS = {abbr: i for i, abbr in enumerate(calendar.month_abbr) if abbr}

Row = tuple[date, date, float]  # (month, published, CFNAI-MA3)


def release_url(year: int, month: int) -> str:
    name = calendar.month_name[month].lower()
    return config.CFNAI_ARCHIVE_URL.format(year=year, month=name)


def parse_release(text: str) -> list[Row]:
    """Read the CFNAI-MA3 'Current' row of one release, with the months it refers to."""
    header = next((line for line in text.splitlines() if len(MONTH_TOKEN.findall(line)) >= 7), None)
    ma3 = MA3_ROW.search(text)
    released = RELEASE_DATE.search(text)
    if not (header and ma3 and released):
        raise ValueError("Release layout not recognised; check the PDF by hand.")
    months = [date(2000 + int(yy), MONTHS[mon], 1) for mon, yy in MONTH_TOKEN.findall(header)]
    values = [float(v.replace("–", "-")) for v in VALUE.findall(ma3.group(1))]
    if len(values) != len(months):
        found = f"{len(months)} months, {len(values)} values"
        raise ValueError(f"Release layout not recognised: {found}.")
    published = datetime.strptime(" ".join(released.group(1).split()), "%B %d, %Y").date()
    return [(month, published, value) for month, value in zip(months, values, strict=True)]


def check_release(rows: list[Row]) -> None:
    """Refuse a release whose months are not the six before release day plus the year-ago one."""
    months = [pd.Period(month, freq="M") for month, _, _ in rows]
    released = pd.Period(rows[0][1], freq="M")
    expected = [released - k for k in range(1, 7)] + [released - 13]
    if months != expected:
        raise ValueError(f"Release of {rows[0][1]}: months {months} are not {expected}.")


def pdf_text(url: str) -> str:
    """Download a release and return its text. Needs the optional `pypdf` package."""
    from pypdf import PdfReader

    request = urllib.request.Request(url, headers={"User-Agent": "plab"})
    with urllib.request.urlopen(request, timeout=config.HTTP_TIMEOUT_SECONDS) as response:
        reader = PdfReader(io.BytesIO(response.read()))
    return "\n".join(page.extract_text() for page in reader.pages)


def fetch(
    first: tuple[int, int], last: tuple[int, int], get_text: Callable[[str], str] = pdf_text
) -> dict[str, list[Row]]:
    """Parse every monthly release from `first` to `last` (year, month), keyed by URL."""
    rows = {}
    for period in pd.period_range(
        f"{first[0]}-{first[1]:02d}", f"{last[0]}-{last[1]:02d}", freq="M"
    ):
        url = release_url(period.year, period.month)
        release = parse_release(get_text(url))
        check_release(release)
        if pd.Period(release[0][1], freq="M") != period:
            raise ValueError(f"{url} holds the release of {release[0][1]}, not of month {period}.")
        rows[url] = release
    return rows


def write_archive(rows_by_url: dict[str, list[Row]], path: Path) -> None:
    records = [
        {"date": m, "published": p, "value": v, "source_url": url}
        for url, rows in rows_by_url.items()
        for m, p, v in rows
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(records).sort_values(["date", "published"])
    table.to_csv(path, index=False, lineterminator="\n")


def read_archive(path: Path) -> pd.DataFrame:
    table = pd.read_csv(path, parse_dates=["date", "published"])
    table = table.sort_values(["date", "published"], ignore_index=True)
    return table[["date", "published", "value"]].assign(source=SOURCE)


def merge(alfred: pd.DataFrame, archive: pd.DataFrame) -> tuple[pd.DataFrame, list[Finding]]:
    """Put archive vintages before ALFRED's first one, after checking they agree on it."""
    first = alfred["published"].min()
    shared = archive[archive["published"] == first].merge(
        alfred, on=["date", "published"], how="left", suffixes=("_archive", "_alfred")
    )
    findings = []
    for row in shared[shared["value_alfred"].isna()].itertuples():
        detail = f"release PDF has {row.date.date()}, ALFRED's first vintage does not"
        findings.append(
            Finding(
                "archive_reconciliation", "critical", config.GROWTH_SERIES, row.date.date(), detail
            )
        )
    if shared.empty:
        detail = f"no release in the archive matches ALFRED's first vintage {first.date()}"
        findings.append(
            Finding("archive_reconciliation", "critical", config.GROWTH_SERIES, None, detail)
        )
    gap = (shared["value_archive"] - shared["value_alfred"]).abs()
    for row in shared[gap > config.CFNAI_ARCHIVE_TOLERANCE].itertuples():
        detail = f"release PDF {row.value_archive}, ALFRED {row.value_alfred}"
        findings.append(
            Finding(
                "archive_reconciliation", "critical", config.GROWTH_SERIES, row.date.date(), detail
            )
        )
    earlier = archive[archive["published"] < first]
    merged = pd.concat([earlier, alfred]).sort_values(["date", "published"], ignore_index=True)
    return merged, findings


def reconciliation_summary(alfred: pd.DataFrame, archive: pd.DataFrame) -> dict:
    """What the archive-to-ALFRED check compared, for the manifest and report."""
    first = alfred["published"].min()
    shared = archive[archive["published"] == first].merge(alfred, on=["date", "published"])
    gap = (shared["value_x"] - shared["value_y"]).abs()
    return {
        "release": str(first.date()),
        "compared": len(shared),
        "max_abs_diff": round(float(gap.max()), 6) if len(gap) else None,
    }


def main() -> int:
    from plab.data import DATA_DIR

    rows = fetch(config.CFNAI_ARCHIVE_FIRST, config.CFNAI_ARCHIVE_LAST)
    path = DATA_DIR / config.CFNAI_ARCHIVE_FILE
    write_archive(rows, path)
    print(f"{sum(map(len, rows.values()))} values from {len(rows)} releases written to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
