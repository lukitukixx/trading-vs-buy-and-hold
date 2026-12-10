"""Charts and display tables for the analysis notebook.

No return, risk or strategy figure is calculated here: every function draws
(or formats) results that backtest.py, or the notebook from backtest.py's
output, has already produced. The only arithmetic left is layout (axis
ranges, label positions, text colour on a fill). Chart functions return a
matplotlib Figure, which the notebook shows and `save` writes to figures/
for the README.

The same visual rules hold in every chart:
- each asset has one fixed colour (COLORS), used everywhere it appears;
- the crossover strategy is drawn in the asset's colour, buy and hold in grey;
- figures have a white background, so the PNGs read the same on GitHub's
  light and dark themes.

Importing this module sets matplotlib's style (font, grid, axes) for the
session, so every figure looks the same without repeating those settings.
"""

import math
from pathlib import Path

import matplotlib
import matplotlib.colors as mcolors
import matplotlib.ticker as mticker
import pandas as pd
from matplotlib.dates import DateFormatter, YearLocator, date2num
from matplotlib.figure import Figure
from matplotlib.legend_handler import HandlerLine2D, HandlerTuple
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

import backtest as bt

FIGURES = Path("figures")

# The first five slots of a colour-blind-checked categorical palette, given to
# the assets in their fixed order: S&P 500 blue, MSCI World orange, Nasdaq 100
# green, Gold yellow, Bitcoin pink.
COLORS = dict(zip(bt.ASSETS, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))
INK = "#191919"  # titles and values
INK_2 = "#666666"  # axis labels and notes; also the buy-and-hold line
AXIS = "#c2c2c2"
GRID = "#e7e7e7"
# One hue, light to dark, for a heatmap of one quantity (more = darker).
BLUES = mcolors.LinearSegmentedColormap.from_list(
    "blues", ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac"]
)
# Two-sided scale for correlations: red at -1, neutral grey at 0, blue at +1.
RED_GREY_BLUE = mcolors.LinearSegmentedColormap.from_list(
    "red_grey_blue", ["#ec4647", "#efefef", "#257de0"]
)
MINUS = "−"  # a real minus sign, as wide as the plus sign

matplotlib.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "text.color": INK,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": INK_2,
        "axes.titlesize": 10.5,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.titlecolor": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": AXIS,
        "ytick.color": AXIS,
        "xtick.labelcolor": INK_2,
        "ytick.labelcolor": INK_2,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.frameon": False,
        "legend.fontsize": 9.5,
        "legend.labelcolor": INK,
        "lines.linewidth": 1.8,
        "lines.solid_capstyle": "round",
        "lines.solid_joinstyle": "round",
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
    }
)

# Columns shown as percentages by `format_table`.
PERCENT_COLUMNS = ("CAGR", "Volatility", "Max drawdown", "Time in market")


# =============================================================================
# Helpers
# =============================================================================


def _figure(width, height, title, subtitle="", legend=False, **subplots):
    """A white figure with a title, a grey subtitle and its axes.

    The top of the figure is kept free for the title, the subtitle and, with
    `legend`, one row for `_header_legend`; the axes (from
    `Figure.subplots(**subplots)`) are laid out below that.
    """
    fig = Figure(figsize=(width, height), dpi=100, facecolor="white", layout="constrained")
    header = 0.72 + (0.34 if legend else 0)  # inches
    fig.get_layout_engine().set(rect=(0, 0, 1, 1 - header / height))
    left = 0.05 / width
    fig.text(left, 1 - 0.1 / height, title, fontsize=13, fontweight="bold", va="top")
    fig.text(left, 1 - 0.4 / height, subtitle, fontsize=10, color=INK_2, va="top")
    return fig, fig.subplots(**subplots)


def _header_legend(fig, handles, labels, handler_map=None, **kwargs) -> None:
    """One row of legend under the subtitle (needs `_figure(..., legend=True)`).

    A tuple of handles is drawn as one key with its marks side by side;
    `handler_map` can add handlers for particular handles.
    """
    width, height = fig.get_size_inches()
    handler_map = {tuple: HandlerTuple(ndivide=None, pad=0.1), **(handler_map or {})}
    legend = fig.legend(
        handles, labels, loc="upper left", bbox_to_anchor=(0.05 / width, 1 - 0.7 / height),
        ncols=len(handles), borderpad=0, borderaxespad=0, columnspacing=1.6,
        handler_map=handler_map, **kwargs,
    )
    legend.set_in_layout(False)


