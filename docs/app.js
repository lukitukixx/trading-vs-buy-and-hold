/*
  app.js: draws the four interactive charts with Chart.js.

  Every number comes from data.json, which the notebook writes with
  site_data.py. This file only formats and draws: it computes no returns,
  ratios or gaps of its own, so the page always matches the README.
*/

// ---------- Colours (same hues as the README figures, stepped for a dark page) ----------

const COLORS = {
  SPY: "#338ced",
  URTH: "#e76624",
  QQQ: "#00a888",
  GLD: "#d28e05",
  "BTC-USD": "#e24d8b",
};
const HOLD = "#959DB1"; // buy and hold: neutral grey
const INK = "#F3F5FB"; // main text
const INK_2 = "#C4CAD9"; // secondary text
const GRID = "rgba(255, 255, 255, 0.08)";
const ZERO_LINE = "rgba(255, 255, 255, 0.45)";
const CASH_BAND = "rgba(255, 255, 255, 0.07)";
const CROSSHAIR = "rgba(255, 255, 255, 0.35)";
const SURFACE = "#12162a"; // fill of hollow markers: the chart panel's colour

// ---------- Formatting helpers ----------

const toTime = (iso) => Date.parse(`${iso}T00:00:00Z`); // "2016-12-01" -> milliseconds (UTC)
const day = (ms) =>
  new Date(ms).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const minus = (x) => (x < 0 ? "−" : ""); // a real minus sign, not a hyphen
