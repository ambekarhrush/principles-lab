"""Seven valuation methods, each showing its working (P13, Step D1).

`value(method, terms, market)` returns the value of ONE unit of a holding (a share, a building,
a contract), with the inputs it used, the calculation in words, its exposure and a confidence
level. `plab.holdings` multiplies by units. Nothing here reads files or the network: the same
terms and market always give the same value, which is what lets Step D3 reprice under a shock.

Rates are decimals (0.0502 is 5.02%). Annual cash flows fall on anniversaries of the start date.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from plab import config


class ValuationError(ValueError):
    """An input is missing or cannot be right. A value is never guessed (P1)."""


@dataclass(frozen=True)
class Market:
    """Everything a valuation may look at, on one day."""

    day: date
    close: dict[str, float]  # ticker: latest close
    adjusted: dict[str, float]  # ticker: the same, adjusted for splits and dividends
    anchors: dict[date, dict[str, float]]  # adjusted closes on the start and report dates
    levels: dict[str, float]  # FRED series: level
    dates: dict[str, date] = field(default_factory=dict)  # the date of each price or level
    start_close: dict[str, float] = field(default_factory=dict)  # closes the units were set at
    splits: dict[str, float] = field(default_factory=dict)  # shares now per share held at start
    dividends: dict[str, float] = field(default_factory=dict)  # growth from those put back in
    notes: dict[str, str] = field(default_factory=dict)  # how a level was adjusted, if it was

    def price(self, ticker: str) -> float:
        """Today's value of one share held at the start: the close, times any split since."""
        return _get(self.close, ticker, "price") * self.splits.get(ticker, 1.0)

    def level(self, series: str) -> float:
        return _get(self.levels, series, "level")

    def since(self, ticker: str, anchor: date) -> float:
        """Total return of an index since an anchor date, as a ratio (1.0 = unchanged)."""
        now = _get(self.adjusted, ticker, "adjusted price")
        return now / _get(self.anchors.get(anchor, {}), ticker, f"price on {anchor}")

    def change(self, series: str) -> float:
        """How far a level has moved since the terms were set."""
        return self.level(series) - config.LIVE_LEVELS_AT_START[series]


def _get(table: dict, key: str, what: str) -> float:
    number = table.get(key)
    if number is None or not math.isfinite(number):
        raise ValuationError(f"no {what} for {key}")
    return float(number)


@dataclass(frozen=True)
class Input:
    label: str
    value: float
    unit: str  # money, percent, multiple, number
    kind: str  # real or assumed (P13)
    source: str = "our terms"
    as_of: date | None = None


@dataclass(frozen=True)
class Valuation:
    amount: float  # dollars for one unit
    exposure: float  # dollars of `exposure_to` held through one unit
    exposure_to: str
    inputs: tuple[Input, ...]
    steps: tuple[str, ...]
    method: str = ""
    confidence: str = ""


# --- small helpers ---------------------------------------------------------------------------


def _money(x: float) -> str:
    sign, x = ("−" if x < 0 else ""), abs(x)
    return f"{sign}${x / 1e6:,.2f}m" if x >= 1e6 else f"{sign}${x:,.2f}"


def _pct(x: float) -> str:
    text = f"{x:.2%}"
    return "0.00%" if text == "-0.00%" else text.replace("-", "−")


def _assumed(label: str, value: float, unit: str) -> Input:
    return Input(label, value, unit, "assumed")


def _level(market: Market, series: str) -> Input:
    unit = "number" if series in config.LIVE_NOT_PERCENT else "percent"
    return Input(config.LIVE_LEVEL_NAMES[series], market.level(series), unit, "real",
                 market.notes.get(series, f"FRED {series}"), market.dates.get(series))


def _index(market: Market, ticker: str, anchor: date) -> Input:
    return Input(f"{ticker} return since {anchor}", market.since(ticker, anchor) - 1, "percent",
                 "real", f"Tiingo {ticker}", market.dates.get(ticker, market.day))


def _positive(rate: float, what: str) -> float:
    if rate <= 0:
        raise ValuationError(f"{what} of {_pct(rate)} is not above zero, so there is no value")
    return rate