def day(date) -> str:
    """'2016-12-01' -> '1 Dec 2016', the date style of every chart and of table headers."""
    date = pd.Timestamp(date)
    return f"{date.day} {date:%b %Y}"


def period(start, end) -> str:
    """'2016-12-01', '2026-11-30' -> '1 Dec 2016 – 30 Nov 2026', the date style of every chart."""
    return f"{day(start)} – {day(end)}"


def _money(value) -> str:
    """An amount for a label: $3.0, $6.1, $79."""
    return f"${value:.0f}" if value >= 10 else f"${value:.1f}"


def _log_dollar_axis(ax) -> None:
    """Log-scale y axis in dollars, with ticks at 1, 2 and 5 times powers of ten."""
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(mticker.LogLocator(base=10, subs=(1, 2, 5)))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda value, _: f"${value:g}"))
    ax.yaxis.set_minor_locator(mticker.NullLocator())


def _percent_axis(axis, decimals=0) -> None:
    """Show the fractions on `axis` (ax.xaxis or ax.yaxis) as percentages."""
    axis.set_major_formatter(mticker.PercentFormatter(xmax=1, decimals=decimals))


def _year_axis(ax, step=2) -> None:
    """Dates on the x axis shown as years, one tick every `step` years."""
    ax.xaxis.set_major_locator(YearLocator(step))
    ax.xaxis.set_major_formatter(DateFormatter("%Y"))


def _spread(values, gap):
    """Positions as close as possible to `values`, at least `gap` apart.

    Values that would end up closer than `gap` are grouped, and each group is
    centred on the mean of its values. The result keeps the input order.
    """
    groups = []  # lists of indices into `values`, from the lowest value up
    for i in sorted(range(len(values)), key=lambda i: values[i]):
        groups.append([i])
        while len(groups) > 1:
            low, high = groups[-2], groups[-1]
            low_top = sum(values[j] for j in low) / len(low) + (len(low) - 1) * gap / 2
            high_bottom = sum(values[j] for j in high) / len(high) - (len(high) - 1) * gap / 2
            if high_bottom - low_top >= gap:
                break
            groups[-2:] = [low + high]
    positions = [0.0] * len(values)
    for group in groups:
        bottom = sum(values[j] for j in group) / len(group) - (len(group) - 1) * gap / 2
        for k, j in enumerate(group):
            positions[j] = bottom + k * gap
    return positions


def _side_labels(ax, xs, ys, texts, gap=0.06, shift=0.025, log=False) -> None:
    """Label the points (xs, ys) with `texts`, written to their right.

    Labels are moved up or down just enough to be `gap` apart (a fraction of
    the y-axis height) and joined to their point by a thin leader line. `shift`
    is the horizontal distance, as a fraction of the x-axis width. Call this
    after the axis limits are final.
    """
    scale = math.log10 if log else float
    unscale = (lambda v: 10**v) if log else float
    bottom, top = (scale(v) for v in ax.get_ylim())
    spots = _spread([scale(y) for y in ys], gap * (top - bottom))
    left, right = ax.get_xlim()
    for x, y, spot, text in zip(xs, ys, spots, texts):
        ax.annotate(
            text, xy=(x, y), xytext=(x + shift * (right - left), unscale(spot)),
            va="center", fontsize=9.5, color=INK, annotation_clip=False,
            arrowprops={"arrowstyle": "-", "color": AXIS, "lw": 0.8, "shrinkA": 1, "shrinkB": 4},
        )


def _text_on(fill) -> str:
    """Text colour for writing on top of `fill`: white on dark, near-black on light."""
    # Relative luminance as defined by WCAG: undo the sRGB curve, then weight R, G, B.
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in mcolors.to_rgb(fill)
    )
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "white" if luminance < 0.3 else INK


