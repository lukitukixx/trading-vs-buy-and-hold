"""Do simple trading strategies beat buy and hold once fees are included?

This single file holds the whole analysis: configuration, data handling,
metrics, the backtest engine and the experiments. Sections are marked with
banner comments so each step can be read on its own.
"""

from pathlib import Path

import pandas as pd
import yfinance as yf

# =============================================================================
# Configuration
# =============================================================================

# ticker -> display name (order matters: it is the column order everywhere)
ASSETS = {
    "SPY": "S&P 500",
    "URTH": "MSCI World",
    "QQQ": "Nasdaq 100",
    "GLD": "Gold",
    "BTC-USD": "Bitcoin",
}
RISK_FREE = "^IRX"  # 13-week US Treasury bill yield, quoted in percent per year

# Prices start earlier than the evaluation window so the longest moving
# average (250 days) already has a full history on the first evaluated day.
DATA_START = "2015-01-01"
EVAL_START = "2016-12-01"
EVAL_END = "2026-11-30"
TRAIN_END = "2022-12-31"  # parameters are chosen on data up to this date...
TEST_START = "2023-01-01"  # ...and judged on data after it

FEES = (0.0, 0.0005, 0.001, 0.0025, 0.005)  # cost per unit of turnover
HEADLINE_FEE = 0.001

SHORT_WINDOWS = (20, 50, 100)  # moving-average windows tried (days)
LONG_WINDOWS = (100, 150, 200, 250)

PRICES_PATH = Path("data/prices.csv")

# =============================================================================
# Data
# =============================================================================


def download_prices(start: str = DATA_START, end: str = EVAL_END) -> pd.DataFrame:
    """Download adjusted closes for every asset plus the T-bill yield.

    Returns one wide table: one column per ticker, one row per date on which
    at least one of them traded (NaN where a ticker was closed).
    """
    tickers = list(ASSETS) + [RISK_FREE]
    # yfinance treats `end` as exclusive, so add a day to make it inclusive.
    end_exclusive = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    raw = yf.download(
        tickers, start=start, end=end_exclusive, auto_adjust=True, progress=False
    )["Close"]
    prices = raw[tickers].copy()  # fix the column order
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None)  # drop any timezone
    prices.index.name = "Date"
    return prices


def save_prices(prices: pd.DataFrame, path: Path = PRICES_PATH) -> None:
    """Write the price table to CSV so results can be reproduced offline."""
    prices.to_csv(path, index_label="Date")


def load_prices(path: Path = PRICES_PATH) -> pd.DataFrame:
    """Read a price table written by `save_prices`."""
    return pd.read_csv(path, index_col="Date", parse_dates=True)


def check_prices(
    prices: pd.DataFrame,
    columns: list[str],
    start: str,
    end: str,
    max_gap_days: int = 7,
) -> None:
    """Raise ValueError naming every column that looks incomplete.

    A column fails if it is missing or empty, if its first value comes more
    than `max_gap_days` after `start`, if its last value comes more than
    `max_gap_days` before `end`, or if two consecutive valid values are more
    than `max_gap_days` apart. The limit is in calendar days so that normal
    weekends and holidays pass but a silently dropped month does not.
    """
    limit = pd.Timedelta(days=max_gap_days)
    problems = []
    for column in columns:
        if column not in prices.columns:
            problems.append(f"{column}: column is missing")
            continue
        dates = prices[column].dropna().index
        if len(dates) == 0:
            problems.append(f"{column}: no values")
            continue
        if dates[0] - pd.Timestamp(start) > limit:
            problems.append(f"{column}: first value is {dates[0].date()}, expected near {start}")
        if pd.Timestamp(end) - dates[-1] > limit:
            problems.append(f"{column}: last value is {dates[-1].date()}, expected near {end}")
        gaps = pd.Series(dates[1:] - dates[:-1], index=dates[1:])
        for date in gaps[gaps > limit].index:
            problems.append(f"{column}: gap of {gaps[date].days} days ending {date.date()}")
    if problems:
        raise ValueError("Price data failed checks:\n" + "\n".join(problems))


def asset_prices(prices: pd.DataFrame, ticker: str) -> pd.Series:
    """One asset's prices on its own trading calendar (no NaN rows).

    Each asset keeps its own days: Bitcoin trades every day, ETFs only on
    weekdays. Forcing a shared calendar would invent or discard returns.
    """
    return prices[ticker].dropna()


def risk_free_rate(prices: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    """Return earned by holding cash between consecutive dates of `index`.

    Each period uses the T-bill yield of the *previous* day (the rate known
    when the cash was put away, so no look-ahead), converted from percent
    per year to a simple return over the calendar days that elapsed. Calendar
    days are used because interest accrues over weekends too. The first day
    has no previous day, so its return is 0.
    """
    # Yield on every date of `index`, carrying the last known value forward
    # over days when the bill market was closed.
    bills = prices[RISK_FREE].dropna()
    yields = bills.reindex(index.union(bills.index)).ffill().reindex(index)
    previous_yield = yields.shift(1)
    days_elapsed = pd.Series(index, index=index).diff().dt.days
    rate = previous_yield / 100 * days_elapsed / 365
    return rate.fillna(0.0)
