"""Builds an interactive HTML dashboard from the optimal-dispatch DataFrame (disp_df)."""
import json
import sys

import pandas as pd
from plotly.offline import get_plotlyjs

DT = 0.5  # hours per settlement period
WINDOW_OPTIONS = (2, 3, 4, 5)
DEFAULT_WINDOW_DAYS = 3

SERIES_COLS = {
    'm1_price': 2, 'm2_price': 2, 'm3_price': 2,
    'stg_ch': 4, 'stg_dch': 4, 'soc': 4,
    'stg_ch_m1': 4, 'stg_ch_m2': 4, 'stg_ch_m3': 4,
    'stg_dch_m1': 4, 'stg_dch_m2': 4, 'stg_dch_m3': 4,
    'm1_revenue': 3, 'm2_revenue': 3, 'm3_revenue': 3,
}
OPTIONAL_COLS = {'stg_er': 6, 'cycles': 7}


def _payload(disp_df):
    """Packs disp_df into the compact JSON structure the dashboard page reads."""
    df = disp_df.copy()
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.sort_values('timestamp').reset_index(drop=True)
    df['date'] = df['timestamp'].dt.strftime('%Y-%m-%d')

    data = {'t': df['timestamp'].dt.strftime('%Y-%m-%d %H:%M').tolist()}
    for col, dp in {**SERIES_COLS, **OPTIONAL_COLS}.items():
        if col in df:
            data[col] = df[col].fillna(0).round(dp).tolist()

    daily = df.groupby('date')[['m1_revenue', 'm2_revenue', 'm3_revenue']].sum().round(2)
    data['daily'] = {'date': daily.index.tolist(),
                     'm1': daily['m1_revenue'].tolist(),
                     'm2': daily['m2_revenue'].tolist(),
                     'm3': daily['m3_revenue'].tolist()}

    windows = []
    if {'sim_window', 'stg_er', 'cycles'} <= set(df.columns):
        for w, d in df.groupby('sim_window'):
            windows.append({
                'w': int(w) + 1,
                'start': d['date'].iloc[0],
                'end': d['date'].iloc[-1],
                'days': int(d['date'].nunique()),
                'cycles': round(float(d['cycles'].sum()), 3),
                'stg_er': round(float(d['stg_er'].iloc[0]), 6),
                'm1': round(float(d['m1_revenue'].sum()), 2),
                'm2': round(float(d['m2_revenue'].sum()), 2),
                'm3': round(float(d['m3_revenue'].sum()), 2),
            })
    data['windows'] = windows

    rev = {m: float(df[f'{m}_revenue'].sum()) for m in ('m1', 'm2', 'm3')}
    data['kpi'] = {
        'start': df['date'].iloc[0], 'end': df['date'].iloc[-1], 'days': int(df['date'].nunique()),
        'rev': rev, 'rev_total': sum(rev.values()),
        'discharged': float(df['stg_dch'].sum() * DT),
        'cycles': float(df['cycles'].sum()) if 'cycles' in df else None,
        'er_first': windows[0]['stg_er'] if windows else None,
        'er_last': windows[-1]['stg_er'] if windows else None,
    }
    return data


def build_dashboard(disp_df, out_path="dispatch_dashboard.html", window_days=DEFAULT_WINDOW_DAYS):
    """Writes a self-contained HTML dashboard for disp_df and returns its path."""
    payload = json.dumps(_payload(disp_df), separators=(',', ':')).replace('</', '<\\/')
    options = "".join(f'<option value="{d}"{" selected" if d == window_days else ""}>{d} days</option>'
                      for d in WINDOW_OPTIONS)
    # plotly.js is embedded rather than loaded from a CDN so the page works offline and behind proxies
    page = (TEMPLATE.replace('__WINDOW_OPTIONS__', options)
                    .replace('__DATA__', payload)
                    .replace('__PLOTLYJS__', get_plotlyjs()))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(page)
    return out_path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BESS Dispatch Dashboard</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<script>__PLOTLYJS__</script>