def _heatmap_axes(ax) -> None:
    """Clean axes for a grid of cells: no frame or tick marks, a white gap between cells."""
    rows, cols = ax.get_images()[0].get_array().shape
    ax.set_xticks([j - 0.5 for j in range(1, cols)], minor=True)
    ax.set_yticks([i - 0.5 for i in range(1, rows)], minor=True)
    ax.grid(False)
    ax.grid(which="minor", color="white", linewidth=3)
    ax.tick_params(which="both", length=0, labelcolor=INK, labelsize=10)
    for spine in ax.spines.values():
        spine.set_visible(False)


class _MarkerNextToLabel(HandlerLine2D):
    """Legend key that draws its single marker at the right end, next to the label.

    Used when other keys in the same legend are wider (several marks side by
    side), so a lone marker does not float in the middle of an empty key.
    """

    def get_xdata(self, legend, xdescent, ydescent, width, height, fontsize):
        # A single marker is drawn at the middle of the returned line, so centre
        # that (invisible) line on the spot just left of the label.
        spot = width - xdescent - 0.4 * fontsize
        return [spot - 1, spot + 1], [spot]


def _signed(value, decimals, scale=1.0) -> str:
    """'+0.05', '0', '−0.10': a tick label for a gap that can be either sign."""
    if abs(value) < 1e-12:
        return "0"
    return f"{value * scale:+.{decimals}f}".replace("-", MINUS)


# =============================================================================
# Part 1: the assets
# =============================================================================


def growth_of_one(prices: pd.DataFrame, start: str, end: str) -> Figure:
    """What $1 put in each asset on `start` was worth until `end`, on a log scale.

    The curves are the no-fee buy-and-hold equity from `bt.run_asset`. On a
    log scale the same vertical distance is the same percentage move, so the
    ETFs stay readable next to Bitcoin.
    """
    fig, ax = _figure(
        9, 5.2, f"Growth of $1 invested on {day(start)}",
        f"Buy and hold, dividends reinvested, no fees · until {day(end)} · log scale",
        legend=True,
    )
    curves = {
        ticker: bt.run_asset(prices, ticker, 0.0, start, end)["Buy and hold"]["equity"]
        for ticker in bt.ASSETS
    }
    for ticker, equity in curves.items():
        ax.plot(equity.index, equity, color=COLORS[ticker], lw=1.6, label=bt.ASSETS[ticker])
    _log_dollar_axis(ax)
    _year_axis(ax)
    ax.set_xlim(pd.Timestamp(start), pd.Timestamp(end))
    ax.axhline(1, color=AXIS, lw=0.8, zorder=1)
    finals = [equity.iloc[-1] for equity in curves.values()]
    _side_labels(
        ax, [date2num(pd.Timestamp(end))] * len(finals), finals,
        [f"{bt.ASSETS[ticker]} {_money(value)}" for ticker, value in zip(curves, finals)],
        gap=0.055, shift=0.015, log=True,
    )
    _header_legend(fig, *ax.get_legend_handles_labels(), handlelength=1.5)
    return fig


def drawdowns(prices: pd.DataFrame, start: str, end: str) -> Figure:
    """How far each asset stood below its previous peak, one panel per asset.

    The curve is `bt.drawdown` of the no-fee buy-and-hold equity from
    `bt.run_asset`. Its lowest point, marked on each panel, is the maximum
    drawdown that `bt.max_drawdown` reports. All panels share one y axis.
    """
    fig, axes = _figure(
        9, 6.4, "Drawdowns: how far below its previous peak each asset fell",
        f"Buy and hold, no fees · {period(start, end)}",
        nrows=len(bt.ASSETS), sharex=True, sharey=True,
    )
    for ax, (ticker, name) in zip(axes, bt.ASSETS.items()):
        equity = bt.run_asset(prices, ticker, 0.0, start, end)["Buy and hold"]["equity"]
        drawdown = bt.drawdown(equity)
        color = COLORS[ticker]
        ax.fill_between(drawdown.index, drawdown, 0, color=color, alpha=0.15, lw=0)
        ax.plot(drawdown.index, drawdown, color=color, lw=1.2)
        worst = drawdown.idxmin()
        ax.plot([worst], [drawdown[worst]], "o", color=color, ms=5)
        ax.annotate(
            f"{drawdown[worst]:.0%}".replace("-", MINUS), xy=(worst, drawdown[worst]),
            xytext=(6, -2), textcoords="offset points", va="center", fontsize=9.5, color=INK,
        )
        ax.set_ylabel(name, rotation=0, ha="right", va="center", color=INK, fontsize=10)
        ax.set_yticks([0, -0.4, -0.8])
        _percent_axis(ax.yaxis)
    axes[0].set_ylim(-1, 0.05)
    _year_axis(axes[-1])
    axes[-1].set_xlim(pd.Timestamp(start), pd.Timestamp(end))
    return fig


