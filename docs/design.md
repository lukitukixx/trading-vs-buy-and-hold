# Design: Do simple trading strategies beat buy and hold after fees?

Status: approved 9 Dec 2026 · Author: Lucas Ramón Manzano (with Claude)

## 1. Intent and why

A portfolio project for Lucas's personal website (https://lukitukixx.github.io, "Projects" card
"Market analysis with Python"). It answers one question:

> **Do simple trading strategies beat "buy and hold" once you include commissions?**

Two audiences:

- **Recruiters** (internships in data / AI / finance): they should understand the question, the
  answer and the main charts from the README in about 2 minutes, and see clean, verified code.
- **Lucas** (2nd-year AI student): he wants to understand every step and every line of code, so
  the code favours clarity over cleverness and each step is explained to him as it is built.

## 2. Goals, non-goals, anti-goals

**Goals**

1. Part 1: compare 5 assets over 10 years on annual return, volatility, maximum drawdown, Sharpe
   ratio and correlations, with clear charts.
2. Part 2: backtest a moving-average crossover (50/200) against buy and hold, with commissions and
   without using future data, for each asset.
3. Show how the answer depends on the commission level (a range of fees, not a single number).
4. Out-of-sample check: choose the crossover parameters on one period and test them on a later
   period that was not used to choose them.
5. A README in English with the answer and the main charts; a Jupyter notebook in English that
   tells the full story.

**Non-goals**

- Taxes, leverage, short selling, position sizing, intraday data, live trading.
- Results in euros (everything is in US dollars, the currency all five assets are priced in).
- Finding "the best strategy" or searching many strategy types. Only the moving-average
  crossover is tested (plus a small parameter grid for the out-of-sample check).

**Anti-goals** (would make the project a failure even if the code runs)

- Look-ahead bias: any position that depends on a price not yet known at trade time.
- Unfair comparisons: buy and hold measured over a different period, without dividends, or
  without paying the same entry cost as the strategy.
- Cherry-picking: presenting parameters that were tuned on the same period they are evaluated on
  as if they were an honest result.
- Reading as investment advice. The README and notebook say it is an educational analysis of
  historical data.
- Logic hidden inside a black-box library, or a notebook too long to read.

## 3. Data

| Asset | Ticker (Yahoo Finance) | Why this instrument |
|---|---|---|
| S&P 500 | `SPY` | ETF tracking the index; adjusted prices include dividends |
| MSCI World | `URTH` | iShares MSCI World ETF (USD), history since 2012 |
| Nasdaq 100 | `QQQ` | ETF tracking the index |
| Gold | `GLD` | Gold ETF |
| Bitcoin | `BTC-USD` | Spot price; no Bitcoin ETF has 10 years of history |
| Cash / risk-free | `^IRX` | 13-week US Treasury bill yield (annual %) |

- ETFs instead of indices: indices exclude dividends (about 1.5–2% a year for the S&P 500), which
  would unfairly hurt buy and hold, and an index cannot be bought, so commissions only make sense
  on a tradable instrument. (The original brief allowed ETFs.)
- Prices: daily, dividend- and split-adjusted closes (`yfinance`, `auto_adjust=True`).
- **Evaluation window: 1 Dec 2016 – 30 Nov 2026** (10 full years, fixed dates so results are
  reproducible). Data is downloaded from 1 Jan 2015 so the 200-day average is already available
  on the first evaluation day.
- A snapshot of the downloaded data is saved to `data/prices.csv` and committed. The notebook
  reads the snapshot by default, so it gives the same results even if Yahoo changes or the
  download breaks; a function re-downloads it on demand.
- Bitcoin trades 7 days a week, the ETFs 5. Each asset is annualised with its own calendar
  (252 days for ETFs, 365 for Bitcoin). Correlations use prices sampled on the days all assets
  trade, so Bitcoin's weekend moves fall into Monday's return.

## 4. Part 1: comparing the assets

Metrics per asset over the evaluation window:

