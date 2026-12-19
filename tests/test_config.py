"""Step 0 tests: the configuration must be internally consistent with PRINCIPLES.md."""

from datetime import date

import pytest

from plab import config


def test_every_environment_has_a_basket():
    assert set(config.ENVIRONMENT_MAP) == set(config.ENVIRONMENTS)


@pytest.mark.parametrize("env", config.ENVIRONMENTS)
def test_each_basket_has_at_least_two_assets(env):
    # One asset per environment would make that environment's risk a single bet.
    assert len(config.ENVIRONMENT_MAP[env]) >= 2


def test_every_basket_asset_is_in_the_universe():
    for env, assets in config.ENVIRONMENT_MAP.items():
        for ticker in assets:
            assert ticker in config.UNIVERSE, f"{ticker} in {env} is not in UNIVERSE"


def test_every_non_cash_asset_belongs_to_an_environment():
    for ticker in config.UNIVERSE:
        if ticker == config.CASH_ASSET:
            continue
        assert config.environments_for(ticker), f"{ticker} has no environment"


def test_cash_is_not_in_any_basket():
    assert config.environments_for(config.CASH_ASSET) == ()


def test_no_duplicates_within_a_basket():
    for assets in config.ENVIRONMENT_MAP.values():
        assert len(assets) == len(set(assets))


def test_assets_in_at_most_two_baskets():
    # P4 splits an asset equally between baskets; more than two makes that split unclear.
    for ticker in config.UNIVERSE:
        assert len(config.environments_for(ticker)) <= 2


def test_risk_parameters_are_sane():
    assert 0 < config.VOL_TARGET < 0.30
    assert 1.0 <= config.MAX_GROSS_LEVERAGE <= 3.0
    assert 0 < config.EWMA_LAMBDA < 1
    assert config.COVARIANCE_WINDOW_DAYS >= config.TRADING_DAYS_PER_YEAR


def test_benchmark_weights_sum_to_one():
    total = sum(config.BENCHMARK_WEIGHTS.values())
    assert abs(total - 1.0) < config.WEIGHT_SUM_TOLERANCE


def test_stress_periods_are_after_backtest_start_and_ordered():
    for start, end in config.STRESS_PERIODS.values():
        assert start >= config.BACKTEST_START
        assert start < end <= date.today()


def test_principles_document_mentions_every_universe_asset():
    from pathlib import Path

    text = (Path(__file__).parents[1] / "PRINCIPLES.md").read_text()
    for ticker in config.UNIVERSE:
        if ticker == config.CASH_ASSET:
            continue
        assert ticker in text, f"{ticker} missing from PRINCIPLES.md"