def risk_return(metrics: pd.DataFrame, subtitle: str = "") -> Figure:
    """Volatility (x) against annual return (y), one labelled point per asset.

    `metrics` is the table from `bt.asset_metrics`: one row per ticker, with
    at least the columns Volatility and CAGR. Up and to the left is better.
    """
    fig, ax = _figure(9, 5.2, "Risk vs return", subtitle, legend=True)
    for ticker, row in metrics.iterrows():
        ax.scatter(row["Volatility"], row["CAGR"], s=80, color=COLORS[ticker], edgecolors="white",
                   linewidths=1.5, zorder=3, label=bt.ASSETS[ticker])
    ax.set_xlim(0, metrics["Volatility"].max() * 1.25)
    ax.set_ylim(0, metrics["CAGR"].max() * 1.15)
    _percent_axis(ax.xaxis)
    _percent_axis(ax.yaxis)
    ax.set_xlabel("Volatility (annualised standard deviation of daily returns)")
    ax.set_ylabel("Annual return (CAGR)")
    _side_labels(ax, list(metrics["Volatility"]), list(metrics["CAGR"]),
                 [bt.ASSETS[ticker] for ticker in metrics.index], gap=0.07, shift=0.03)
    _header_legend(fig, *ax.get_legend_handles_labels(), handletextpad=0.2)
    return fig


def correlation_heatmap(corr: pd.DataFrame, subtitle: str = "") -> Figure:
    """Correlation of daily returns for every pair of assets, as a shaded grid.

    `corr` is the square matrix from `bt.correlation_matrix`. Only the lower
    triangle is drawn: the upper half repeats it and the diagonal is always 1.
    Every cell prints its value; blue means the pair tends to move together.
    """
    tickers = list(corr.index)
    rows, cols = tickers[1:], tickers[:-1]
    lower = [[j <= i for j in range(len(cols))] for i in range(len(rows))]
    values = corr.loc[rows, cols].where(lower).to_numpy()  # NaN cells stay blank
    fig, ax = _figure(7, 4.6, "Correlation of daily returns", subtitle)
    image = ax.imshow(values, cmap=RED_GREY_BLUE, vmin=-1, vmax=1, aspect="auto")
    for i in range(len(rows)):
        for j in range(i + 1):
            ax.text(j, i, f"{values[i, j]:.2f}", ha="center", va="center", fontsize=11,
                    color=_text_on(image.cmap(image.norm(values[i, j]))))
    ax.set_xticks(range(len(cols)), [bt.ASSETS[ticker] for ticker in cols])
    ax.set_yticks(range(len(rows)), [bt.ASSETS[ticker] for ticker in rows])
    _heatmap_axes(ax)
    return fig


# =============================================================================
# Part 2: the crossover strategy against buy and hold
# =============================================================================


