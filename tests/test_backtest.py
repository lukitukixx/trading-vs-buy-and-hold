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
