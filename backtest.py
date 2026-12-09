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

# =============================================================================
# Metrics
# =============================================================================


def periods_per_year(ticker: str) -> int:
    """Trading days per year: Bitcoin trades every day, the ETFs about 252."""
    return 365 if ticker == "BTC-USD" else 252


def cagr(equity: pd.Series) -> float:
    """Compound annual growth rate of an equity curve.

    Years are measured in calendar time (365.25 days) rather than by counting
    rows, so assets with different trading calendars are comparable.
    """
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    return (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1


def annual_volatility(returns: pd.Series, periods: int) -> float:
    """Sample standard deviation of per-period returns, scaled to a year."""
    return returns.std(ddof=1) * periods**0.5


def drawdown(equity: pd.Series) -> pd.Series:
    """Fall from the highest value reached so far, each day: 0 at a new peak, else negative."""
    return equity / equity.cummax() - 1


def max_drawdown(equity: pd.Series) -> float:
    """Worst fall from a previous peak, as a negative fraction (e.g. -0.34)."""
    return drawdown(equity).min()


def sharpe_ratio(returns: pd.Series, rf: pd.Series, periods: int) -> float:
    """Annualised mean excess return over its standard deviation.

    Excess means return above the cash return `rf`. A flat excess series has
    no risk to divide by, so it scores 0.0 rather than infinity or noise.
    """
    excess = returns - rf
    spread = excess.std(ddof=1)
    if spread < 1e-12:
        return 0.0
    return excess.mean() / spread * periods**0.5


def correlation_matrix(
    prices: pd.DataFrame, tickers: list[str], start: str, end: str
) -> pd.DataFrame:
    """Correlation of daily returns between assets.

    Only dates on which every ticker has a price are kept, so a return that
    spans a weekend for Bitcoin lines up with the ETFs' Friday-to-Monday move.
    """
    common = prices.loc[start:end, tickers].dropna()
    return common.pct_change().dropna().corr()

# =============================================================================
# Strategy
# =============================================================================


def moving_averages(price: pd.Series, short: int, long: int) -> tuple[pd.Series, pd.Series]:
    """Trailing means of the last `short` and last `long` prices, each day.

    A day without enough history yet has no average (NaN).
    """
    return price.rolling(short).mean(), price.rolling(long).mean()


def crossover_signal(price: pd.Series, short: int = 50, long: int = 200) -> pd.Series:
    """1 when the short moving average is strictly above the long one, else 0.

    While the long average does not exist yet (fewer than `long` prices) the
    comparison is False, so the signal is 0: we stay out until there is data.
    """
    short_average, long_average = moving_averages(price, short, long)
    return (short_average > long_average).astype(int)


def position_from_signal(signal: pd.Series) -> pd.Series:
    """Position held on each day, given the signal computed from closing prices.

    The signal on day t uses the close of day t, which is only known once the
    market has shut. The earliest we can act is the next close (t+1), and the
    position bought there first earns the return of day t+2. Shifting by two
    days encodes exactly that, so no position ever depends on a price from the
    day whose return it earns. The first two days have no signal yet: cash.
    """
    return signal.shift(2).fillna(0).astype(float)


def buy_and_hold_position(price: pd.Series) -> pd.Series:
    """Fully invested on every day: the benchmark every strategy must beat."""
    return pd.Series(1.0, index=price.index)


def backtest(
    price: pd.Series,
    position: pd.Series,
    rf: pd.Series,
    fee: float,
    start: str,
    end: str,
) -> pd.DataFrame:
    """Daily results of holding `position` in an asset, net of trading fees.

    `position` (0 = cash, 1 = invested) and `rf` (cash return per day) share
    the index of `price`. The window runs from the first day on or after
    `start` to the last day on or before `end`. The first row is the starting
    point: nothing held, nothing earned, equity 1.0.
    """
    # Returns come from the full price history, before slicing, so the first
    # day of the window uses the previous close rather than being lost.
    table = pd.DataFrame(
        {
            "position": position.reindex(price.index).astype(float),
            "asset_return": price.pct_change(),
            "rf": rf.reindex(price.index),
        }
    ).loc[start:end]
    # A missing value would silently drop a day's return or fee (NaN is skipped
    # by cumprod and lost by fillna), so refuse inputs that do not cover every
    # day. Row 0 is the starting point and earns nothing, so NaN is fine there.
    for column in ("position", "rf", "asset_return"):
        if table[column].iloc[1:].isna().any():
            raise ValueError(f"{column} has missing values inside the backtest window")
    table["position"] = table["position"].astype(float)
    table.iloc[0, table.columns.get_loc("position")] = 0.0  # start in cash

    table["trade"] = table["position"].diff().abs().fillna(0.0)
    # The part invested earns the asset's return, the rest earns cash. The fee
    # is a share of the whole portfolio equal to fee x turnover (fraction of the
    # portfolio bought or sold), taken off at the end of the same day.
    gross = (
        table["position"] * table["asset_return"]
        + (1 - table["position"]) * table["rf"]
    )
    table["return"] = (1 - fee * table["trade"]) * (1 + gross) - 1
    table.iloc[0, table.columns.get_loc("return")] = 0.0
    table["equity"] = (1 + table["return"]).cumprod()
    return table[["position", "trade", "asset_return", "rf", "return", "equity"]]


def summarize(result: pd.DataFrame, periods: int) -> dict[str, float]:
    """Headline statistics of one backtest.

    The starting row is excluded from the daily statistics because it is not a
    real trading day.
    """
    days = result.iloc[1:]
    return {
        "CAGR": cagr(result["equity"]),
        "Volatility": annual_volatility(days["return"], periods),
        "Max drawdown": max_drawdown(result["equity"]),
        "Sharpe": sharpe_ratio(days["return"], days["rf"], periods),
        "Trades": int((days["trade"] > 0).sum()),
        "Time in market": float(days["position"].mean()),
    }

# =============================================================================
# Experiments
# =============================================================================


def run_asset(
    prices: pd.DataFrame,
    ticker: str,
    fee: float,
    start: str,
    end: str,
    short: int = 50,
    long: int = 200,
) -> dict[str, pd.DataFrame]:
    """Backtest the crossover and buy and hold on one asset.

    The signal is computed on the asset's full history, before the window is
    cut, so the moving averages already exist on the first day of the window.
    Position and cash return are built on the asset's own dates, as `backtest`
    requires.
    """
    price = asset_prices(prices, ticker)
    rf = risk_free_rate(prices, price.index)
    crossover = position_from_signal(crossover_signal(price, short, long))
    return {
        "Crossover": backtest(price, crossover, rf, fee, start, end),
        "Buy and hold": backtest(price, buy_and_hold_position(price), rf, fee, start, end),
    }


def results_table(
    prices: pd.DataFrame,
    fees=FEES,
    start: str = EVAL_START,
    end: str = EVAL_END,
    short: int = 50,
    long: int = 200,
    tickers: list[str] | None = None,
) -> pd.DataFrame:
    """Summary statistics for every asset, fee and strategy.

    One row per (Asset, Fee, Strategy), in the order the assets and fees are
    given, with the crossover listed before buy and hold.
    """
    rows = {}
    for ticker in tickers or list(ASSETS):
        for fee in fees:
            results = run_asset(prices, ticker, fee, start, end, short, long)
            for strategy, result in results.items():
                rows[(ticker, fee, strategy)] = summarize(result, periods_per_year(ticker))
    table = pd.DataFrame.from_dict(rows, orient="index")
    table.index = pd.MultiIndex.from_tuples(table.index, names=["Asset", "Fee", "Strategy"])
    return table


def asset_metrics(
    prices: pd.DataFrame,
    start: str = EVAL_START,
    end: str = EVAL_END,
    tickers: list[str] | None = None,
) -> pd.DataFrame:
    """Return and risk of each asset held for the whole window, with no fee."""
    rows = {}
    for ticker in tickers or list(ASSETS):
        result = run_asset(prices, ticker, 0.0, start, end)["Buy and hold"]
        stats = summarize(result, periods_per_year(ticker))
        rows[ticker] = {key: stats[key] for key in ("CAGR", "Volatility", "Max drawdown", "Sharpe")}
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("Asset")


def grid_search(
    prices: pd.DataFrame,
    fee: float = HEADLINE_FEE,
    start: str = EVAL_START,
    end: str = TRAIN_END,
    shorts=SHORT_WINDOWS,
    longs=LONG_WINDOWS,
    tickers: list[str] | None = None,
) -> pd.DataFrame:
    """Crossover Sharpe ratio for every window pair, best average first.

    Only the training period is used (`end` defaults to TRAIN_END), so the
    chosen windows are never tuned on the data they are later judged on.
    Pairs where the short window is not below the long one are skipped.
    """
    tickers = tickers or list(ASSETS)
    rows = {}
    for short in shorts:
        for long in longs:
            if short >= long:
                continue
            rows[(short, long)] = {
                ticker: summarize(
                    run_asset(prices, ticker, fee, start, end, short, long)["Crossover"],
                    periods_per_year(ticker),
                )["Sharpe"]
                for ticker in tickers
            }
    grid = pd.DataFrame.from_dict(rows, orient="index")
    grid.index = pd.MultiIndex.from_tuples(grid.index, names=["short", "long"])
    grid["Mean Sharpe"] = grid[tickers].mean(axis=1)
    return grid.sort_values("Mean Sharpe", ascending=False)