def crossover_example(price: pd.Series, short: int, long: int, start: str, end: str) -> Figure:
    """One asset's price and its two moving averages, shaded while the strategy is invested.

    `price` is one asset's series from `bt.asset_prices` (named by its
    ticker). The averages come from `bt.moving_averages`, the ones
    `bt.crossover_signal` compares, computed on the full history so they
    exist from the first day shown. The
    shading is the position from `bt.position_from_signal`: it starts two
    days after each crossing, once the trade has been made.
    """
    ticker = price.name
    color = COLORS.get(ticker, INK)
    shown = slice(start, end)
    held = bt.position_from_signal(bt.crossover_signal(price, short, long)).loc[shown]
    short_average, long_average = bt.moving_averages(price, short, long)
    fig, ax = _figure(
        9, 4.8, f"The crossover rule on the {bt.ASSETS.get(ticker, ticker)}",
        f"Invested while the {short}-day average is above the {long}-day average, "
        f"in cash otherwise · {period(start, end)}",
        legend=True,
    )
    ax.fill_between(held.index, 0, 1, where=held > 0, transform=ax.get_xaxis_transform(),
                    color=color, alpha=0.12, lw=0, label="Strategy invested")
    ax.plot(price.loc[shown], color=color, lw=1.3, label="Price (adjusted close)")
    ax.plot(short_average.loc[shown], color=INK, lw=1.5, label=f"{short}-day average")
    ax.plot(long_average.loc[shown], color=INK_2, lw=1.8, ls=(0, (5, 2)),
            label=f"{long}-day average")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda value, _: f"${value:g}"))
    _year_axis(ax, step=1)
    ax.set_xlim(pd.Timestamp(start), pd.Timestamp(end))
    _header_legend(fig, *ax.get_legend_handles_labels(), handlelength=1.8)
    return fig


def strategy_vs_buy_and_hold(
    runs: dict[str, dict[str, pd.DataFrame]], subtitle: str = ""
) -> Figure:
    """Equity curves of the crossover and buy and hold, one small panel per asset.

    `runs` maps each ticker to the dict returned by `bt.run_asset`
    ({"Crossover": ..., "Buy and hold": ...}). Each panel has its own log
    scale, and the final value of $1 is written at the end of each line.
    The dates and "log scale" are added after `subtitle`.
    """
    dates = next(iter(runs.values()))["Buy and hold"].index
    details = [subtitle, period(dates[0], dates[-1]), "log scale, each panel its own"]
    fig, axes = _figure(
        9, 6.2, "Crossover strategy vs buy and hold: growth of $1",
        " · ".join(part for part in details if part),
        nrows=2, ncols=3,
    )
    for ax, (ticker, result) in zip(axes.flat, runs.items()):
        hold, cross = result["Buy and hold"]["equity"], result["Crossover"]["equity"]
        ax.plot(hold.index, hold, color=INK_2, lw=1.3)
        ax.plot(cross.index, cross, color=COLORS[ticker], lw=1.8)
        ax.set_title(bt.ASSETS[ticker])
        _log_dollar_axis(ax)
        _year_axis(ax, step=3)
        ax.set_xlim(hold.index[0], hold.index[-1])
        ax.set_ylim(min(hold.min(), cross.min()) / 1.15, max(hold.max(), cross.max()) * 1.25)
        _side_labels(ax, [date2num(hold.index[-1])] * 2, [hold.iloc[-1], cross.iloc[-1]],
                     [_money(hold.iloc[-1]), _money(cross.iloc[-1])], gap=0.1, shift=0.03, log=True)
    key = axes.flat[-1]  # the sixth cell has no asset: it holds the legend
    key.axis("off")
    key.legend(
        [tuple(Line2D([], [], color=color, lw=2.2) for color in COLORS.values()),
         Line2D([], [], color=INK_2, lw=1.6)],
        ["Moving-average crossover\n(line in the asset's colour)", "Buy and hold"],
        handler_map={tuple: HandlerTuple(ndivide=None, pad=0)},
        loc="center left", handlelength=4, labelspacing=1.2, fontsize=10,
    )
    return fig


