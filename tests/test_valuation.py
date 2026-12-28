"""Step D1 tests: each valuation method against a hand-worked example (P13).

Prices here are made up; market levels are the ones the terms were set from.
"""

import math
from dataclasses import replace
from datetime import timedelta

import pytest

from plab import config, valuation
from plab.valuation import Market, ValuationError, value

TERMS = {h[0]: (h[4], h[5]) for h in config.LIVE_HOLDINGS}


def start_market(**level_changes) -> Market:
    """The start date, every price 100, every index unchanged since both anchor dates."""
    tickers = {t[key] for _, t in TERMS.values() for key in ("ticker", "index", "peer") if key in t}
    prices = dict.fromkeys(tickers, 100.0)
    levels = dict(config.LIVE_LEVELS_AT_START)
    for name, change in level_changes.items():
        levels[name] += change
    return Market(
        day=config.LIVE_START, close=prices, adjusted=dict(prices),
        anchors={config.LIVE_START: dict(prices), config.LIVE_REPORTED: dict(prices)},
        levels=levels, start_close=dict(prices),
    )


def moved(market: Market, ticker: str, change: float) -> Market:
    price = market.close[ticker] * (1 + change)
    return replace(market, close=market.close | {ticker: price},
                   adjusted=market.adjusted | {ticker: price})


def of(holding: str, market: Market):
    return value(*TERMS[holding], market)


# --- market price ------------------------------------------------------------------


def test_a_listed_holding_is_worth_its_close():
    v = of("sp500", start_market())
    assert v.amount == 100.0
    assert v.exposure == 100.0


# --- property ----------------------------------------------------------------------


def test_office_income_over_required_yield():
    # 260,000 / 0.065 = 4,000,000
    assert of("office", start_market()).amount == pytest.approx(4_000_000)


def test_office_takes_half_of_a_rate_rise():
    # +0.16 points on the 10-year; half reaches the yield: 6.50% -> 6.58%
    # 260,000 / 0.0658 = 3,951,368
    assert of("office", start_market(DGS10=0.0016)).amount == pytest.approx(3_951_368, abs=1)


@pytest.mark.parametrize("name", ["warehouses", "apartments"])
def test_other_buildings_start_at_four_million(name):
    assert of(name, start_market()).amount == pytest.approx(4_000_000)


# --- private companies ---------------------------------------------------------------


def test_software_company_multiple_less_discount_less_debt():
    # 20m x 14 = 280m; less 25% = 210m; less 50m debt = 160m; 2.5% = 4m
    assert of("software", start_market()).amount == pytest.approx(4_000_000)


def test_debt_magnifies_a_fall_in_the_multiple():
    # Technology shares -4.2%: 210m x 0.958 = 201.18m; -50m = 151.18m; 2.5% = 3,779,500 (-5.5%)
    v = of("software", moved(start_market(), "XLK", -0.042))
    assert v.amount == pytest.approx(3_779_500)


def test_a_company_worth_less_than_its_debt_is_worth_nothing_to_shareholders():
    # 160m x 0.3 = 48m, below 60m of debt: owners lose their stake, they do not owe more
    assert of("industrial", moved(start_market(), "SPY", -0.70)).amount == 0.0


def test_startup_moves_one_and_a_half_times_technology_since_its_round():
    # 500m x (1 + 1.5 x 10%) = 575m; 0.4% = 2.3m
    v = of("startup", moved(start_market(), "XLK", 0.10))
    assert v.amount == pytest.approx(2_300_000)


def test_buyout_fund_moves_one_point_three_times_shares_since_its_report():
    # 4m x (1 - 1.3 x 10%) = 3.48m
    assert of("buyout", moved(start_market(), "SPY", -0.10)).amount == pytest.approx(3_480_000)


# --- discounted cash flows -------------------------------------------------------------


@pytest.mark.parametrize("name,par", [("company_loan", 4e6), ("property_loan", 2e6)])
def test_a_loan_paying_its_required_return_is_worth_par(name, par):
    assert of(name, start_market()).amount == pytest.approx(par)


