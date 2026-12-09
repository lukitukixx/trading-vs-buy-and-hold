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