def advantage_vs_fee(advantage: pd.DataFrame, subtitle: str = "") -> Figure:
    """Crossover minus buy and hold as the fee grows: CAGR (left) and Sharpe (right).

    `advantage` has the index (Asset, Fee) and the columns CAGR and Sharpe,
    each the crossover's value minus buy and hold's, as computed in the
    notebook from `bt.results_table`. Above the zero line the crossover did better.
    """
    tickers = list(advantage.index.unique("Asset"))
    fees = advantage.index.unique("Fee")
    fig, axes = _figure(9, 5, "Crossover minus buy and hold, at each fee level", subtitle,
                        legend=True, ncols=2)
    panels = (
        (axes[0], "CAGR", "Annual return gap (percentage points)", lambda v, _: _signed(v, 0, 100)),
        (axes[1], "Sharpe", "Sharpe ratio gap", lambda v, _: _signed(v, 2)),
    )
    for ax, column, title, tick_label in panels:
        for ticker in tickers:
            gap = advantage.loc[ticker, column]
            ax.plot(gap.index, gap.to_numpy(), color=COLORS[ticker], lw=1.8, marker="o", ms=5,
                    mec="white", mew=1, label=bt.ASSETS[ticker])
        low, high = min(advantage[column].min(), 0), max(advantage[column].max(), 0)
        pad = (high - low) * 0.2
        ax.set_ylim(low - pad, high + pad)
        ax.axhline(0, color=INK, lw=1, zorder=1)
        ax.text(0.02, 0.97, "↑ crossover ahead", transform=ax.transAxes, va="top",
                fontsize=9, color=INK_2)
        ax.text(0.02, 0.03, "↓ buy and hold ahead", transform=ax.transAxes, va="bottom",
                fontsize=9, color=INK_2)
        ax.set_title(title)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(tick_label))
        ax.xaxis.set_major_locator(mticker.MultipleLocator(0.001))
        _percent_axis(ax.xaxis, decimals=1)
        ax.set_xlabel("Fee per trade (share of the amount traded)")
        ax.set_xlim(fees.min() - 0.0002, fees.max() + 0.0002)
    _header_legend(fig, *axes[0].get_legend_handles_labels())
    return fig


# =============================================================================
# Out-of-sample check
# =============================================================================


def grid_heatmap(grid: pd.DataFrame, subtitle: str = "", default=(50, 200)) -> Figure:
    """Mean Sharpe ratio across assets for each (short, long) window pair.

    `grid` is the output of `bt.grid_search`, sorted best first, so its first
    row is the pair that gets chosen: that cell is outlined. The `default`
    pair is labelled too. Pairs that were not tested (short not below long)
    are left blank.
    """
    mean = grid["Mean Sharpe"].unstack("long")
    best = grid.index[0]
    fig, ax = _figure(7, 4.2, "Choosing the windows on the training period only", subtitle)
    image = ax.imshow(mean.to_numpy(), cmap=BLUES, aspect="auto")
    for i, short in enumerate(mean.index):
        for j, long in enumerate(mean.columns):
            value = mean.loc[short, long]
            if pd.isna(value):
                ax.text(j, i, "not tested", ha="center", va="center", fontsize=9, color=INK_2)
                continue
            note = {best: "\nchosen", default: "\ndefault"}.get((short, long), "")
            ax.text(j, i, f"{value:.3f}{note}", ha="center", va="center", fontsize=11,
                    color=_text_on(image.cmap(image.norm(value))),
                    fontweight="bold" if (short, long) == best else "normal")
    row, col = list(mean.index).index(best[0]), list(mean.columns).index(best[1])
    ax.add_patch(Rectangle((col - 0.5, row - 0.5), 1, 1, fill=False, edgecolor=INK, lw=2.5))
    ax.set_xticks(range(len(mean.columns)), [f"{days} days" for days in mean.columns])
    ax.set_yticks(range(len(mean.index)), [f"{days} days" for days in mean.index])
    ax.set_xlabel("Long average")
    ax.set_ylabel("Short average")
    _heatmap_axes(ax)
    colorbar = fig.colorbar(image, ax=ax, shrink=0.8, label="Mean Sharpe ratio of the five assets")
    colorbar.outline.set_visible(False)
    return fig