def test_company_loan_loses_when_its_required_spread_widens():
    # Spread +0.11 points x 3 = +0.33 points. Each year pays 0.33% x 4m = 13,200 too little,
    # for 5 years, discounted at 4.19% + 5.5% + 0.33% = 10.02%.
    annuity = (1 - 1.1002**-5) / 0.1002
    v = of("company_loan", start_market(BAA10Y=0.0011))
    assert v.amount == pytest.approx(4e6 - 13_200 * annuity)


def test_a_floating_loan_barely_notices_the_overnight_rate():
    # Coupon and discount rate move together, so it stays at par
    assert of("company_loan", start_market(SOFR=0.01)).amount == pytest.approx(4e6)


def test_a_fixed_loan_falls_when_rates_rise():
    # 8% coupon, 3 years, required 9%: 160,000 x 2.53129 + 2m / 1.295029 = 1,949,374
    assert of("property_loan", start_market(DGS5=0.01)).amount == pytest.approx(1_949_374, abs=1)


@pytest.mark.parametrize("name", ["solar", "toll_road"])
def test_projects_start_at_two_million(name):
    assert of(name, start_market()).amount == pytest.approx(2_000_000, rel=5e-4)


def test_only_the_toll_road_gains_from_expected_inflation():
    before, after = start_market(), start_market(T10YIE=0.001)
    assert of("toll_road", after).amount > of("toll_road", before).amount
    assert of("solar", after).amount == of("solar", before).amount


def test_rupee_bond_in_dollars():
    # 100 rupees of 7% 10-year at 7.28%: annuity 6.93330 x 7 + 100 / 2.01919 = 98.0587 rupees
    assert of("india_bond", start_market()).amount == pytest.approx(98.0587 / 92.31, abs=1e-5)


def test_cash_flows_get_closer_as_time_passes():
    later = replace(start_market(), day=config.LIVE_START + timedelta(days=100))
    assert of("solar", later).amount > of("solar", start_market()).amount


# --- formulas ----------------------------------------------------------------------------


def test_black_scholes_matches_the_textbook():
    # Hull, "Options, Futures, and Other Derivatives": S 42, K 40, r 10%, vol 20%, 6 months
    call, _ = valuation.black_scholes(42, 40, 0.5, 0.10, 0.0, 0.20, call=True)
    put, _ = valuation.black_scholes(42, 40, 0.5, 0.10, 0.0, 0.20, call=False)
    assert round(call, 2) == 4.76
    assert round(put, 2) == 0.81


def test_put_call_parity():
    args = (7378.44, 7000, 0.5, 0.0434, 0.012, 0.18)
    call, call_delta = valuation.black_scholes(*args, call=True)
    put, put_delta = valuation.black_scholes(*args, call=False)
    forward = 7378.44 * math.exp(-0.012 * 0.5) - 7000 * math.exp(-0.0434 * 0.5)
    assert call - put == pytest.approx(forward)
    assert call_delta - put_delta == pytest.approx(math.exp(-0.012 * 0.5))


def test_an_expired_option_is_worth_its_payoff():
    assert valuation.black_scholes(6500, 7000, 0.0, 0.04, 0.0, 0.2, call=False) == (500.0, -1.0)
    assert valuation.black_scholes(7500, 7000, 0.0, 0.04, 0.0, 0.2, call=False) == (0.0, 0.0)


def test_put_gains_when_shares_fall_and_has_negative_exposure():
    before, after = of("sp500_put", start_market()), of("sp500_put", start_market(SP500=-369))
    assert after.amount > before.amount
    assert before.exposure < 0
    # More units of exposure than of value: that is the leverage the table must show
    assert abs(before.exposure) > 10 * before.amount


def test_gold_call_gains_with_gold():
    before = start_market()
    assert of("gold_call", moved(before, "GLD", 0.05)).amount > of("gold_call", before).amount