- **Annual return (CAGR)**: compound annual growth rate.
- **Volatility**: standard deviation of daily returns, annualised.
- **Maximum drawdown**: worst fall from a previous peak.
- **Sharpe ratio**: annualised mean of daily returns above the T-bill rate, divided by
  annualised volatility.
- **Correlations**: matrix of daily returns on common trading days.

Charts: growth of $1 (log scale), drawdowns over time, risk vs return scatter, correlation
heatmap, plus a metrics table.

## 5. Part 2: moving-average crossover vs buy and hold

**Rule.** Long-only. When the 50-day simple moving average of the price is above the 200-day
average, hold the asset; otherwise hold cash.

**No future data.** The signal is computed with day *t*'s close and the trade is executed at day
*t+1*'s close. In terms of close-to-close returns, the position earning the return of day *k* is
the signal from day *k−2*. A test checks that changing any future price never changes a past
position.

**Cash.** When out of the market, the money earns the T-bill rate (daily rate from `^IRX`),
not 0%. Buy and hold never holds cash.

**Commissions.** A proportional fee per trade, charged on the value traded: cost on a day =
fee × |change in position|. The whole analysis runs for fees of **0%, 0.05%, 0.10%, 0.25% and
0.50%** per trade. Both strategy and buy and hold pay the fee to enter at the start; neither is
forced to sell at the end.