def _years_since_start(market: Market) -> float:
    return (market.day - config.LIVE_START).days / config.DAYS_PER_YEAR


def _years_to_expiry(market: Market) -> float:
    return max((config.LIVE_EXPIRY - market.day).days / config.DAYS_PER_YEAR, 0.0)


def present_value(payments: list[float], rate: float, elapsed: float) -> float:
    """Annual payments discounted to today. Payment n falls n years after the start date;
    none falls due while the terms are in use (see `value`)."""
    _positive(rate, "a discount rate")
    return sum(cash / (1 + rate) ** (n - elapsed)
               for n, cash in enumerate(payments, start=1) if n > elapsed)


# --- the methods --------------------------------------------------------------------------------


def _market_price(terms: dict, market: Market) -> Valuation:
    ticker = terms["ticker"]
    price, split = market.price(ticker), market.splits.get(ticker, 1.0)
    shown = Input(f"{ticker} close", market.close[ticker], "money", "real", f"Tiingo {ticker}",
                  market.dates.get(ticker, market.day))
    step = f"Latest close of {ticker}: ${market.close[ticker]:,.2f}"
    if split != 1:
        step += f" × {split:g} for the share split since the start"
    inputs, paid = (shown,), market.dividends.get(ticker, 1.0)
    if paid != 1:
        # Only the holder of the share receives them: an option on it is priced without.
        price *= paid
        inputs += (Input("Dividends since the start, put back in", paid - 1, "percent", "real",
                         f"Tiingo {ticker}", market.dates.get(ticker, market.day)),)
        step += f" × {paid:.6f}, for dividends of {_pct(paid - 1)} put back in since the start"
    return Valuation(price, price, ticker, inputs, (step,))


def _property(terms: dict, market: Market) -> Valuation:
    share = config.LIVE_RATE_PASS_THROUGH
    required = _positive(terms["required_yield"] + share * market.change("DGS10"),
                         "a required yield")
    amount = terms["income"] / required
    return Valuation(
        amount, amount, "Property",
        (_assumed("Yearly income", terms["income"], "money"),
         _assumed("Required yield at the start", terms["required_yield"], "percent"),
         _assumed("Share of a rate move that reaches it", share, "percent"),
         _level(market, "DGS10")),
        (f"Required yield: {_pct(terms['required_yield'])} + {share:g} × "
         f"{_pct(market.change('DGS10'))} change in the 10-year = {_pct(required)}",
         f"{_money(terms['income'])} ÷ {_pct(required)} = {_money(amount)}"),
    )


def _company(terms: dict, market: Market) -> Valuation:
    moved = market.since(terms["peer"], config.LIVE_START)
    multiple = terms["multiple"] * moved
    business = terms["profit"] * multiple * (1 - terms["discount"])
    equity = max(business - terms["debt"], 0.0)  # owners cannot lose more than their stake
    amount = equity * terms["stake"]
    return Valuation(
        amount, amount, "Private equity",
        (_assumed("Yearly profit (EBITDA)", terms["profit"], "money"),
         _assumed("Multiple at the start", terms["multiple"], "multiple"),
         _index(market, terms["peer"], config.LIVE_START),
         _assumed("Discount for being hard to sell", terms["discount"], "percent"),
         _assumed("Debt", terms["debt"], "money"),
         _assumed("Our stake", terms["stake"], "percent")),
        (f"Multiple: {terms['multiple']:g} × {moved:.3f} for the move in listed peers = "
         f"{multiple:.2f}",
         f"Business: {_money(terms['profit'])} × {multiple:.2f}, less "
         f"{terms['discount']:.0%} = {_money(business)}",
         f"Less {_money(terms['debt'])} of debt = {_money(equity)}",
         f"Our {terms['stake']:.1%} = {_money(amount)}"),
    )


def _adjusted(terms: dict, market: Market, base: float, label: str) -> tuple[float, tuple, str]:
    """A dated value moved by beta x the index since that date, never below zero."""
    moved = market.since(terms["index"], config.LIVE_REPORTED) - 1
    now = max(base * (1 + terms["beta"] * moved), 0.0)
    inputs = (_assumed(f"{label} on {config.LIVE_REPORTED}", base, "money"),
              _index(market, terms["index"], config.LIVE_REPORTED),
              _assumed("Moves with the index by", terms["beta"], "multiple"))
    step = (f"{_money(base)} × (1 + {terms['beta']:g} × {_pct(moved)}) = {_money(now)}")
    return now, inputs, step