def out_of_sample(table: pd.DataFrame, subtitle: str = "") -> Figure:
    """Test-period CAGR (left) and Sharpe (right) per asset, for each strategy.

    `table` has the index (Strategy, Asset) and the columns CAGR and Sharpe,
    as built in the notebook from `bt.results_table` on the test period. Each
    asset gets one row with a thin lane per strategy, in table order, so equal
    values never hide each other: "Buy and hold" is a grey diamond, the other
    strategies a filled and then a hollow circle in the asset's colour.
    """
    strategies = list(table.index.unique("Strategy"))
    tickers = list(table.index.unique("Asset"))
    crossovers = [strategy for strategy in strategies if strategy != "Buy and hold"]
    lane = 0.26  # vertical distance between the strategies of one asset
    offsets = {s: (k - (len(strategies) - 1) / 2) * lane for k, s in enumerate(strategies)}

    def marker(strategy, color, size):
        if strategy == "Buy and hold":
            return {"marker": "D", "ms": size * 0.85, "color": INK_2, "mec": "white", "mew": 1}
        fill = color if strategy == crossovers[0] else "white"
        return {"marker": "o", "ms": size, "color": color, "mfc": fill, "mew": 2}

    fig, axes = _figure(9, 5.6, "Out of sample: the years after the windows were chosen", subtitle,
                        legend=True, ncols=2, sharey=True)
    rows = list(range(len(tickers)))
    for ax, column, title in ((axes[0], "CAGR", "Annual return (CAGR)"),
                              (axes[1], "Sharpe", "Sharpe ratio")):
        values = table[column].unstack("Strategy").loc[tickers, strategies]
        for strategy in strategies:
            for row, ticker in zip(rows, tickers):
                y = row + offsets[strategy]
                value = values.loc[ticker, strategy]
                ax.hlines(y, 0, value, color=AXIS, lw=1.2, zorder=1)  # stem from zero
                ax.plot(value, y, ls="none", zorder=3, **marker(strategy, COLORS[ticker], 8))
        ax.set_xlim(min(0, values.min().min()), values.max().max() * 1.12)
        ax.axvline(0, color=AXIS, lw=1, zorder=1)
        ax.set_title(title)
        ax.grid(axis="y", visible=False)
    _percent_axis(axes[0].xaxis)
    axes[0].set_yticks(rows, [bt.ASSETS[ticker] for ticker in tickers])
    axes[0].tick_params(axis="y", length=0, labelcolor=INK, labelsize=10)
    axes[0].set_ylim(len(tickers) - 0.5, -0.5)  # first asset at the top
    # Legend keys: buy and hold is one grey diamond, a crossover one circle per asset colour.
    handles, handlers = [], {}
    for strategy in strategies:
        keys = [Line2D([], [], ls="none", **marker(strategy, c, 7)) for c in COLORS.values()]
        if strategy == "Buy and hold":
            handles.append(keys[0])
            handlers[keys[0]] = _MarkerNextToLabel()
        else:
            handles.append(tuple(keys))
    _header_legend(fig, handles, strategies, handler_map=handlers, handlelength=5)
    return fig


# =============================================================================
# Saving and tables
# =============================================================================


def save(fig: Figure, name: str) -> None:
    """Write `fig` to figures/<name>.png at 150 dpi, cropped to its content."""
    FIGURES.mkdir(exist_ok=True)
    fig.savefig(FIGURES / f"{name}.png", dpi=150, bbox_inches="tight", facecolor="white")


def format_table(
    table: pd.DataFrame,
    percent=PERCENT_COLUMNS,
    decimals: int = 2,
    signed: bool = False,
    points: bool = False,
) -> pd.DataFrame:
    """A copy of `table` as text, ready to display.

    Columns named in `percent` (in any level of the column labels) become
    percentages with one decimal, or percentage points ("-4.1 pp") with
    `points`, for differences between two percentages. Whole-number columns
    are left as they are and other numbers get `decimals` decimals; `signed`
    puts a + on positive values. Tickers become asset names and fee levels
    become percentages.
    """
    sign = "+" if signed else ""

    def as_text(column: pd.Series) -> pd.Series:
        names = column.name if isinstance(column.name, tuple) else (column.name,)
        if any(name in percent for name in names):
            if points:
                return column.map(lambda value: f"{value * 100:{sign}.1f} pp")
            pattern = "{:" + sign + ".1%}"
        elif pd.api.types.is_integer_dtype(column):
            pattern = "{}"
        else:
            pattern = "{:" + sign + f".{decimals}f}}"
        return column.map(pattern.format)

    shown = table.apply(as_text).rename(index=bt.ASSETS, columns=bt.ASSETS)
    if "Fee" in shown.index.names:
        shown = shown.rename(index="{:.2%}".format, level="Fee")
    if "Fee" in shown.columns.names:
        shown = shown.rename(columns="{:.2%}".format, level="Fee")
    return shown
