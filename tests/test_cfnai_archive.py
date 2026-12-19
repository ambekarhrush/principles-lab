"""Step 1 tests: first-release CFNAI-MA3 values from the Chicago Fed's release PDFs (P2)."""

from datetime import date

import pandas as pd
import pytest

from plab import cfnai_archive, config

# Table text as extracted from the January 2008 release PDF.
JANUARY_2008 = """
 Dec ’07 Nov ’07  Oct ’07 Sep ’07 Aug ’07 Jul ’07  Dec ’06
CFNAI
Current –0.91 –0.29 –0.81 –0.39 –0.78 +0.19 +0.65
Previous   N/A –0.27 –0.89 –0.42 –0.77 +0.18 +0.63
CFNAI-MA3
Current –0.67 –0.50 –0.66 –0.33 –0.24 –0.07 –0.13
Previous   N/A –0.53 –0.69 –0.33 –0.23 –0.07 –0.13
Current and Previous values reflect index values as of the January 22, 2008, release and
December 20, 2007, release, respectively.
"""


def test_parse_release_reads_the_ma3_row_as_published_that_day():
    rows = cfnai_archive.parse_release(JANUARY_2008)
    assert len(rows) == 7
    assert rows[0] == (date(2007, 12, 1), date(2008, 1, 22), -0.67)
    assert rows[5] == (date(2007, 7, 1), date(2008, 1, 22), -0.07)
    assert rows[6] == (date(2006, 12, 1), date(2008, 1, 22), -0.13)  # year-ago month


def test_parse_release_reads_plus_signs_and_zero():
    text = JANUARY_2008.replace("–0.67 –0.50", "+0.67 0.00")
    values = [v for _, _, v in cfnai_archive.parse_release(text)]
    assert values[:2] == [0.67, 0.0]


def test_parse_release_refuses_a_changed_layout():
    with pytest.raises(ValueError, match="layout"):
        cfnai_archive.parse_release(JANUARY_2008.replace("CFNAI-MA3", "MA3"))


def test_release_urls_follow_the_published_pattern():
    url = cfnai_archive.release_url(2009, 8)
    assert (
        url == "https://www.chicagofed.org/-/media/publications/cfnai/2009/cfnai-august2009-pdf.pdf"
    )


def frame(rows, source):
    return pd.DataFrame(
        {
            "date": pd.to_datetime([r[0] for r in rows]),
            "published": pd.to_datetime([r[1] for r in rows]),
            "value": [r[2] for r in rows],
            "source": source,
        }
    )


@pytest.fixture
def alfred():
    return frame(
        [("2011-03-01", "2011-05-23", -0.10), ("2011-04-01", "2011-05-23", 0.20)], "ALFRED"
    )


def test_archive_fills_only_the_years_before_alfred(alfred):
    archive = frame(
        [
            ("2008-01-01", "2008-02-25", -0.5),
            ("2011-03-01", "2011-04-25", -0.12),
            ("2011-03-01", "2011-05-23", -0.10),  # same vintage as ALFRED: checked, not kept
        ],
        "Chicago Fed release",
    )
    merged, findings = cfnai_archive.merge(alfred, archive)
    assert findings == []
    assert list(merged["source"]) == ["Chicago Fed release"] * 2 + ["ALFRED"] * 2
    assert merged["published"].min() == pd.Timestamp("2008-02-25")


def test_archive_that_disagrees_with_alfred_blocks(alfred):
    archive = frame([("2011-04-01", "2011-05-23", 0.30)], "Chicago Fed release")
    _, (f,) = cfnai_archive.merge(alfred, archive)
    assert (f.rule, f.severity, f.subject) == (
        "archive_reconciliation",
        "critical",
        config.GROWTH_SERIES,
    )


def test_archive_without_overlap_cannot_be_checked_and_blocks(alfred):
    archive = frame([("2008-01-01", "2008-02-25", -0.5)], "Chicago Fed release")
    _, (f,) = cfnai_archive.merge(alfred, archive)
    assert f.rule == "archive_reconciliation"


def test_read_archive_round_trip(tmp_path):
    rows = cfnai_archive.parse_release(JANUARY_2008)
    path = tmp_path / "archive.csv"
    cfnai_archive.write_archive(rows_by_url={"u": rows}, path=path)
    table = cfnai_archive.read_archive(path)
    assert list(table.columns) == ["date", "published", "value", "source"]
    assert len(table) == 7 and table["value"].iloc[0] == -0.13  # sorted by date


def test_fetch_uses_injected_text_reader():
    rows = cfnai_archive.fetch((2008, 1), (2008, 1), lambda url: JANUARY_2008)
    assert list(rows) == [cfnai_archive.release_url(2008, 1)]


def test_fetch_refuses_a_release_filed_under_another_month():
    with pytest.raises(ValueError, match="month"):
        cfnai_archive.fetch((2008, 2), (2008, 2), lambda url: JANUARY_2008)


@pytest.mark.parametrize(
    "broken",
    [
        JANUARY_2008.replace("Nov ’07", "Oct ’07", 1),  # months not consecutive
        JANUARY_2008.replace("Dec ’06", "Nov ’06"),  # year-ago month wrong
        JANUARY_2008.replace("January 22, 2008", "March 22, 2008"),  # latest month too old
    ],
)
def test_release_with_inconsistent_months_is_refused(broken):
    with pytest.raises(ValueError, match="months"):
        cfnai_archive.check_release(cfnai_archive.parse_release(broken))


def test_shifted_month_in_the_shared_release_blocks(alfred):
    archive = frame(
        [("2011-03-01", "2011-05-23", -0.10), ("2011-02-01", "2011-05-23", 0.20)],
        "Chicago Fed release",
    )
    _, findings = cfnai_archive.merge(alfred, archive)
    assert [f.rule for f in findings] == ["archive_reconciliation"]


def test_reconciliation_summary_records_what_was_compared(alfred):
    archive = frame([("2011-03-01", "2011-05-23", -0.10)], "Chicago Fed release")
    summary = cfnai_archive.reconciliation_summary(alfred, archive)
    assert summary == {"release": "2011-05-23", "compared": 1, "max_abs_diff": 0.0}