def _round(terms: dict, market: Market) -> Valuation:
    company, inputs, step = _adjusted(terms, market, terms["round_value"], "Value at last round")
    amount = company * terms["stake"]
    return Valuation(amount, amount, "Private equity",
                     (*inputs, _assumed("Our stake", terms["stake"], "percent")),
                     (step, f"Our {terms['stake']:.1%} = {_money(amount)}"))


def _fund(terms: dict, market: Market) -> Valuation:
    amount, inputs, step = _adjusted(terms, market, terms["reported"], "Reported value")
    return Valuation(amount, amount, "Private equity", inputs, (step,))


def _cash_flows(terms: dict, market: Market) -> Valuation:
    return {"rupee_bond": _rupee_bond, "floating_loan": _floating_loan,
            "fixed_loan": _fixed_loan, "project": _project}[terms["kind"]](terms, market)


def _bullet(face: float, coupon: float, years: int) -> list[float]:
    return [face * coupon] * (years - 1) + [face * (1 + coupon)]


def _rupee_bond(terms: dict, market: Market) -> Valuation:
    """One unit is 100 rupees of face value, in dollars."""
    required, rupees_per_dollar = market.level("INDIRLTLT01STM"), market.level("DEXINUS")
    rupees = present_value(_bullet(100.0, terms["coupon"], terms["years"]), required,
                           _years_since_start(market))
    amount = rupees / rupees_per_dollar
    return Valuation(
        amount, amount, "Indian rates and the rupee",
        (_assumed("Coupon", terms["coupon"], "percent"),
         _assumed("Years at the start", terms["years"], "number"),
         _level(market, "INDIRLTLT01STM"), _level(market, "DEXINUS")),
        (f"{terms['coupon']:.1%} coupons and 100 rupees at the end, discounted at "
         f"{_pct(required)} = {rupees:.2f} rupees",
         f"÷ {rupees_per_dollar:.2f} rupees per dollar = ${amount:.4f}"),
    )


def _floating_loan(terms: dict, market: Market) -> Valuation:
    base = market.level("SOFR")
    required = terms["spread"] + terms["credit_beta"] * market.change("BAA10Y")
    amount = present_value(_bullet(terms["face"], base + terms["spread"], terms["years"]),
                           base + required, _years_since_start(market))
    return Valuation(
        amount, amount, "Private credit",
        (_assumed("Loan amount", terms["face"], "money"),
         _assumed("Spread it pays over SOFR", terms["spread"], "percent"),
         _assumed("Years at the start", terms["years"], "number"),
         _assumed("Moves with corporate spreads by", terms["credit_beta"], "multiple"),
         _level(market, "SOFR"), _level(market, "BAA10Y")),
        (f"Required spread: {_pct(terms['spread'])} + {terms['credit_beta']:g} × "
         f"{_pct(market.change('BAA10Y'))} change in corporate spreads = {_pct(required)}",
         f"Pays {_pct(base)} + {_pct(terms['spread'])}; lenders require {_pct(base)} + "
         f"{_pct(required)}",
         f"Payments discounted at {_pct(base + required)} = {_money(amount)}"),
    )


def _fixed_loan(terms: dict, market: Market) -> Valuation:
    # Priced at par at the start, so its required spread is the coupon less that day's yield.
    spread = terms["coupon"] - config.LIVE_LEVELS_AT_START["DGS5"]
    required = market.level("DGS5") + spread + terms["credit_beta"] * market.change("BAA10Y")
    amount = present_value(_bullet(terms["face"], terms["coupon"], terms["years"]), required,
                           _years_since_start(market))
    return Valuation(
        amount, amount, "Private credit",
        (_assumed("Loan amount", terms["face"], "money"),
         _assumed("Fixed coupon", terms["coupon"], "percent"),
         _assumed("Years at the start", terms["years"], "number"),
         _assumed("Moves with corporate spreads by", terms["credit_beta"], "multiple"),
         _level(market, "DGS5"), _level(market, "BAA10Y")),
        (f"Required return: 5-year yield {_pct(market.level('DGS5'))} + {_pct(spread)} + "
         f"{terms['credit_beta']:g} × {_pct(market.change('BAA10Y'))} change in corporate "
         f"spreads = {_pct(required)}",
         f"The loan pays {_pct(terms['coupon'])}",
         f"Payments discounted at {_pct(required)} = {_money(amount)}"),
    )


