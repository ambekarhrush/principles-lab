"""Step D1 tests: the 36-holding portfolio adds up and starts at its targets (P13)."""

from dataclasses import replace

import pytest

from plab import config, holdings
from tests.test_valuation import moved, start_market

TARGETS = {h[0]: h[3] for h in config.LIVE_HOLDINGS}


@pytest.fixture(scope="module")
def units():
    return holdings.starting_units(start_market())


def test_the_approved_portfolio():
    assert len(TARGETS) == 36
    assert sum(TARGETS.values()) == pytest.approx(1.0)
    assert {h[2] for h in config.LIVE_HOLDINGS} == set(config.ASSET_CLASSES)
    assert all(h[4] in config.LIVE_METHODS for h in config.LIVE_HOLDINGS)


def test_every_holding_starts_at_its_target(units):
    book = holdings.value_book(units, start_market())
    assert book.total == pytest.approx(100_000_000)
    assert {r.id: r.weight for r in book.rows} == pytest.approx(TARGETS)


def test_units_are_value_over_unit_price(units):
    # 6% of 100m = 6m; at 100 a share that is 60,000 shares
    assert units["sp500"] == pytest.approx(60_000)
    # The office is worth 4m on its terms, so we hold one of it
    assert units["office"] == pytest.approx(1.0)


def test_a_price_move_changes_only_what_depends_on_it(units):
    before = holdings.value_book(units, start_market())
    after = holdings.value_book(units, moved(start_market(), "EFA", -0.10))
    changed = {b.id for b, a in zip(before.rows, after.rows, strict=True) if a.value != b.value}
    assert changed == {"developed"}
    assert after.total == pytest.approx(100_000_000 - 400_000)  # 4m x 10%


def test_weights_always_sum_to_one(units):
    book = holdings.value_book(units, moved(start_market(DGS10=0.01), "SPY", -0.3))
    assert sum(r.weight for r in book.rows) == pytest.approx(1.0)
    assert sum(c["value"] for c in book.by_class()) == pytest.approx(book.total)


def test_value_and_exposure_are_separate_for_a_derivative(units):
    put = holdings.value_book(units, start_market()).row("sp500_put")
    assert put.value == pytest.approx(300_000)
    assert put.exposure < -3_000_000


def test_a_split_in_one_share_does_not_disturb_the_portfolio(units):
    market = start_market()
    split = replace(market, close=market.close | {"MSFT": 50.0}, splits={"MSFT": 2.0})
    book = holdings.value_book(units, split)
    assert book.total == pytest.approx(100_000_000)
    assert book.row("microsoft").value == pytest.approx(2_000_000)


def test_the_working_ends_at_the_value_in_the_table(units):
    # Technology is up 25% since the round, so one 0.4% stake is worth 2.75m, not 2m
    market = moved(start_market(), "XLK", 0.25)
    row = holdings.value_book(units, market).row("startup")
    assert row.value == pytest.approx(2_750_000)
    assert "$2.75m" in row.steps[-1]
    other = holdings.value_book(units | {"startup": 0.5}, market).row("startup")
    assert "0.5" in other.steps[-1] and "$1.38m" in other.steps[-1]


def test_the_working_reads_cleanly(units):
    # A rounding error of a hair below zero must not print as "−0.00%"
    office = holdings.value_book(units, start_market(DGS10=-1e-12)).row("office")
    assert "−0.00%" not in " ".join(office.steps)
    assert "× 1 unit, set" in office.steps[-1]


def test_units_for_an_unknown_holding_are_refused(units):
    with pytest.raises(holdings.ValuationError, match="unknown"):
        holdings.value_book(units | {"tulips": 1.0}, start_market())


def test_the_table_prints_every_holding(units):
    text = holdings.render(holdings.value_book(units, start_market()))
    assert all(h[1] in text for h in config.LIVE_HOLDINGS)
    assert "$100.00m" in text