**Same period for both.** Strategy and buy and hold are both measured from 1 Dec 2016, the first
day the strategy can act, to 30 Nov 2026. If the signal says "out" on that first day, the
strategy starts in cash and pays no entry fee until it first buys. *(Builder's call.)*

**What "beats" means.** The answer is given on two scores, reported side by side: total return
(CAGR) and risk-adjusted return (Sharpe), with maximum drawdown alongside. The strategy can lose
on one and win on the other; the README says so plainly. *(Builder's call.)*

**Outputs per asset:** equity curves (strategy vs buy and hold), CAGR, volatility, maximum
drawdown, Sharpe, number of trades, % of time in the market, and a chart of the strategy's
return advantage over buy and hold as the fee grows ("at what fee does it stop paying off?").

## 6. Out-of-sample check

- Training period: 1 Dec 2016 – 31 Dec 2022. Test period: 1 Jan 2023 – 30 Nov 2026.
- Parameter grid: short average 20, 50 or 100 days; long average 100, 150, 200 or 250 days
  (short < long).
- One parameter pair is chosen for all assets together (highest average Sharpe across the five
  assets on the training period, at 0.10% fee), to limit over-fitting to each asset.
- On the test period: the chosen pair, the default 50/200 and buy and hold are compared. The
  result is reported as it comes out, including if the tuned pair does worse.
- This part is done last; if time runs short, it is the part that can be cut.

## 7. Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **A. Notebook + small module** | Calculations live in a short `backtest.py` with automatic tests; the notebook tells the story and calls it. Short pieces, easy to explain, verifiable. Slightly more structure. | **Chosen by Lucas** |
| B. Everything in the notebook | Simplest to start, but the notebook gets long and the backtest is hard to verify. | Not chosen |
| C. Backtesting library (vectorbt, backtesting.py) | Less code, but hides when trades happen and how fees are charged, which is what Lucas wants to understand and show. | Ruled out |

## 8. Deliverables and repository layout

Local folder `market-analysis`, public GitHub repository
`lukitukixx/trading-vs-buy-and-hold`.

```
market-analysis/
├── README.md              # question, answer, 3–4 key charts, method, limitations, how to run
├── analysis.ipynb         # the full story, in English, outputs saved so GitHub shows the charts
├── backtest.py            # data loading, metrics, signal, backtest, fee grid
├── tests/test_backtest.py # look-ahead, fees, buy and hold, metrics on known series
├── data/prices.csv        # data snapshot used by the notebook
├── figures/               # PNG charts used by the README
├── docs/design.md         # this document
├── pyproject.toml, uv.lock, .python-version
└── .gitignore             # .venv, .ipynb_checkpoints, .DS_Store
```

**README in 2 minutes:** the question in one line; the answer in 3 bullets; the 3–4 charts that
carry the answer (growth of $1, strategy vs buy and hold, advantage vs fee, out-of-sample
result); then method, limitations and "not investment advice"; then how to run it.

## 9. Environment

- **uv** (from github.com/astral-sh/uv, single binary, checksum verified) installs a recent
  Python and the project environment inside the folder, without administrator rights.
- Python: the newest version for which all libraries have ready-made packages (3.14 expected).
  Note: the project was built with Python 3.15.2 (see `.python-version`).
- Libraries: pandas, numpy, matplotlib, yfinance, jupyterlab, pytest. Nothing else unless needed.

## 10. Working method and publishing

- Built step by step; after each step Lucas gets a short explanation in Spanish of what the code
  does and why. Code, comments, notebook and README are in English.
- Commits signed with Lucas's GitHub private (noreply) address, as in the website repository.
- When finished: create the public repository, push, then update the website's Projects card
  (title, description, remove "Coming soon", add a "View code" link to the repository) and
  publish the website with `git push`.

## 11. Left to the builder

- Exact chart styling (clear and readable; consistent colours per asset).
- Function names and signatures in `backtest.py`, and how the notebook is split into sections.
- Fallback data source (e.g. Stooq) only if Yahoo fails for an asset; note it in the README.
- Licence file (MIT is a sensible default for a public portfolio project).

## 12. Interactive results page (added 10 Dec 2026, approved)

**Why.** GitHub shows the README and the notebook as still images; Lucas wants visitors to be able
to explore the charts with the pointer. GitHub strips scripts, so the interactive version is a web
page served by GitHub Pages at `lukitukixx.github.io/trading-vs-buy-and-hold/`. The README keeps its
PNG figures for the 2-minute read and links to the page.

**What the page shows** (English, same order as the README):
- The question and a short form of the answer.
- Growth of $1 (buy and hold, no fee): the five assets on a log scale; hovering shows every asset's
  value on that date; clicking a legend entry hides or shows an asset.
- Strategy vs buy and hold (0.10% fee): one asset at a time, chosen with buttons; shaded bands mark
  the spells in cash; hovering shows both values and whether the crossover was invested.
- What fees do: a slider with the five computed fee levels (0%, 0.05%, 0.10%, 0.25%, 0.50%); bars of
  the return gap per asset animate as it moves; a small table gives return, Sharpe, worst fall and
  trades for both strategies at that fee.
- Out of sample: one row per asset with the three strategies as markers (as in the PNG); hover for
  the values; a switch between return and Sharpe.
- Method and limitations in short, "not investment advice", links to the README, notebook and code.

**Rules.**
- Every number on the page comes from the project's own functions: a small module builds a data
  file (`docs/data.json`) from the same results the notebook shows, and a notebook cell writes it.
  The page only draws; it does not recalculate results. Tests check the data file against the
  result tables.
- Nothing is interpolated: the fee slider has only the five computed levels.
- Look: matches Lucas's website (dark background, glass cards, accent `#A9C1FF`, system font).
  Asset colours are the dark-surface steps of the same five hues the PNGs use, validated for the
  dark surface. Motion only answers the visitor (hover, slider, buttons) and is off under
  `prefers-reduced-motion`.
- Charts use Chart.js 4, loaded at a pinned version from the jsDelivr CDN. If it fails to load, the
  page still shows its text and links to the README figures.

**Approaches considered.** (a) This page on GitHub Pages — chosen: real interaction, on Lucas's own
domain, numbers generated by the project. (b) Interactive charts inside the notebook, viewed on
nbviewer — GitHub would show those cells blank and the result would live on a third-party site.
(c) Animated GIFs in the README — they move but cannot be explored.

**Hosting.** GitHub Pages from the `docs/` folder of `main` (with `.nojekyll`); the repository's
website field and Lucas's website card link to the page.

**Left to the builder.** Page layout details, exact chart options, the module's function names.
