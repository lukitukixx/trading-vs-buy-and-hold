import numpy as np
import pandas as pd
import pytest

import backtest as bt


def _wide_frame():
    """Thu 2 Jan – Tue 7 Jan 2020: SPY and ^IRX trade on weekdays, Bitcoin every day."""
    days = pd.date_range("2020-01-02", "2020-01-07", freq="D", name="Date")
    weekdays = days[days.day_of_week < 5]
    frame = pd.DataFrame(index=days)
    frame["SPY"] = pd.Series([100.0, 101.0, 102.0, 103.0], index=weekdays)
    frame["BTC-USD"] = [7000.0, 7100.0, 7200.0, 7300.0, 7400.0, 7500.0]
    frame["^IRX"] = pd.Series([5.0, 5.0, 4.0, 4.0], index=weekdays)
    return frame


def test_asset_prices_uses_each_assets_own_calendar():
    frame = _wide_frame()
    assert list(bt.asset_prices(frame, "SPY").index.day_of_week) == [3, 4, 0, 1]
    assert len(bt.asset_prices(frame, "BTC-USD")) == 6


def test_risk_free_rate_accrues_calendar_days_at_the_previous_yield():
    frame = _wide_frame()
    spy_rf = bt.risk_free_rate(frame, bt.asset_prices(frame, "SPY").index)
    assert spy_rf.iloc[0] == 0.0
    assert spy_rf.loc["2020-01-06"] == pytest.approx(0.05 * 3 / 365)  # Fri -> Mon
    assert spy_rf.loc["2020-01-07"] == pytest.approx(0.04 * 1 / 365)
    btc_rf = bt.risk_free_rate(frame, bt.asset_prices(frame, "BTC-USD").index)
    assert btc_rf.loc["2020-01-05"] == pytest.approx(0.05 / 365)  # Sunday uses Friday's yield
    assert btc_rf.loc["2020-01-06"] == pytest.approx(0.05 / 365)


def test_save_and_load_prices_round_trip(tmp_path):
    frame = _wide_frame()
    bt.save_prices(frame, tmp_path / "prices.csv")
    pd.testing.assert_frame_equal(bt.load_prices(tmp_path / "prices.csv"), frame, check_freq=False)


def test_check_prices_accepts_complete_data():
    bt.check_prices(_wide_frame(), ["SPY", "BTC-USD", "^IRX"], "2020-01-02", "2020-01-07")


def test_check_prices_names_an_empty_column():
    frame = _wide_frame()
    frame["QQQ"] = np.nan
    with pytest.raises(ValueError, match="QQQ"):
        bt.check_prices(frame, ["SPY", "QQQ"], "2020-01-02", "2020-01-07")


def test_check_prices_names_a_missing_column():
    with pytest.raises(ValueError, match="GLD"):
        bt.check_prices(_wide_frame(), ["SPY", "GLD"], "2020-01-02", "2020-01-07")


def test_check_prices_names_a_column_that_starts_late():
    days = pd.bdate_range("2020-01-01", "2020-03-31", name="Date")
    frame = pd.DataFrame({"SPY": 100.0, "URTH": 50.0}, index=days)
    frame.loc[:"2020-02-15", "URTH"] = np.nan
    with pytest.raises(ValueError, match="URTH"):
        bt.check_prices(frame, ["SPY", "URTH"], "2020-01-01", "2020-03-31")


def test_check_prices_names_a_column_with_a_gap():
    days = pd.bdate_range("2020-01-01", "2020-03-31", name="Date")
    frame = pd.DataFrame({"SPY": 100.0}, index=days)
    frame.loc["2020-02-01":"2020-02-20", "SPY"] = np.nan
    with pytest.raises(ValueError, match="SPY"):
        bt.check_prices(frame, ["SPY"], "2020-01-01", "2020-03-31")


def test_periods_per_year():
    assert bt.periods_per_year("BTC-USD") == 365
    assert bt.periods_per_year("SPY") == 252


def test_cagr_uses_calendar_time():
    equity = pd.Series([1.0, 1.21], index=pd.to_datetime(["2020-01-01", "2022-01-01"]))
    assert bt.cagr(equity) == pytest.approx(1.21 ** (365.25 / 731) - 1)


def test_annual_volatility():
    returns = pd.Series([0.02, 0.0, -0.02, 0.0])
    assert bt.annual_volatility(returns, 252) == pytest.approx(0.259230, rel=1e-5)


def test_max_drawdown_is_the_worst_fall_from_a_peak():
    assert bt.max_drawdown(pd.Series([1.0, 2.0, 1.0, 1.5, 0.9, 3.0])) == pytest.approx(-0.55)


def test_drawdown_is_the_fall_from_the_running_peak():
    curve = bt.drawdown(pd.Series([1.0, 2.0, 1.0, 1.5, 0.9, 3.0]))
    assert list(curve) == pytest.approx([0.0, 0.0, -0.5, -0.25, -0.55, 0.0])


