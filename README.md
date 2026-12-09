# Do simple trading strategies beat buy and hold once you include commissions?

A classic trading rule (hold an asset while its 50-day moving average is above its 200-day average, sit in cash otherwise) tested against simply buying and holding. Five assets, ten years (1 Dec 2016 to 30 Nov 2026), a commission on every trade. The full analysis is in [`analysis.ipynb`](analysis.ipynb).

## The answer

**No, not in this test.** The crossover lost on return for all five assets. On risk-adjusted return it was roughly level on two and behind on three. It did soften the worst falls on three.

- **Return (CAGR): buy and hold won on all five assets, at every fee, even at 0%.** At a 0.10% fee per trade the crossover earned 1.7 to 4.2 percentage points a year less, for example S&P 500 10.4% vs 14.6% and Bitcoin 50.6% vs 54.7%.
- **Risk-adjusted return (Sharpe ratio): mixed and thin.** At the same fee the crossover was roughly level (slightly ahead) on the Nasdaq 100 (0.81 vs 0.80) and Bitcoin (0.97 vs 0.95), and behind on the S&P 500 (0.56 vs 0.71), MSCI World (0.49 vs 0.63) and gold (0.53 vs 0.59). Alongside that, it cut the worst fall from a peak on the Nasdaq 100 (−28.6% vs −35.1%), gold (−26.3% vs −34.9%) and Bitcoin (−65.3% vs −83.4%), but not on the S&P 500 or MSCI World.
- **Fees: there is no fee at which the crossover stops paying off on return, because it never paid off.** It traded only 9 to 19 times in ten years, so raising the fee from 0% to 0.50% widened the return gap by less than 1.5 percentage points a year. The real cost was time out of the market: 16% to 41% of days in cash.

Tuning the windows did not rescue it: the pair that scored best on 2016–2022 (50/150) did worse than 50/200 on the years after (mean Sharpe 0.594 vs 0.632, against 0.892 for buy and hold), and buy and hold was best on 4 of 5 assets.

## The evidence

![Growth of $1 invested in each asset, buy and hold](figures/growth_of_1.png)
*The assets themselves (buy and hold, no fees): $1 became $79 in Bitcoin, $6.1 in the Nasdaq 100, $3.9 in the S&P 500, $3.3 in MSCI World and $3.0 in gold.*

![Crossover strategy vs buy and hold, growth of $1 per asset](figures/strategy_vs_buy_and_hold.png)
*At a 0.10% fee the crossover (colour) ended below buy and hold (grey) on every asset; its flat stretches are the spells in cash.*

![Crossover minus buy and hold, return gap and Sharpe gap at each fee level](figures/advantage_vs_fee.png)
*From 0% to 0.50% fees the return gap stays below zero for every asset and widens only slowly; the Sharpe gap sits near zero for the Nasdaq 100 and Bitcoin and below zero for the rest.*

![Out-of-sample test: buy and hold, crossover 50/200 and tuned crossover 50/150](figures/out_of_sample.png)
*In the test years (2023 to Nov 2026) buy and hold (grey diamond) led on 4 of 5 assets; the tuned 50/150 pair (hollow) did worse than 50/200 (filled) on average; only on gold did the crossovers come out ahead.*

## How it works

- **Data.** Daily closing prices from Yahoo Finance, adjusted for splits and dividends: SPY (S&P 500), URTH (MSCI World), QQQ (Nasdaq 100), GLD (gold) and BTC-USD (Bitcoin). ETFs rather than indices, because an index cannot be bought and a commission only makes sense on something tradable. A snapshot in `data/prices.csv` makes every run give the same results.
- **Window.** 1 Dec 2016 to 30 Nov 2026. Prices start in January 2015 so the moving averages already exist on day one. Each asset keeps its own calendar: 252 trading days a year for the ETFs, 365 for Bitcoin.
- **The rule, with a one-day delay.** Hold the asset while its 50-day average close is above its 200-day average; otherwise hold cash. The signal uses day *t*'s close, which is only known after the market shuts, so the trade happens at the next close and first earns day *t*+2's return. A test checks that changing a future price never changes a past position.
- **Fees.** A fee proportional to the amount traded, at five levels: 0%, 0.05%, 0.10% (the headline), 0.25% and 0.50%. Buy and hold pays it once, to buy on day one; the crossover pays it on every entry and exit.
- **Cash.** Days out of the market earn the 13-week US Treasury bill rate (`^IRX`), which is also the risk-free rate in the Sharpe ratio.
- **Out-of-sample split.** Eleven window pairs (short 20, 50 or 100 days; long 100 to 250 days) are scored by their mean Sharpe across the five assets on a training period (Dec 2016 to Dec 2022). The winner is then judged on a test period (Jan 2023 to Nov 2026) that played no part in the choice.

## Limitations

- Taxes, bid-ask spreads and slippage beyond the flat fee are not modelled. ETF fund fees are already inside the prices.
- One strategy family, five assets and one ten-year period. A different decade, for example one with a long bear market, could give a different answer.
- Each result rests on a handful of trades, so a few well- or badly-timed signals move it a lot. The test period is under four years long.
- Where the window ends matters: gold's worst buy-and-hold fall (−34.9%) came in the last weeks of the window and the crossover moved to cash partway through it, so gold's smaller crossover drawdown and its out-of-sample win partly reflect that timing.

> **This is an educational analysis of historical data, not investment advice.**

## Run it yourself

Install [uv](https://docs.astral.sh/uv/), then:

```bash
git clone https://github.com/lukitukixx/trading-vs-buy-and-hold.git
cd trading-vs-buy-and-hold
uv sync                            # installs Python 3.15 and the locked libraries
uv run pytest                      # runs the 35 tests
uv run jupyter lab analysis.ipynb  # opens the notebook
```

The notebook reads the saved snapshot. To download fresh prices from Yahoo Finance and overwrite `data/prices.csv`:

```bash
uv run python -c "import backtest as bt; bt.save_prices(bt.download_prices())"
```

New data will change the numbers, so the results above match the saved snapshot, not a fresh download.

## Project layout

- `analysis.ipynb`: the full analysis, with outputs saved so GitHub shows tables and charts
- `backtest.py`: data download and checks, metrics, the crossover rule, the backtest with fees, the experiments
- `charts.py`: the charts and display tables used by the notebook
- `tests/test_backtest.py`: tests for look-ahead, fees, cash interest, buy and hold and the metrics
- `data/prices.csv`: the price snapshot the notebook reads
- `figures/`: the charts as PNG files (the four above and five more from the notebook)
- `docs/design.md`: the design written before the code
- `pyproject.toml`, `uv.lock`, `.python-version`: the environment
- `LICENSE`: MIT

---

By **Lucas Ramón Manzano** · [Website](https://lukitukixx.github.io) · [LinkedIn](https://www.linkedin.com/in/lucas-ram%C3%B3n-manzano-006161314/)