def _project(terms: dict, market: Market) -> Valuation:
    share = config.LIVE_RATE_PASS_THROUGH
    rate = terms["discount_rate"] + share * market.change("DGS10")
    growth = terms["growth"]
    inputs = [_assumed("First yearly payment", terms["payment"], "money"),
              _assumed("Years at the start", terms["years"], "number"),
              _assumed("Discount rate at the start", terms["discount_rate"], "percent"),
              _assumed("Share of a rate move that reaches it", share, "percent"),
              _level(market, "DGS10")]
    if terms["inflation_linked"]:
        growth += market.change("T10YIE")
        inputs += [_assumed("Growth at the start", terms["growth"], "percent"),
                   _level(market, "T10YIE")]
    payments = [terms["payment"] * (1 + growth) ** n for n in range(terms["years"])]
    amount = present_value(payments, rate, _years_since_start(market))
    growing = f", growing {_pct(growth)} a year" if growth else ""
    return Valuation(
        amount, amount, "Infrastructure", tuple(inputs),
        (f"{_money(terms['payment'])} a year{growing}, for {terms['years']} years",
         f"Discount rate: {_pct(terms['discount_rate'])} + {share:g} × "
         f"{_pct(market.change('DGS10'))} change in the 10-year = {_pct(rate)}",
         f"Payments discounted at {_pct(rate)} = {_money(amount)}"),
    )


def black_scholes(spot: float, strike: float, years: float, rate: float, income: float,
                  vol: float, call: bool) -> tuple[float, float]:
    """Price and delta of a European option. At expiry, its payoff."""
    sign = 1 if call else -1
    if years <= 0:
        payoff = max(sign * (spot - strike), 0.0)
        return payoff, float(sign) if payoff > 0 else 0.0
    if vol <= 0 or spot <= 0:
        raise ValuationError("an option needs a positive price and volatility")
    spread = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - income + vol**2 / 2) * years) / spread
    n1, n2 = _normal(sign * d1), _normal(sign * (d1 - spread))
    held, owed = spot * math.exp(-income * years), strike * math.exp(-rate * years)
    return sign * (held * n1 - owed * n2), sign * math.exp(-income * years) * n1


