import json
from pathlib import Path

import pandas as pd
import pytest

import backtest as bt
import site_data as sd

STRATEGIES = ["Buy and hold", "Crossover 50/200", "Crossover 50/150 (tuned)"]


def _wide_frame():
    """Thu 2 Jan – Tue 7 Jan 2020: SPY and ^IRX trade on weekdays, Bitcoin every day."""
    days = pd.date_range("2020-01-02", "2020-01-07", freq="D", name="Date")
    weekdays = days[days.day_of_week < 5]
    frame = pd.DataFrame(index=days)
    frame["SPY"] = pd.Series([100.0, 101.0, 102.0, 103.0], index=weekdays)
    frame["BTC-USD"] = [7000.0, 7100.0, 7200.0, 7300.0, 7400.0, 7500.0]
    frame["^IRX"] = pd.Series([5.0, 5.0, 4.0, 4.0], index=weekdays)
    return frame


def _test_table():
    """A small out-of-sample table shaped like the notebook's `test`."""
    index = pd.MultiIndex.from_product([STRATEGIES, ["SPY", "GLD"]], names=["Strategy", "Asset"])
    return pd.DataFrame(
        {"CAGR": [0.10, 0.20, 0.08, 0.25, 0.09, 0.22], "Sharpe": [0.9, 1.5, 0.7, 1.3, 0.6, 1.4]},
        index=index,
    )


def test_cash_spells_run_from_the_sell_close_to_the_last_cash_day():
    days = pd.date_range("2024-01-01", periods=7, freq="D")
    result = pd.DataFrame({"position": [0, 1, 1, 0, 0, 1, 0.0]}, index=days)
    assert sd.cash_spells(result) == [
        ["2024-01-01", "2024-01-01"],
        ["2024-01-03", "2024-01-05"],
        ["2024-01-06", "2024-01-07"],
    ]


def test_growth_fills_days_an_asset_does_not_trade_with_its_last_value():
    g = sd.growth(_wide_frame(), start="2020-01-02", end="2020-01-07", tickers=["SPY", "BTC-USD"])
    assert len(g["dates"]) == 6  # Bitcoin's calendar, which includes the weekend
    friday, saturday = g["dates"].index("2020-01-03"), g["dates"].index("2020-01-04")
    assert g["series"]["SPY"][saturday] == g["series"]["SPY"][friday]
    assert g["series"]["BTC-USD"][saturday] != g["series"]["BTC-USD"][friday]


def test_every_growth_series_starts_at_one():
    g = sd.growth(_wide_frame(), start="2020-01-02", end="2020-01-07", tickers=["SPY", "BTC-USD"])
    assert [series[0] for series in g["series"].values()] == [1.0, 1.0]


def test_strategy_curves_follow_run_asset():
    prices = bt.load_prices()
    curves = sd.strategy_curves(prices, tickers=["SPY"])["SPY"]
    results = bt.run_asset(prices, "SPY", bt.HEADLINE_FEE, bt.EVAL_START, bt.EVAL_END)
    assert curves["crossover"][-1] == sd.round_sig(results["Crossover"]["equity"].iloc[-1])
    assert curves["buy_and_hold"][-1] == sd.round_sig(results["Buy and hold"]["equity"].iloc[-1])
    assert len(curves["dates"]) == len(curves["crossover"]) == len(curves["buy_and_hold"])
    assert curves["dates"] == sorted(curves["dates"])


def test_fee_levels_match_the_results_table():
    results = bt.results_table(bt.load_prices(), tickers=["SPY"])
    levels = sd.fee_levels(results)
    assert levels["fees"] == list(bt.FEES)
    for row in levels["rows"]:
        expected = results.loc[(row["asset"], row["fee"], row["strategy"])]
        assert row["cagr"] == pytest.approx(expected["CAGR"], abs=1e-6)
        assert row["sharpe"] == pytest.approx(expected["Sharpe"], abs=1e-6)
        assert row["max_drawdown"] == pytest.approx(expected["Max drawdown"], abs=1e-6)
        assert row["trades"] == expected["Trades"]
    gaps = [
        (results.loc[("SPY", fee, "Crossover"), "CAGR"] - results.loc[("SPY", fee, "Buy and hold"), "CAGR"]) * 100
        for fee in bt.FEES
    ]
    assert levels["gap_pp"]["SPY"] == pytest.approx(gaps, abs=1e-6)


def test_out_of_sample_keeps_the_table_order():
    oos = sd.out_of_sample(_test_table())
    assert oos["strategies"] == STRATEGIES
    assert oos["rows"][0] == {"asset": "SPY", "strategy": "Buy and hold", "cagr": 0.10, "sharpe": 0.9}
    assert len(oos["rows"]) == 6


def test_built_data_is_strict_json():
    prices = bt.load_prices()
    results = bt.results_table(prices, tickers=["SPY"])
    data = sd.build(prices, results, _test_table())
    assert set(data) == {"meta", "growth", "strategies", "fees", "out_of_sample"}
    assert data["meta"]["assets"] == {"SPY": "S&P 500"}
    json.dumps(data, allow_nan=False)  # raises if any value is NaN or infinite


def test_committed_data_matches_the_snapshot():
    data = json.loads(Path("docs/data.json").read_text())
    expected = bt.results_table(bt.load_prices(), fees=[bt.HEADLINE_FEE], tickers=["SPY"])
    rows = [r for r in data["fees"]["rows"] if r["asset"] == "SPY" and r["fee"] == bt.HEADLINE_FEE]
    assert len(rows) == 2
    for row in rows:
        assert row["cagr"] == pytest.approx(expected.loc[("SPY", bt.HEADLINE_FEE, row["strategy"]), "CAGR"], abs=1e-6)
        assert row["sharpe"] == pytest.approx(expected.loc[("SPY", bt.HEADLINE_FEE, row["strategy"]), "Sharpe"], abs=1e-6)