<style>
  :root {
    --bg: #f3f5f8; --card: #ffffff; --border: #e3e7ee; --text: #0f172a; --muted: #64748b;
    --accent: #2563eb; --pos: #16a34a; --neg: #dc2626;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text);
         font-family: 'Inter', 'Segoe UI', Arial, sans-serif; font-size: 14px; }
  .page { max-width: 1280px; margin: 0 auto; padding: 24px 16px 40px; }
  header { display: flex; justify-content: space-between; align-items: flex-end; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  header h1 { font-size: 22px; margin: 0 0 4px; letter-spacing: -0.01em; }
  header p { margin: 0; color: var(--muted); font-size: 13px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px;
          box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); }
  .card h2 { font-size: 14px; margin: 0; }
  .card .sub { color: var(--muted); font-size: 12.5px; margin-top: 2px; }
  .card-head { padding: 14px 18px 0; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { padding: 14px 16px; }
  .kpi .label { color: var(--muted); font-size: 12px; font-weight: 500; }
  .kpi .value { font-size: 22px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .kpi .note { color: var(--muted); font-size: 12px; margin-top: 2px; }
  .kpi .swatch { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; vertical-align: 0; }
  .controls { display: flex; align-items: center; flex-wrap: wrap; gap: 14px 22px; padding: 14px 18px;
              position: sticky; top: 8px; z-index: 5; margin-bottom: 16px; }
  .group { display: flex; align-items: center; gap: 8px; }
  .group label { color: var(--muted); font-size: 12.5px; font-weight: 600; }
  input[type=date], select, button {
    font: inherit; font-size: 13.5px; color: var(--text); background: #f8fafc;
    border: 1px solid var(--border); border-radius: 8px; padding: 7px 10px; }
  button { cursor: pointer; font-weight: 600; padding: 7px 12px; }
  button:hover { border-color: var(--accent); color: var(--accent); background: #fff; }
  input:focus, select:focus, button:focus-visible { outline: 2px solid rgba(37, 99, 235, .25); border-color: var(--accent); }
  .summary { margin-left: auto; display: flex; gap: 18px; flex-wrap: wrap; color: var(--muted); font-size: 12.5px; }
  .summary b { color: var(--text); font-size: 14px; font-variant-numeric: tabular-nums; }
  .chart { width: 100%; }
  .section { margin-bottom: 16px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  @media (max-width: 900px) { .grid2 { grid-template-columns: 1fr; } .summary { margin-left: 0; } }
  .hint { color: var(--muted); font-size: 12px; }
</style>
</head>
<body>
<div class="page">
  <header>
    <div>
      <h1>BESS Optimal Dispatch</h1>
      <p id="period"></p>
    </div>
    <span class="hint">Click any bar in the overview or window charts to jump to that date.</span>
  </header>

  <div class="kpis" id="kpis"></div>

  <div class="card section">
    <div class="card-head">
      <h2>Daily net revenue, full horizon</h2>
      <div class="sub">Stacked by market. The shaded band is the period shown in the detail charts below.</div>
    </div>
    <div id="nav-chart" class="chart"></div>
  </div>

  <div class="card controls">
    <div class="group">
      <button id="prev" title="Previous period">&larr;</button>
      <label for="start-date">Start</label>
      <input type="date" id="start-date">
      <button id="next" title="Next period">&rarr;</button>
    </div>
    <div class="group">
      <label for="window-days">Show</label>
      <select id="window-days">__WINDOW_OPTIONS__</select>
    </div>
    <div class="summary" id="summary"></div>
  </div>

  <div id="error" class="card section"
       style="display:none; padding:12px 18px; color:var(--neg); border-color:#fecaca; background:#fef2f2"></div>

  <div class="card section">
    <div id="detail-chart" class="chart"></div>
  </div>

  <div class="grid2 section" id="study">
    <div class="card">
      <div class="card-head">
        <h2>4 &middot; Cycles and energy rating per simulation window</h2>
        <div class="sub">Bars: cycles performed (left axis). Line: energy rating used by each window (right axis).</div>
      </div>
      <div id="cycles-chart" class="chart"></div>
    </div>
    <div class="card">
      <div class="card-head">
        <h2>5 &middot; Net revenue per simulation window</h2>
        <div class="sub">Stacked by market. The dot marks the window's total.</div>
      </div>
      <div id="window-rev-chart" class="chart"></div>
    </div>
  </div>
</div>

<script>
const D = __DATA__;

const COL = { m1: '#2563eb', m2: '#f59e0b', m3: '#7c3aed', ch: '#dc2626', dch: '#16a34a',
              soc: '#0f172a', er: '#94a3b8', cyc: '#0ea5e9', net: '#0f172a' };
const MARKETS = [['m1', 'Market 1'], ['m2', 'Market 2'], ['m3', 'Market 3']];
const PERIOD_MS = 30 * 60 * 1000;
const CONFIG = { responsive: true, displaylogo: false,
                 modeBarButtonsToRemove: ['select2d', 'lasso2d', 'autoScale2d'] };
const BASE = {
  font: { family: 'Inter, Segoe UI, Arial, sans-serif', size: 12, color: '#334155' },
  paper_bgcolor: '#ffffff', plot_bgcolor: '#ffffff',
  hoverlabel: { font: { family: 'Inter, Segoe UI, Arial, sans-serif', size: 12 }, bordercolor: '#e3e7ee' },
};
const AX = { gridcolor: '#eef1f5', linecolor: '#cbd5e1', zeroline: false, ticks: 'outside',
             tickcolor: '#cbd5e1', automargin: true };
const ZERO = { zeroline: true, zerolinecolor: '#64748b', zerolinewidth: 1.2 };

const gbp = v => (v < 0 ? '−' : '') + '£' + Math.abs(v).toLocaleString('en-GB', { maximumFractionDigits: 0 });
const num = (v, d = 1) => v.toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d });
const sum = a => a.reduce((s, v) => s + v, 0);
const nz = a => a.map(v => (Math.abs(v) > 1e-6 ? v : null));
const neg = a => a.map(v => (Math.abs(v) > 1e-6 ? -v : null));

function lowerBound(arr, key) {
  let lo = 0, hi = arr.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (arr[mid] < key) lo = mid + 1; else hi = mid; }
  return lo;
}
function addDays(dateStr, n) {
  const d = new Date(dateStr + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
function panelTitle(text, y) {
  return { text, x: 0, xref: 'paper', xanchor: 'left', y, yref: 'paper', yanchor: 'bottom', yshift: 8,
           showarrow: false, align: 'left', font: { size: 13.5, color: '#0f172a' } };
}
function legendAt(y) {
  return { orientation: 'h', x: 1, xanchor: 'right', y, yanchor: 'bottom', bgcolor: 'rgba(0,0,0,0)',
           font: { size: 11.5 } };
}

// ---------------------------------------------------------------- KPI tiles
function renderKpis() {
  const k = D.kpi;
  document.getElementById('period').textContent =
    `${k.start} to ${k.end} · ${k.days} days · ${D.windows.length || '—'} simulation windows`;
  const tiles = [
    ['Total net revenue', gbp(k.rev_total), `${gbp(k.rev_total / k.days)} per day`],
    ...MARKETS.map(([m, name]) => [
      `<span class="swatch" style="background:${COL[m]}"></span>${name}`, gbp(k.rev[m]),
      `${num(100 * k.rev[m] / k.rev_total, 1)}% of total`]),
    ['Energy discharged', num(k.discharged, 0) + ' MWh', 'delivered to markets'],
  ];
  if (k.cycles !== null) tiles.push(['Cycles performed', num(k.cycles, 0), `${num(k.cycles / k.days, 2)} per day`]);
  if (k.er_first !== null) tiles.push(['Energy rating', `${num(k.er_last, 3)} MWh`,
    `from ${num(k.er_first, 3)} MWh (−${num(100 * (1 - k.er_last / k.er_first), 2)}%) by final window`]);
  document.getElementById('kpis').innerHTML = tiles.map(([l, v, n]) =>
    `<div class="card kpi"><div class="label">${l}</div><div class="value">${v}</div><div class="note">${n}</div></div>`
  ).join('');
}

// ---------------------------------------------------------------- overview navigator
const navDiv = document.getElementById('nav-chart');
function renderNavigator() {
  const d = D.daily;
  const net = d.date.map((_, i) => d.m1[i] + d.m2[i] + d.m3[i]);
  const traces = MARKETS.map(([m, name]) => ({
    type: 'bar', x: d.date, y: d[m], name, marker: { color: COL[m] },
    hovertemplate: `${name}: %{y:,.0f} £<extra></extra>`,
  }));
  traces.push({ type: 'scatter', mode: 'lines', x: d.date, y: net, name: 'Net', line: { color: COL.net, width: 1 },
                hovertemplate: 'Net: %{y:,.0f} £<extra></extra>' });
  const layout = Object.assign({}, BASE, {
    height: 230, margin: { l: 64, r: 16, t: 34, b: 36 }, barmode: 'relative', bargap: 0.1,
    hovermode: 'x unified', showlegend: true, legend: legendAt(1),
    xaxis: Object.assign({}, AX, { type: 'date' }),
    yaxis: Object.assign({}, AX, ZERO, { title: { text: '£ / day' }, tickformat: ',.0f' }),
  });
  Plotly.newPlot(navDiv, traces, layout, CONFIG);
  navDiv.on('plotly_click', ev => jumpTo(String(ev.points[0].x).slice(0, 10)));
}
function highlightNavigator(start, end) {
  Plotly.relayout(navDiv, { shapes: [{
    type: 'rect', xref: 'x', yref: 'paper', x0: start, x1: end, y0: 0, y1: 1,
    fillcolor: 'rgba(37,99,235,0.12)', line: { color: 'rgba(37,99,235,0.6)', width: 1 }, layer: 'below',
  }] });
}

// ---------------------------------------------------------------- detail charts 1-3 (shared timeline)
const detailDiv = document.getElementById('detail-chart');
function renderDetail(i0, i1, start, end) {
  const t = D.t.slice(i0, i1);
  const s = k => D[k].slice(i0, i1);
  const period = { xperiod: PERIOD_MS, xperiodalignment: 'middle' };
  const traces = [];

  // 1. market-wise schedule: discharge stacked above zero, charge stacked below
  MARKETS.forEach(([m, name]) => {
    traces.push(Object.assign({ type: 'bar', x: t, y: nz(s('stg_dch_' + m)), name, legendgroup: m,
      marker: { color: COL[m] }, xaxis: 'x', yaxis: 'y', legend: 'legend',
      hovertemplate: `${name} discharge: %{y:.2f} MW<extra></extra>` }, period));
    traces.push(Object.assign({ type: 'bar', x: t, y: neg(s('stg_ch_' + m)), name: name + ' charge',
      legendgroup: m, showlegend: false, marker: { color: COL[m], opacity: 0.45 }, xaxis: 'x', yaxis: 'y',
      hovertemplate: `${name} charge: %{y:.2f} MW<extra></extra>` }, period));
  });

  // 2. market prices, drawn as steps since each price holds for its whole period
  MARKETS.forEach(([m, name]) => {
    traces.push({ type: 'scatter', mode: 'lines', x: t, y: s(m + '_price'),
      name: m === 'm3' ? name + ' (daily)' : name, line: { color: COL[m], width: 2, shape: 'hv' },
      xperiod: PERIOD_MS, xperiodalignment: 'start', xaxis: 'x2', yaxis: 'y2', legend: 'legend2',
      hovertemplate: `${name}: £%{y:.2f}/MWh<extra></extra>` });
  });

  // 3. BESS operation: charge below zero, discharge above, SoC on the right axis
  traces.push(Object.assign({ type: 'bar', x: t, y: neg(s('stg_ch')), name: 'Charge', marker: { color: COL.ch },
    xaxis: 'x3', yaxis: 'y3', legend: 'legend3', hovertemplate: 'Charge: %{y:.2f} MW<extra></extra>' }, period));
  traces.push(Object.assign({ type: 'bar', x: t, y: nz(s('stg_dch')), name: 'Discharge', marker: { color: COL.dch },
    xaxis: 'x3', yaxis: 'y3', legend: 'legend3', hovertemplate: 'Discharge: %{y:.2f} MW<extra></extra>' }, period));
  traces.push({ type: 'scatter', mode: 'lines', x: t, y: s('soc'), name: 'SoC',
    line: { color: COL.soc, width: 2.2 }, xperiod: PERIOD_MS, xperiodalignment: 'end',
    xaxis: 'x3', yaxis: 'y4', legend: 'legend3', hovertemplate: 'SoC: %{y:.2f} MWh<extra></extra>' });
  if (D.stg_er) {
    traces.push({ type: 'scatter', mode: 'lines', x: t, y: s('stg_er'), name: 'Energy rating',
      line: { color: COL.er, width: 1.5, dash: 'dash' }, xaxis: 'x3', yaxis: 'y4', legend: 'legend3',
      hovertemplate: 'Energy rating: %{y:.3f} MWh<extra></extra>' });
  }

  const range = [start + ' 00:00', end + ' 00:00'];
  const D1 = [0.70, 1], D2 = [0.385, 0.615], D3 = [0, 0.30];
  const layout = Object.assign({}, BASE, {
    height: 860, margin: { l: 70, r: 70, t: 44, b: 56 },
    barmode: 'relative', bargap: 0.08, hovermode: 'x unified',
    xaxis:  Object.assign({}, AX, { anchor: 'y',  type: 'date', fixedrange: true, showticklabels: false, range }),
    xaxis2: Object.assign({}, AX, { anchor: 'y2', type: 'date', fixedrange: true, showticklabels: false, range }),
    xaxis3: Object.assign({}, AX, { anchor: 'y3', type: 'date', fixedrange: true, range,
                                    tickformat: '%H:%M\n%a %d %b', title: { text: 'Time' } }),
    yaxis:  Object.assign({}, AX, ZERO, { domain: D1, title: { text: 'MW' } }),
    yaxis2: Object.assign({}, AX, { domain: D2, title: { text: '£/MWh' } }),
    yaxis3: Object.assign({}, AX, ZERO, { domain: D3, title: { text: 'MW' } }),
    yaxis4: Object.assign({}, AX, { overlaying: 'y3', anchor: 'x3', side: 'right', showgrid: false,
                                    tickmode: 'auto', rangemode: 'tozero', title: { text: 'SoC (MWh)' } }),
    legend: legendAt(D1[1]), legend2: legendAt(D2[1]), legend3: legendAt(D3[1]),
    annotations: [
      panelTitle('<b>1 · Market-wise BESS schedule</b>  <span style="color:#64748b">discharge ↑  charge ↓</span>', D1[1]),
      panelTitle('<b>2 · Market prices</b>', D2[1]),
      panelTitle('<b>3 · BESS operation</b>  <span style="color:#64748b">discharge ↑  charge ↓  · SoC on right axis</span>', D3[1]),
    ],
  });
  Plotly.purge(detailDiv);
  Plotly.newPlot(detailDiv, traces, layout, CONFIG).catch(showError);
}

function renderSummary(i0, i1) {
  const rev = sum(D.m1_revenue.slice(i0, i1)) + sum(D.m2_revenue.slice(i0, i1)) + sum(D.m3_revenue.slice(i0, i1));
  const items = [
    ['Net revenue', `<b style="color:${rev >= 0 ? 'var(--pos)' : 'var(--neg)'}">${gbp(rev)}</b>`],
    ['Discharged', `<b>${num(sum(D.stg_dch.slice(i0, i1)) * 0.5, 1)} MWh</b>`],
  ];
  if (D.cycles) items.push(['Cycles', `<b>${num(sum(D.cycles.slice(i0, i1)), 2)}</b>`]);
  document.getElementById('summary').innerHTML =
    '<span>In view:</span>' + items.map(([l, v]) => `<span>${l} ${v}</span>`).join('');
}

// ---------------------------------------------------------------- charts 4-5 (per simulation window)
function renderWindows() {
  const W = D.windows;
  if (!W.length) {
    document.getElementById('study').innerHTML = '<div class="card kpi hint">Per-window charts need the ' +
      '<code>sim_window</code>, <code>stg_er</code> and <code>cycles</code> columns written by main.py.</div>';
    return;
  }
  const x = W.map(w => 'W' + w.w);
  const cd = W.map(w => [w.start, w.end, w.days]);
  const when = '%{customdata[0]} to %{customdata[1]} (%{customdata[2]} days)';
  const small = { height: 340, margin: { l: 60, r: 70, t: 40, b: 40 }, hovermode: 'closest' };

  Plotly.newPlot('cycles-chart', [
    { type: 'bar', x, y: W.map(w => w.cycles), name: 'Cycles', marker: { color: COL.cyc }, customdata: cd,
      text: W.map(w => num(w.cycles, 0)), textposition: 'inside', insidetextanchor: 'end',
      textfont: { color: '#ffffff' },
      hovertemplate: `<b>%{x}</b> · ${when}<br>Cycles: %{y:.1f}<extra></extra>` },
    { type: 'scatter', mode: 'lines+markers', x, y: W.map(w => w.stg_er), name: 'Energy rating', yaxis: 'y2',
      line: { color: COL.soc, width: 2 }, marker: { size: 7 }, customdata: cd,
      hovertemplate: `<b>%{x}</b> · ${when}<br>Energy rating: %{y:.4f} MWh<extra></extra>` },
  ], Object.assign({}, BASE, small, {
    legend: legendAt(1),
    xaxis: Object.assign({}, AX, { type: 'category' }),
    yaxis: Object.assign({}, AX, { title: { text: 'Cycles' }, rangemode: 'tozero' }),
    yaxis2: Object.assign({}, AX, { overlaying: 'y', side: 'right', showgrid: false, tickformat: '.1f', tickmode: 'auto',
                                    rangemode: 'tozero', title: { text: 'Energy rating (MWh)' } }),
  }), CONFIG);

  const net = W.map(w => w.m1 + w.m2 + w.m3);
  const revTraces = MARKETS.map(([m, name]) => ({
    type: 'bar', x, y: W.map(w => w[m]), name, marker: { color: COL[m] }, customdata: cd,
    hovertemplate: `<b>%{x}</b> · ${when}<br>${name}: %{y:,.0f} £<extra></extra>` }));
  revTraces.push({ type: 'scatter', mode: 'markers', x, y: net, name: 'Net', customdata: cd,
    marker: { color: COL.net, size: 9, symbol: 'diamond' },
    hovertemplate: `<b>%{x}</b> · ${when}<br>Net: %{y:,.0f} £<extra></extra>` });
  Plotly.newPlot('window-rev-chart', revTraces, Object.assign({}, BASE, small, {
    barmode: 'relative', legend: legendAt(1),
    xaxis: Object.assign({}, AX, { type: 'category' }),
    yaxis: Object.assign({}, AX, ZERO, { title: { text: '£' }, tickformat: ',.0f' }),
  }), CONFIG);

  ['cycles-chart', 'window-rev-chart'].forEach(id =>
    document.getElementById(id).on('plotly_click', ev => jumpTo(W[ev.points[0].pointNumber].start)));
}

// ---------------------------------------------------------------- controls
const startEl = document.getElementById('start-date');
const daysEl = document.getElementById('window-days');
const firstDate = D.t[0].slice(0, 10);
const lastDate = D.t[D.t.length - 1].slice(0, 10);
startEl.min = firstDate; startEl.max = lastDate; startEl.value = firstDate;

function clampStart(dateStr) {
  const latest = addDays(lastDate, 1 - Number(daysEl.value));
  if (dateStr < firstDate) return firstDate;
  return dateStr > latest ? (latest < firstDate ? firstDate : latest) : dateStr;
}
const errorEl = document.getElementById('error');
function showError(err) {
  errorEl.textContent = 'Chart error: ' + (err && err.message ? err.message : err);
  errorEl.style.display = 'block';
  console.error(err);
}
function update() {
  try {
    errorEl.style.display = 'none';
    const start = clampStart(startEl.value || firstDate);
    startEl.value = start;
    const end = addDays(start, Number(daysEl.value));
    const i0 = lowerBound(D.t, start + ' 00:00');
    const i1 = lowerBound(D.t, end + ' 00:00');
    renderDetail(i0, i1, start, end);
    renderSummary(i0, i1);
    highlightNavigator(start, end);
  } catch (err) {
    showError(err);
  }
}
window.addEventListener('error', ev => showError(ev.error || ev.message));
window.addEventListener('unhandledrejection', ev => showError(ev.reason));
function jumpTo(dateStr) { startEl.value = dateStr; update(); detailDiv.scrollIntoView({ behavior: 'smooth' }); }
function step(dir) { startEl.value = addDays(startEl.value, dir * Number(daysEl.value)); update(); }

startEl.addEventListener('change', update);
daysEl.addEventListener('change', update);
document.getElementById('prev').addEventListener('click', () => step(-1));
document.getElementById('next').addEventListener('click', () => step(1));

if (typeof Plotly === 'undefined') {
  showError('The embedded Plotly library failed to load.');
} else {
  try { renderKpis(); renderNavigator(); renderWindows(); } catch (err) { showError(err); }
  update();
}
</script>
</body>
</html>
"""


if __name__ == "__main__":
    in_path = sys.argv[1] if len(sys.argv) > 1 else "Output.xlsx"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "dispatch_dashboard.html"

    from excel_processing import read_dispatch
    build_dashboard(read_dispatch(in_path), out_path)
    print(f"Dashboard written to {out_path}")
