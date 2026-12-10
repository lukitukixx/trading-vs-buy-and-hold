"""Data for the interactive results page (docs/index.html).

The page only draws. Every number it shows is computed here, with the same
functions the notebook uses, and saved in one JSON file, docs/data.json:

    meta           asset names, the evaluation window and the headline fee
    growth         growth of $1 (buy and hold, no fee), all assets on one calendar
    strategies     per asset: the crossover and buy and hold at the headline fee,
                   plus the spells the crossover spent in cash
    fees           summary statistics at every fee level, and the return gap
    out_of_sample  test-period return and Sharpe ratio of each strategy

Dates are ISO strings ("2016-12-01"). Returns and drawdowns are fractions
(0.146 means 14.6%), except `gap_pp`, which is in percentage points.
"""

import json
from pathlib import Path

import pandas as pd

import backtest as bt

DATA_PATH = Path("docs/data.json")

# results_table column -> key used in the JSON file
STAT_KEYS = {
    "CAGR": "cagr",
    "Sharpe": "sharpe",
    "Max drawdown": "max_drawdown",
    "Trades": "trades",
    "Time in market": "time_in_market",
}


def round_sig(x: float, digits: int = 4) -> float:
    """Round to `digits` significant figures: 78.93456 -> 78.93, 1.234567 -> 1.235.

    Equity values only need to be readable on a chart, and shorter numbers keep
    the file small.
    """
    return float(f"{x:.{digits}g}")


def _iso(dates: pd.DatetimeIndex) -> list[str]:
    return [day.strftime("%Y-%m-%d") for day in dates]


def cash_spells(result: pd.DataFrame) -> list[list[str]]:
    """The stretches a backtest spent in cash, as [from, to] date pairs.

    `result` is the output of `bt.backtest`. A row with position 0 earned the
    cash rate from the previous close to its own close, so a run of cash rows
    starts at the close before its first row (the close where the strategy
    sold) and ends at its last row. That is exactly the flat part of the
    equity line. A run that starts on the first row starts there.
    """
    dates = result.index
    spells = []
    start = None  # row where the current cash spell began, if any
    for row, in_cash in enumerate(result["position"] == 0):
        if in_cash and start is None:
            start = max(row - 1, 0)
        elif not in_cash and start is not None:
            spells.append([dates[start], dates[row - 1]])
            start = None
    if start is not None:  # still in cash on the last day
        spells.append([dates[start], dates[-1]])
    return [_iso(pd.DatetimeIndex(spell)) for spell in spells]


def growth(
    prices: pd.DataFrame,
    start: str = bt.EVAL_START,
    end: str = bt.EVAL_END,
    tickers: list[str] | None = None,
) -> dict:
    """Growth of $1 held in each asset (buy and hold, no fee) on one calendar.

    The calendar is every date any asset traded (Bitcoin trades every day).
    On a date an asset did not trade, it keeps its last value, which is what
    an investor holding it would have seen.
    """
    tickers = tickers or list(bt.ASSETS)
    equity = pd.DataFrame(
        {ticker: bt.run_asset(prices, ticker, 0.0, start, end)["Buy and hold"]["equity"]
         for ticker in tickers}
    ).sort_index()
    # Carry each value forward; before an asset's first day the $1 is still $1.
    equity = equity.ffill().fillna(1.0)
    return {
        "dates": _iso(equity.index),
        "series": {ticker: [round_sig(v) for v in equity[ticker]] for ticker in tickers},
    }


def strategy_curves(
    prices: pd.DataFrame,
    fee: float = bt.HEADLINE_FEE,
    start: str = bt.EVAL_START,
    end: str = bt.EVAL_END,
    tickers: list[str] | None = None,
) -> dict:
    """Per asset: both equity lines at `fee`, on the asset's own dates, and the cash spells."""
    curves = {}
    for ticker in tickers or list(bt.ASSETS):
        results = bt.run_asset(prices, ticker, fee, start, end)
        crossover = results["Crossover"]
        curves[ticker] = {
            "dates": _iso(crossover.index),
            "crossover": [round_sig(v) for v in crossover["equity"]],
            "buy_and_hold": [round_sig(v) for v in results["Buy and hold"]["equity"]],
            "cash": cash_spells(crossover),
        }
    return curves


def fee_levels(results: pd.DataFrame) -> dict:
    """The summary statistics of `bt.results_table`, one row per (asset, fee, strategy).

    `gap_pp` is the crossover's CAGR minus buy and hold's, in percentage
    points, one value per fee in the table's fee order.
    """
    fees = [float(fee) for fee in results.index.unique("Fee")]
    rows = []
    for (asset, fee, strategy), stats in results.iterrows():
        row = {"asset": asset, "fee": float(fee), "strategy": strategy}
        for column, key in STAT_KEYS.items():
            row[key] = int(stats[column]) if key == "trades" else round(float(stats[column]), 6)
        rows.append(row)
    cagr = results["CAGR"]
    gap = (cagr.xs("Crossover", level="Strategy") - cagr.xs("Buy and hold", level="Strategy")) * 100
    gap_pp = {
        asset: [round(float(gap.loc[(asset, fee)]), 6) for fee in fees]
        for asset in results.index.unique("Asset")
    }
    return {"fees": fees, "rows": rows, "gap_pp": gap_pp}


def out_of_sample(test: pd.DataFrame) -> dict:
    """Test-period CAGR and Sharpe from the notebook's `test` table, in its order."""
    rows = [
        {"asset": asset, "strategy": strategy,
         "cagr": round(float(stats["CAGR"]), 6), "sharpe": round(float(stats["Sharpe"]), 6)}
        for (strategy, asset), stats in test.iterrows()
    ]
    return {"strategies": list(test.index.unique("Strategy")), "rows": rows}


def build(prices: pd.DataFrame, results: pd.DataFrame, test: pd.DataFrame) -> dict:
    """Everything the page needs, for the assets in `results`."""
    tickers = list(results.index.unique("Asset"))
    return {
        "meta": {
            "assets": {ticker: bt.ASSETS[ticker] for ticker in tickers},
            "start": bt.EVAL_START,
            "end": bt.EVAL_END,
            "test_start": bt.TEST_START,
            "headline_fee": bt.HEADLINE_FEE,
        },
        "growth": growth(prices, tickers=tickers),
        "strategies": strategy_curves(prices, tickers=tickers),
        "fees": fee_levels(results),
        "out_of_sample": out_of_sample(test),
    }


def write(data: dict, path: Path = DATA_PATH) -> None:
    """Save `data` as compact JSON. NaN is refused: browsers cannot read it."""
    path.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")))