def test_sharpe_ratio_uses_excess_returns():
    returns = pd.Series([0.02, 0.04])
    rf = pd.Series([0.01, 0.01])
    assert bt.sharpe_ratio(returns, rf, 252) == pytest.approx(22.4499, rel=1e-4)


def test_sharpe_ratio_is_zero_when_excess_returns_have_no_risk():
    returns = pd.Series([0.001, 0.001, 0.001])
    assert bt.sharpe_ratio(returns, returns, 252) == 0.0


def test_correlation_matrix_uses_common_trading_days():
    corr = bt.correlation_matrix(_wide_frame(), ["SPY", "BTC-USD"], "2020-01-02", "2020-01-07")
    spy_r = [101 / 100 - 1, 102 / 101 - 1, 103 / 102 - 1]
    btc_r = [7100 / 7000 - 1, 7400 / 7100 - 1, 7500 / 7400 - 1]  # Monday's return spans the weekend
    assert list(corr.columns) == ["SPY", "BTC-USD"]
    assert corr.loc["SPY", "BTC-USD"] == pytest.approx(np.corrcoef(spy_r, btc_r)[0, 1])


def _days(n, start="2020-01-01"):
    return pd.date_range(start, periods=n, freq="D")


def test_crossover_signal_is_one_when_the_short_average_is_above_the_long():
    price = pd.Series([1, 1, 1, 1, 5, 5], dtype=float)
    assert list(bt.crossover_signal(price, short=2, long=4)) == [0, 0, 0, 0, 1, 1]


def test_crossover_signal_is_out_until_the_long_average_exists():
    price = pd.Series([1.0, 2.0, 3.0])
    assert list(bt.crossover_signal(price, short=2, long=4)) == [0, 0, 0]


def test_moving_averages_are_trailing_means():
    price = pd.Series([1, 1, 1, 1, 5, 5], dtype=float)
    short_average, long_average = bt.moving_averages(price, short=2, long=4)
    nan = float("nan")
    assert list(short_average) == pytest.approx([nan, 1, 1, 1, 3, 5], nan_ok=True)
    assert list(long_average) == pytest.approx([nan, nan, nan, 1, 2, 3], nan_ok=True)


def test_position_trades_the_day_after_the_signal():
    assert list(bt.position_from_signal(pd.Series([0, 1, 1, 0, 0]))) == [0, 0, 0, 1, 1]


def test_changing_future_prices_never_changes_past_positions():
    rng = np.random.default_rng(0)
    price = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, 300)))
    t = 250
    changed = price.copy()
    changed.iloc[t:] *= 1.5
    before = bt.position_from_signal(bt.crossover_signal(price, 20, 100))
    after = bt.position_from_signal(bt.crossover_signal(changed, 20, 100))
    pd.testing.assert_series_equal(before.iloc[: t + 2], after.iloc[: t + 2])


def test_fees_are_charged_on_every_trade():
    idx = _days(5)
    price = pd.Series(100.0, index=idx)
    position = pd.Series([0, 1, 0, 1, 1], index=idx, dtype=float)
    result = bt.backtest(price, position, pd.Series(0.0, index=idx), 0.01, "2020-01-01", "2020-01-05")
    assert list(result["trade"]) == [0, 1, 1, 1, 0]
    assert result["equity"].iloc[-1] == pytest.approx(0.99**3)


def test_buy_and_hold_pays_one_entry_fee_and_follows_the_price():
    idx = _days(4)
    price = pd.Series([100.0, 110.0, 99.0, 120.0], index=idx)
    rf = pd.Series(0.0001, index=idx)
    result = bt.backtest(price, bt.buy_and_hold_position(price), rf, 0.001, "2020-01-01", "2020-01-04")
    assert result["trade"].sum() == 1
    assert result["equity"].iloc[-1] == pytest.approx(0.999 * 120 / 100)


def test_cash_earns_the_risk_free_rate():
    idx = _days(4)
    price = pd.Series([100.0, 50.0, 200.0, 10.0], index=idx)
    rf = pd.Series(0.001, index=idx)
    result = bt.backtest(price, pd.Series(0.0, index=idx), rf, 0.01, "2020-01-01", "2020-01-04")
    assert result["equity"].iloc[-1] == pytest.approx(1.001**3)


def test_days_before_start_do_not_count():
    idx = _days(6)
    price = pd.Series([100.0, 200.0, 100.0, 100.0, 110.0, 121.0], index=idx)
    zero = pd.Series(0.0, index=idx)
    result = bt.backtest(price, bt.buy_and_hold_position(price), zero, 0.0, "2020-01-04", "2020-01-06")
    assert list(result.index.day) == [4, 5, 6]
    assert result["equity"].iloc[-1] == pytest.approx(1.21)