def _normal(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _formula(terms: dict, market: Market) -> Valuation:
    return {"put": _index_put, "gold_call": _gold_call, "pay_fixed_swap": _swap,
            "rupee_forward": _rupee_forward}[terms["kind"]](terms, market)


def _option_steps(name: str, spot: float, strike: float, years: float, vol: float,
                  amount: float, delta: float) -> tuple[str, ...]:
    return (f"{name} at {spot:,.2f}, strike {strike:,.2f}, {years:.2f} years left, "
            f"volatility {_pct(vol)}",
            f"Black–Scholes = ${amount:,.2f} per unit",
            f"Moves {delta:+.2f}".replace("-", "−") + f" for each 1.00 move in {name}")


def _index_put(terms: dict, market: Market) -> Valuation:
    spot, years = market.level("SP500"), _years_to_expiry(market)
    vol = market.level("VIXCLS") + terms["vol_premium"]
    amount, delta = black_scholes(spot, terms["strike"], years, market.level("DTB3"),
                                  terms["dividend_yield"], vol, call=False)
    return Valuation(
        amount, delta * spot, "S&P 500",
        (_level(market, "SP500"), _assumed("Strike", terms["strike"], "number"),
         _assumed("Years to expiry", years, "number"), _level(market, "VIXCLS"),
         _assumed("Extra volatility for a protective put", terms["vol_premium"], "percent"),
         _assumed("Dividend yield", terms["dividend_yield"], "percent"), _level(market, "DTB3")),
        _option_steps("the S&P 500", spot, terms["strike"], years, vol, amount, delta),
    )


def _gold_call(terms: dict, market: Market) -> Valuation:
    spot, years, vol = market.price("GLD"), _years_to_expiry(market), market.level("GVZCLS")
    strike = terms["strike_ratio"] * _get(market.start_close, "GLD", "price at the start")
    amount, delta = black_scholes(spot, strike, years, market.level("DTB3"), 0.0, vol, call=True)
    shown = Input("GLD close", spot, "money", "real", "Tiingo GLD",
                  market.dates.get("GLD", market.day))
    return Valuation(
        amount, delta * spot, "Gold",
        (shown, _assumed("Strike", strike, "money"), _assumed("Years to expiry", years, "number"),
         _level(market, "GVZCLS"), _level(market, "DTB3")),
        _option_steps("GLD", spot, strike, years, vol, amount, delta),
    )


def _swap(terms: dict, market: Market) -> Valuation:
    """Pay fixed, receive floating: worth the gap between today's fixed rate and ours."""
    today = market.level("DGS5") + terms["swap_spread"]
    annuity = present_value([1.0] * terms["years"], today, _years_since_start(market))
    amount = terms["notional"] * (today - terms["fixed"]) * annuity
    return Valuation(
        amount, -terms["notional"], "5-year fixed-rate bonds",
        (_assumed("Notional", terms["notional"], "money"),
         _assumed("Fixed rate we pay", terms["fixed"], "percent"),
         _assumed("Swap rate less Treasury yield", terms["swap_spread"], "percent"),
         _level(market, "DGS5")),
        (f"Market fixed rate {_pct(today)} − our {_pct(terms['fixed'])} = "
         f"{_pct(today - terms['fixed'])} a year",
         f"× {_money(terms['notional'])} × {annuity:.3f} (value of $1 a year) = {_money(amount)}"),
    )


def _rupee_forward(terms: dict, market: Market) -> Valuation:
    """Sell rupees at a fixed rate: gains when a dollar buys more rupees."""
    spot, dollar, years = market.level("DEXINUS"), market.level("DTB3"), _years_to_expiry(market)
    forward = spot * math.exp((terms["rupee_rate"] - dollar) * years)
    amount = (terms["notional"] * (1 - terms["strike"] / forward)) * math.exp(-dollar * years)
    return Valuation(
        amount, -terms["notional"], "Rupee",
        (_assumed("Amount hedged", terms["notional"], "money"),
         _assumed("Agreed rupees per dollar", terms["strike"], "number"),
         _assumed("Rupee interest rate", terms["rupee_rate"], "percent"),
         _assumed("Years to expiry", years, "number"),
         _level(market, "DEXINUS"), _level(market, "DTB3")),
        (f"Fair rate for the same date: {forward:.2f} rupees per dollar",
         f"{_money(terms['notional'])} × (1 − {terms['strike']:.2f} ÷ {forward:.2f}), "
         f"discounted = {_money(amount)}"),
    )


METHODS: dict[str, Callable[[dict, Market], Valuation]] = {
    "market": _market_price, "property": _property, "company": _company, "round": _round,
    "fund": _fund, "cash_flows": _cash_flows, "formula": _formula,
}


def value(method: str, terms: dict, market: Market) -> Valuation:
    """The value of one unit, with its working. The approved terms hold from the start date to
    the expiry of the contracts; outside it a contract has settled or a loan has paid out, so
    the terms need setting again rather than a number that ignores the cash."""
    if not config.LIVE_START <= market.day <= config.LIVE_EXPIRY:
        raise ValuationError(f"the approved terms run from {config.LIVE_START} to "
                             f"{config.LIVE_EXPIRY}, not {market.day}; set new ones")
    result = METHODS[method](terms, market)
    if not math.isfinite(result.amount):
        raise ValuationError(f"{method} gave no finite value")
    name, confidence = config.LIVE_METHODS[method]
    return Valuation(result.amount, result.exposure, result.exposure_to, result.inputs,
                     result.steps, name, confidence)