const percent = (x, digits = 1) => `${minus(x)}${Math.abs(x * 100).toFixed(digits)}%`;
const dollars = (x) => (x >= 10 ? `$${x.toFixed(0)}` : `$${x.toFixed(2)}`);
const signed = (x, digits = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(digits)}`;
const feeLabel = (fee) => (fee === 0 ? "0%" : `${(fee * 100).toFixed(2)}%`);
const isNarrow = () => window.matchMedia("(max-width: 600px)").matches;

// ---------- Shared chart pieces ----------

// A thin vertical line under the pointer, so readers aim at a date, not at a line.
const crosshair = {
  id: "crosshair",
  afterDatasetsDraw(chart) {
    const active = chart.tooltip?.getActiveElements?.() ?? [];
    if (!active.length) return;
    const { ctx, chartArea } = chart;
    const x = active[0].element.x;
    ctx.save();
    ctx.strokeStyle = CROSSHAIR;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x, chartArea.top);
    ctx.lineTo(x, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
};

// Shaded bands for the spells in cash; the spells come from options.plugins.cashBands.
const cashBands = {
  id: "cashBands",
  beforeDatasetsDraw(chart, _args, options) {
    const { ctx, chartArea, scales } = chart;
    ctx.save();
    ctx.fillStyle = CASH_BAND;
    for (const [from, to] of options.spells ?? []) {
      const left = scales.x.getPixelForValue(from);
      const right = scales.x.getPixelForValue(to);
      if (right > left) ctx.fillRect(left, chartArea.top, right - left, chartArea.bottom - chartArea.top);
    }
    ctx.restore();
  },
};

// X axis of dates (stored as milliseconds), with one tick per year (two on phones).
function yearAxis(min, max) {
  return {
    type: "linear",
    min,
    max,
    grid: { display: false },
    border: { color: GRID },
    afterBuildTicks(axis) {
      const step = isNarrow() ? 2 : 1;
      const first = new Date(min).getUTCFullYear() + 1;
      const ticks = [];
      for (let year = first; Date.UTC(year, 0, 1) <= max; year += step) ticks.push({ value: Date.UTC(year, 0, 1) });
      axis.ticks = ticks;
    },
    ticks: { callback: (value) => new Date(value).getUTCFullYear(), maxRotation: 0 },
  };
}

// Log-scale dollar axis with round ticks ($1, $2, $5, $10, ...).
const dollarAxis = () => ({
  type: "logarithmic",
  grid: { color: GRID },
  border: { display: false },
  afterBuildTicks(axis) {
    axis.ticks = [0.5, 1, 2, 5, 10, 20, 50, 100, 200]
      .filter((value) => value >= axis.min && value <= axis.max)
      .map((value) => ({ value }));
  },
  ticks: { callback: (value) => `$${value}` },
});

// Tooltip rows: a short line in the series colour, then "value  name".
const lineTooltip = (extra = {}) => ({
  usePointStyle: true,
  callbacks: {
    title: (items) => day(items[0].parsed.x),
    label: (item) => `${dollars(item.parsed.y)}  ${item.dataset.label}`,
    labelPointStyle: () => ({ pointStyle: "line", rotation: 0 }),
    ...extra,
  },
});

function setDefaults() {
  const d = Chart.defaults;
  d.color = INK_2;
  d.font.family = getComputedStyle(document.body).fontFamily;
  d.font.size = 13;
  d.borderColor = GRID;
  d.maintainAspectRatio = false;
  d.elements.line.borderWidth = 2;
  d.elements.point.radius = 0;
  d.elements.point.hoverRadius = 4;
  Object.assign(d.plugins.tooltip, {
    backgroundColor: "rgba(8, 11, 22, 0.96)",
    borderColor: "rgba(255, 255, 255, 0.18)",
    borderWidth: 1,
    padding: 10,
    titleColor: INK_2,
    bodyColor: INK,
    titleFont: { weight: "500" },
    bodyFont: { weight: "600" },
    boxPadding: 6,
  });
  Object.assign(d.plugins.legend.labels, { color: INK_2, usePointStyle: true, padding: 14 });
  // Visitors who asked their system for less motion get none.
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) d.animation = false;
}

// ---------- Chart 1: growth of $1 ----------

function growthChart(data) {
  const { dates, series } = data.growth;
  const times = dates.map(toTime);
  const datasets = Object.entries(data.meta.assets).map(([ticker, name]) => ({
    label: name,
    data: series[ticker].map((y, i) => ({ x: times[i], y })),
    borderColor: COLORS[ticker],
    backgroundColor: COLORS[ticker],
    pointStyle: "line",
  }));
  new Chart(document.getElementById("growth-chart"), {
    type: "line",
    data: { datasets },
    plugins: [crosshair],
    options: {
      parsing: false,
      normalized: true,
      // All five series share one calendar, so "index" finds every asset's value on the hovered day.
      interaction: { mode: "index", intersect: false },
      scales: { x: yearAxis(times[0], times.at(-1)), y: dollarAxis() },
      plugins: {
        legend: { position: "top", align: "start", labels: { pointStyle: "line" } },
        tooltip: { ...lineTooltip(), itemSort: (a, b) => b.parsed.y - a.parsed.y },
      },
    },
  });
}

// ---------- Chart 2: crossover vs buy and hold, one asset at a time ----------

function strategyChart(data) {
  const names = data.meta.assets;
  let spells = []; // [from, to] in milliseconds, for the asset on screen
  const inCash = (t) => spells.some(([from, to]) => t > from && t <= to);

  const chart = new Chart(document.getElementById("strategy-chart"), {
    type: "line",
    data: {
      datasets: [
        { label: "Crossover 50/200", data: [], pointStyle: "line" },
        { label: "Buy and hold", data: [], borderColor: HOLD, backgroundColor: HOLD, pointStyle: "line" },
      ],
    },
    plugins: [cashBands, crosshair],
    options: {
      parsing: false,
      normalized: true,
      interaction: { mode: "index", intersect: false },
      scales: { x: yearAxis(0, 1), y: dollarAxis() },
      plugins: {
        cashBands: { spells: [] },
        legend: { position: "top", align: "start", labels: { pointStyle: "line" } },
        tooltip: lineTooltip({ footer: (items) => (inCash(items[0].parsed.x) ? "Crossover in cash" : "Crossover invested") }),
      },
    },
  });

  function show(ticker) {
    const curve = data.strategies[ticker];
    const times = curve.dates.map(toTime);
    const [crossover, hold] = chart.data.datasets;
    crossover.data = curve.crossover.map((y, i) => ({ x: times[i], y }));
    crossover.borderColor = crossover.backgroundColor = COLORS[ticker];
    hold.data = curve.buy_and_hold.map((y, i) => ({ x: times[i], y }));
    spells = curve.cash.map(([from, to]) => [toTime(from), toTime(to)]);
    chart.options.plugins.cashBands.spells = spells;
    Object.assign(chart.options.scales.x, yearAxis(times[0], times.at(-1)));
    chart.update();
    for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.ticker === ticker));
  }

  // One button per asset, with a dot in the asset's colour.
  const holder = document.getElementById("strategy-assets");
  const buttons = Object.entries(names).map(([ticker, name]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pill";
    button.dataset.ticker = ticker;
    const dot = document.createElement("span");
    dot.className = "swatch";
    dot.style.background = COLORS[ticker];
    button.append(dot, document.createTextNode(name));
    button.addEventListener("click", () => show(ticker));
    holder.append(button);
    return button;
  });
  show(Object.keys(names)[0]);
}

// ---------- Chart 3: what fees do ----------

function feeChart(data) {
  const names = data.meta.assets;
  const tickers = Object.keys(names);
  const { fees, rows, gap_pp: gaps } = data.fees;
  const slider = document.getElementById("fee-slider");
  const output = document.getElementById("fee-output");
  const body = document.getElementById("fee-table");

  slider.max = String(fees.length - 1);
  slider.value = String(Math.max(fees.indexOf(data.meta.headline_fee), 0));
  document.getElementById("fee-scale").replaceChildren(
    ...fees.map((fee) => Object.assign(document.createElement("span"), { textContent: feeLabel(fee) })),
  );

  // Keep the axis fixed across fees, so the bars visibly grow as the fee rises.
  const all = Object.values(gaps).flat();
  const yMin = Math.floor(Math.min(0, ...all) - 0.5); // whole numbers, with a little room below
  const yMax = Math.max(0, Math.ceil(Math.max(...all)));

  const chart = new Chart(document.getElementById("fee-chart"), {
    type: "bar",
    data: {
      // On phones each name goes on two lines ("Nasdaq" / "100") so the labels do not overlap.
      labels: tickers.map((t) => names[t]),
      datasets: [
        {
          label: "Return gap",
          data: [],
          backgroundColor: tickers.map((t) => COLORS[t]),
          hoverBackgroundColor: tickers.map((t) => COLORS[t]),
          hoverBorderColor: INK,
          hoverBorderWidth: 2,
          borderRadius: 4,
          maxBarThickness: 64,
        },
      ],
    },
    options: {
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          // Re-checked on every resize: on phones each name goes on two lines ("Nasdaq" / "100").
          ticks: {
            maxRotation: 0,
            autoSkip: false,
            callback: (_, i) => (isNarrow() ? names[tickers[i]].split(" ") : names[tickers[i]]),
          },
        },
        y: {
          min: yMin,
          max: yMax,
          border: { display: false },
          grid: { color: (ctx) => (ctx.tick.value === 0 ? ZERO_LINE : GRID) },
          ticks: { callback: (value) => `${signed(value, 0)} pp` },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          callbacks: { label: (item) => `${signed(item.parsed.y, 2)} pp a year vs buy and hold` },
        },
      },
    },
  });

  // One cell holds both strategies: "10.4% / 14.6%" (on phones, one above the other).
  const cell = (crossover, hold) => {
    const td = document.createElement("td");
    const span = (className, text) => Object.assign(document.createElement("span"), { className, textContent: text });
    td.append(span("cross", crossover), span("sep", " / "), span("hold", hold));
    return td;
  };

  function show(index) {
    const fee = fees[index];
    output.textContent = feeLabel(fee);
    slider.setAttribute("aria-valuetext", `${feeLabel(fee)} per trade`);
    chart.data.datasets[0].data = tickers.map((t) => gaps[t][index]);
    chart.update();

    body.replaceChildren(
      ...tickers.map((ticker) => {
        const pick = (strategy) => rows.find((r) => r.asset === ticker && r.fee === fee && r.strategy === strategy);
        const cross = pick("Crossover");
        const hold = pick("Buy and hold");
        const row = document.createElement("tr");
        const name = document.createElement("th");
        name.scope = "row";
        name.textContent = names[ticker];
        row.append(
          name,
          cell(percent(cross.cagr), percent(hold.cagr)),
          cell(cross.sharpe.toFixed(2), hold.sharpe.toFixed(2)),
          cell(percent(cross.max_drawdown), percent(hold.max_drawdown)),
          cell(String(cross.trades), String(hold.trades)),
        );
        return row;
      }),
    );
  }

  slider.addEventListener("input", () => show(Number(slider.value)));
  show(Number(slider.value));
}

// ---------- Chart 4: out of sample ----------

function outOfSampleChart(data) {
  const names = data.meta.assets;
  const tickers = Object.keys(names);
  const { strategies, rows } = data.out_of_sample;
  const lane = (k) => (k - (strategies.length - 1) / 2) * 0.25; // keeps equal values from hiding each other
  let measure = "cagr";

  // Buy and hold: grey diamond. First crossover: filled circle. Tuned crossover: hollow circle.
  const style = (k, ticker) =>
    k === 0
      ? { fill: HOLD, stroke: SURFACE, shape: "rectRot" }
      : { fill: k === 1 ? COLORS[ticker] : SURFACE, stroke: COLORS[ticker], shape: "circle" };

  const datasets = strategies.map((strategy, k) => {
    const mine = rows.filter((r) => r.strategy === strategy);
    return {
      label: strategy,
      data: [],
      rowsData: mine,
      pointStyle: style(k, "SPY").shape,
      pointRadius: k === 0 ? 8 : 7, // a diamond looks smaller than a circle of the same radius
      pointHoverRadius: k === 0 ? 10 : 9,
      pointHitRadius: 12,
      pointBorderWidth: 2,
      pointBackgroundColor: mine.map((r) => style(k, r.asset).fill),
      pointBorderColor: mine.map((r) => style(k, r.asset).stroke),
      // The hovered marker keeps its fill and gets a light ring, so it visibly responds.
      pointHoverBackgroundColor: mine.map((r) => style(k, r.asset).fill),
      pointHoverBorderColor: INK,
      showLine: false,
    };
  });

  const format = (x) => (measure === "cagr" ? percent(x) : x.toFixed(2));

  const chart = new Chart(document.getElementById("oos-chart"), {
    type: "scatter",
    data: { datasets },
    options: {
      interaction: { mode: "nearest", intersect: true },
      scales: {
        y: {
          type: "linear",
          min: -0.6,
          max: tickers.length - 0.4,
          reverse: true,
          border: { display: false },
          grid: { color: GRID },
          afterBuildTicks(axis) {
            axis.ticks = tickers.map((_, i) => ({ value: i }));
          },
          ticks: { callback: (value) => names[tickers[value]] ?? "", color: INK },
        },
        x: {
          border: { display: false },
          grid: { color: (ctx) => (ctx.tick.value === 0 ? ZERO_LINE : GRID) },
          ticks: { callback: (value) => (measure === "cagr" ? percent(value, 0) : value.toFixed(1)) },
        },
      },
      plugins: {
        legend: {
          position: "top",
          align: "start",
          labels: {
            // Show the three marker shapes in neutral grey: colour here means the asset, not the strategy.
            generateLabels: (c) =>
              c.data.datasets.map((ds, i) => ({
                text: ds.label,
                pointStyle: i === 0 ? "rectRot" : "circle",
                fillStyle: i === 2 ? SURFACE : HOLD,
                strokeStyle: HOLD,
                lineWidth: 2,
                fontColor: INK_2,
                hidden: !c.isDatasetVisible(i),
                datasetIndex: i,
              })),
          },
        },
        tooltip: {
          displayColors: false,
          callbacks: {
            title: (items) => names[items[0].raw.asset],
            label: (item) => `${format(item.parsed.x)}  ${item.dataset.label}`,
          },
        },
      },
    },
  });

  function show(next) {
    measure = next;
    chart.data.datasets.forEach((ds, k) => {
      ds.data = ds.rowsData.map((r) => ({ x: r[measure], y: tickers.indexOf(r.asset) + lane(k), asset: r.asset }));
    });
    chart.update();
    for (const button of document.querySelectorAll("#oos-measure .pill")) {
      button.setAttribute("aria-pressed", String(button.dataset.measure === measure));
    }
  }

  for (const button of document.querySelectorAll("#oos-measure .pill")) {
    button.addEventListener("click", () => show(button.dataset.measure));
  }
  show(measure);
}

// ---------- Text that depends on the data (periods, fee) ----------

function fillText(meta) {
  const { start, end, test_start: testStart, headline_fee: fee } = meta;
  const trainEnd = toTime(testStart) - 86400000; // the day before the test period
  const fill = (selector, text) => document.querySelectorAll(selector).forEach((el) => (el.textContent = text));
  fill("[data-period]", `${day(toTime(start))} to ${day(toTime(end))}`);
  fill("[data-train]", `${day(toTime(start))} to ${day(trainEnd)}`);
  fill("[data-test]", `${day(toTime(testStart))} to ${day(toTime(end))}`);
  fill("[data-fee]", feeLabel(fee));
}

// ---------- If something fails to load, say so in each chart's place ----------

function showFallback() {
  for (const box of document.querySelectorAll(".chart-box")) {
    const message = document.createElement("p");
    message.className = "chart-fallback";
    const link = Object.assign(document.createElement("a"), {
      href: "https://github.com/lukitukixx/trading-vs-buy-and-hold#the-evidence",
      textContent: "The same results are in the README.",
    });
    message.append("The interactive chart could not load. ", link);
    box.replaceChildren(message);
  }
  for (const part of document.querySelectorAll(".controls, .table-wrap")) part.hidden = true;
}

async function main() {
  let data;
  try {
    const response = await fetch("data.json");
    if (!response.ok) throw new Error(`data.json: HTTP ${response.status}`);
    data = await response.json();
  } catch (error) {
    console.error(error);
    return showFallback();
  }
  fillText(data.meta); // the text is right even if the charts cannot be drawn
  if (!window.Chart) return showFallback(); // the chart library did not load
  setDefaults();
  growthChart(data);
  strategyChart(data);
  feeChart(data);
  outOfSampleChart(data);
}

main();