def test_window_starts_on_the_first_trading_day_after_a_weekend_start():
    idx = pd.bdate_range("2022-12-28", "2023-01-06")
    price = pd.Series(np.arange(100.0, 100.0 + len(idx)), index=idx)
    zero = pd.Series(0.0, index=idx)
    result = bt.backtest(price, bt.buy_and_hold_position(price), zero, 0.0, "2023-01-01", "2023-01-06")
    assert result.index[0] == pd.Timestamp("2023-01-02")
    assert result["equity"].iloc[0] == 1.0
    assert result["equity"].iloc[-1] == pytest.approx(price.loc["2023-01-06"] / price.loc["2023-01-02"])


def test_summarize_counts_trades_and_time_in_market():
    idx = _days(5)
    price = pd.Series(100.0, index=idx)
    position = pd.Series([0, 1, 1, 0, 0], index=idx, dtype=float)
    result = bt.backtest(price, position, pd.Series(0.0, index=idx), 0.0, "2020-01-01", "2020-01-05")
    stats = bt.summarize(result, periods=365)
    assert set(stats) == {"CAGR", "Volatility", "Max drawdown", "Sharpe", "Trades", "Time in market"}
    assert stats["Trades"] == 2
    assert stats["Time in market"] == pytest.approx(0.5)


def test_backtest_rejects_a_risk_free_rate_with_missing_days():
    idx = _days(5)
    price = pd.Series([100.0, 101.0, 110.0, 111.0, 112.0], index=idx)
    rf = pd.Series(0.0001, index=idx).drop(idx[2])
    with pytest.raises(ValueError, match="rf"):
        bt.backtest(price, bt.buy_and_hold_position(price), rf, 0.001, "2020-01-01", "2020-01-05")


def test_backtest_rejects_a_position_with_missing_days():
    idx = _days(5)
    price = pd.Series([100.0, 101.0, 110.0, 111.0, 112.0], index=idx)
    position = pd.Series([0, 1, 1, 0, 0], index=idx, dtype=float).drop(idx[3])
    rf = pd.Series(0.0, index=idx)
    with pytest.raises(ValueError, match="position"):
        bt.backtest(price, position, rf, 0.001, "2020-01-01", "2020-01-05")


def _synthetic_prices():
    days = pd.date_range("2019-01-01", "2022-06-30", freq="D", name="Date")
    rng = np.random.default_rng(1)
    frame = pd.DataFrame(index=days)
    frame["SPY"] = 100 * np.cumprod(1 + rng.normal(0.0005, 0.01, len(days)))
    frame["BTC-USD"] = 100 * np.cumprod(1 + rng.normal(0.001, 0.03, len(days)))
    frame["^IRX"] = 2.0
    return frame


WINDOW = dict(start="2021-01-01", end="2021-12-31", tickers=["SPY", "BTC-USD"])


def test_results_table_has_one_row_per_asset_fee_and_strategy():
    table = bt.results_table(_synthetic_prices(), fees=(0.0, 0.01), **WINDOW)
    assert len(table) == 2 * 2 * 2
    assert table.index.names == ["Asset", "Fee", "Strategy"]


def test_higher_fees_never_help_the_crossover():
    table = bt.results_table(_synthetic_prices(), fees=(0.0, 0.001, 0.01), **WINDOW)
    cagr = table.xs("Crossover", level="Strategy")["CAGR"]
    for ticker in ["SPY", "BTC-USD"]:
        assert cagr.xs(ticker, level="Asset").is_monotonic_decreasing


def test_buy_and_hold_does_not_depend_on_the_crossover_windows():
    prices = _synthetic_prices()
    a = bt.results_table(prices, fees=(0.001,), short=20, long=100, **WINDOW)
    b = bt.results_table(prices, fees=(0.001,), short=50, long=200, **WINDOW)
    pd.testing.assert_frame_equal(a.xs("Buy and hold", level="Strategy"), b.xs("Buy and hold", level="Strategy"))


def test_asset_metrics_is_buy_and_hold_without_fees():
    prices = _synthetic_prices()
    metrics = bt.asset_metrics(prices, **WINDOW)
    table = bt.results_table(prices, fees=(0.0,), **WINDOW).xs(("Buy and hold", 0.0), level=("Strategy", "Fee"))
    pd.testing.assert_frame_equal(metrics, table[["CAGR", "Volatility", "Max drawdown", "Sharpe"]], check_names=False)


def test_grid_search_tries_only_short_below_long_and_ranks_by_mean_sharpe():
    grid = bt.grid_search(_synthetic_prices(), **WINDOW)
    assert len(grid) == 11
    assert all(short < long for short, long in grid.index)
    assert grid["Mean Sharpe"].is_monotonic_decreasing
    assert grid["Mean Sharpe"].iloc[0] == pytest.approx(grid[["SPY", "BTC-USD"]].iloc[0].mean())


def test_grid_search_ignores_prices_after_the_training_period():
    prices = _synthetic_prices()
    changed = prices.copy()
    changed.loc["2022-01-01":, ["SPY", "BTC-USD"]] *= 2
    pd.testing.assert_frame_equal(bt.grid_search(prices, **WINDOW), bt.grid_search(changed, **WINDOW))