def test_swap_is_worth_the_rate_gap_times_the_annuity():
    # Market fixed rate 4.86% - 0.31% = 4.55%; we pay 3.87%. Gap 0.68% x 10m = 68,000 a year,
    # x 5-year annuity at 4.55% (4.38390) = 298,105
    assert of("rate_swap", start_market()).amount == pytest.approx(298_105, abs=5)
    assert of("rate_swap", start_market(DGS5=0.005)).amount > 298_105


def test_rupee_hedge_gains_when_the_rupee_weakens():
    start = of("rupee_hedge", start_market())
    assert start.amount == pytest.approx(200_000, rel=0.01)
    assert of("rupee_hedge", start_market(DEXINUS=1.0)).amount > start.amount
    assert start.exposure < 0


# --- working shown (P13) -------------------------------------------------------------------


@pytest.mark.parametrize("name", list(TERMS))
def test_every_value_shows_its_working(name):
    v = of(name, start_market())
    assert v.inputs and v.steps
    assert {i.kind for i in v.inputs} <= {"real", "assumed"}
    assert v.confidence in {"high", "medium", "low"}
    assert v.exposure_to


@pytest.mark.parametrize("day", [config.LIVE_EXPIRY + timedelta(days=1),
                                 config.LIVE_START - timedelta(days=1)])
@pytest.mark.parametrize("name", ["sp500_put", "rate_swap", "solar", "sp500"])
def test_terms_are_only_used_between_the_start_and_the_expiry(name, day):
    # After expiry the contracts have settled, and later loans would start paying out
    with pytest.raises(ValuationError, match="terms run from"):
        of(name, replace(start_market(), day=day))


@pytest.mark.parametrize("name", ["office", "solar", "property_loan"])
def test_a_rate_at_or_below_zero_is_refused(name):
    with pytest.raises(ValuationError, match="above zero"):
        of(name, start_market(DGS10=-0.20, DGS5=-0.20))


def test_a_split_leaves_the_value_unchanged():
    # 2-for-1: each share bought is now two, each at half the price
    market = start_market()
    after = replace(market, close=market.close | {"MSFT": 50.0}, splits={"MSFT": 2.0})
    assert of("microsoft", after).amount == 100.0
    assert "split" in " ".join(of("microsoft", after).steps)


def test_a_gold_split_leaves_the_call_unchanged():
    market = start_market()
    after = replace(market, close=market.close | {"GLD": 10.0}, splits={"GLD": 10.0})
    assert of("gold_call", after).amount == pytest.approx(of("gold_call", market).amount)


def test_a_missing_level_stops_the_valuation():
    market = start_market()
    levels = {k: x for k, x in market.levels.items() if k != "DGS10"}
    with pytest.raises(ValuationError, match="DGS10"):
        of("office", replace(market, levels=levels))


def test_a_missing_price_stops_the_valuation():
    market = start_market()
    with pytest.raises(ValuationError, match="SPY"):
        of("sp500", replace(market, close={}))


def test_a_dividend_is_put_back_into_the_holding():
    """A fund at 100 pays 2, so it closes at 98: one share is now worth 98 x (100 / 98) = 100."""
    terms, market = {"ticker": "SPY"}, start_market()
    before = value("market", terms, replace(market, close=market.close | {"SPY": 100.0}))
    after = value("market", terms, replace(market, close=market.close | {"SPY": 98.0},
                                           dividends={"SPY": 100 / 98}))
    assert (before.amount, after.amount) == (pytest.approx(100), pytest.approx(100))
    assert after.exposure == pytest.approx(100)
    paid = next(i for i in after.inputs if "ividends" in i.label)
    assert (paid.value, paid.unit, paid.kind) == (pytest.approx(100 / 98 - 1), "percent", "real")
    assert "2.04%" in after.steps[0] and len(before.inputs) == 1


def test_a_dividend_does_not_reach_a_contract_on_the_price():
    """The holder of an option does not receive the dividend."""
    market = start_market()
    paid = replace(market, dividends={"GLD": 1.02})
    assert of("gold_call", paid).amount == of("gold_call", market).amount
