/* Lenders Lens: the website.
 *
 * Runs entirely in the visitor's browser. It reads the small summary tables that the
 * Python scripts write to data/processed/ (copied to /data/ when Vercel builds the site)
 * and draws every page from them. The numbers follow the same rules as app.py.
 */

// ---------- Settings (the same numbers as app.py) ----------

const SITE_NAME = "Lenders Lens";
const SOURCE_URL = "https://data.sba.gov/dataset/7a-504-foia";
const FRED_URL = "https://fred.stlouisfed.org/series/DRTSCIS";
const CODE_URL = "https://github.com/j8reeves/credit-risk-lab";
const EMAIL = "reeves.457@osu.edu";
const LINKEDIN_URL = "https://www.linkedin.com/in/justinxreeves/";
const BLUE = "#0a84ff";
const ORANGE = "#ff9f0a";
const RECENT_START = 2010; // compare loans approved since the 2008 crisis
const MIN_LOANS = 1000; // leave smaller industries out of the comparison
const SMALL_SAMPLE = 50; // widen the risk search below this many loans
const MIN_SIMILAR = 30; // widen the lender search below this many loans
const MAP_MIN_LOANS = 100; // grey out states with fewer loans than this on the map
const TOP_LENDERS = 10;
const GAUGE_LIMIT = 80; // the bank survey has ranged from about -25 to 75
const SIZE_ORDER = ["Up to $50K", "$50K to $150K", "$150K to $350K", "$350K to $1M", "Over $1M"];
const PICKERS = ["State", "Industry", "Loan size"];
const PARAM = { State: "state", Industry: "industry", "Loan size": "size" };
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const PAGES = {
  "/": { title: SITE_NAME, render: homePage, wide: true },
  "/loan-risk": { title: "Loan Risk", render: riskPage },
  "/find-a-lender": { title: "Find a Lender", render: lendersPage },
  "/lender-profile": { title: "Lender Profiles", render: profilePage },
  "/lending-conditions": { title: "Lending Conditions", render: conditionsPage },
  "/methodology": { title: "Methodology", render: methodologyPage },
  "/about": { title: "About", render: aboutPage },
};

// Choices carry over from one page to the next during a visit.
const saved = { loan: {}, compare: null, window: 5 };

const app = document.getElementById("app");
const tip = document.getElementById("tip");


// ---------- Loading data ----------

const tableCache = {};

function loadTable(name) {
  if (!tableCache[name]) {
    tableCache[name] = fetch(`/data/${name}.csv`)
      .then((response) => {
        if (!response.ok) throw new Error(`Could not load ${name}.csv`);
        return response.text();
      })
      .then(parseCsv);
  }
  return tableCache[name];
}

const loadTables = (names) => Promise.all(names.map(loadTable));

/** Turn CSV text into a list of rows. Handles quoted values that contain commas. */
function parseCsv(text) {
  const records = [];
  let record = [], value = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { value += '"'; i++; }
      else if (ch === '"') quoted = false;
      else value += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { record.push(value); value = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      record.push(value); value = "";
      if (record.length > 1 || record[0] !== "") records.push(record);
      record = [];
    } else value += ch;
  }
  if (value !== "" || record.length) { record.push(value); records.push(record); }

  const [header, ...rows] = records;
  return rows.map((cells) => {
    const row = {};
    header.forEach((column, i) => {
      const cell = cells[i] ?? "";
      row[column] = cell !== "" && !isNaN(cell) ? Number(cell) : cell;
    });
    return row;
  });
}

const sum = (rows, column) => rows.reduce((total, row) => total + row[column], 0);
const lenderLabel = (l) => `${l.BankName} (${l.BankCity}, ${l.BankState})`;


// ---------- Formatting ----------

const whole = (n) => Math.round(n).toLocaleString("en-US");
const money = (n) => "$" + whole(n);
const percent = (share, digits = 1) => (share * 100).toFixed(digits) + "%";
const sigFigs = (n) => String(Number(n.toPrecision(3))); // like Python's :.3g
const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];
const FORMATS = {
  pct1: (n) => percent(n), pct0: (n) => percent(n, 0), money, int: whole,
  rate: (n) => `${n.toFixed(2)}%`, years: (n) => `${sigFigs(n)} years`,
};

function readDate(text) {
  const [year, month, day] = String(text).split("-").map(Number);
  return { year, month: MONTHS[month - 1], day };
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

/** "1.4x as often", "about 30% less often" or "about as often" as a comparison. */
function howOften(ratio) {
  if (!isFinite(ratio)) return null;
  if (ratio >= 1.1) return `<strong>${ratio.toFixed(1)}x as often</strong> as`;
  if (ratio <= 0.9) return `<strong>about ${Math.round((1 - ratio) * 100)}% less often</strong> than`;
  return "<strong>about as often</strong> as";
}


// ---------- Address bar (shareable links) ----------

const params = () => new URLSearchParams(location.search);

function setParams(values) {
  const query = params();
  for (const [key, value] of Object.entries(values)) {
    if (value === null || value === undefined || value === "All" || value === "") query.delete(key);
    else query.set(key, value);
  }
  const text = query.toString();
  history.replaceState({}, "", location.pathname + (text ? `?${text}` : ""));
}

function choicesFromUrl(prefix) {
  const query = params();
  const found = {};
  for (const column of PICKERS) {
    const value = query.get(prefix + PARAM[column]);
    if (value) found[column] = value;
  }
  return Object.keys(found).length ? found : null;
}

function choicesToParams(choices, prefix) {
  return Object.fromEntries(PICKERS.map((column) => [prefix + PARAM[column], choices?.[column] ?? null]));
}


// ---------- Small building blocks ----------

function pageHead(eyebrow, title, lead) {
  return `<div class="fade-in"><div class="eyebrow">${escapeHtml(eyebrow)}</div>
    <h1>${escapeHtml(title)}</h1>${lead ? `<p class="lead">${lead}</p>` : ""}</div>`;
}

/** A number tile. `num` and `format` make the value count up to its new number. */
function tile(label, value, { help, num, format, key, tone } = {}) {
  const helpButton = help
    ? `<button class="help" type="button" aria-label="${escapeHtml(help)}" data-tip="${escapeHtml(help)}">?</button>` : "";
  const counting = num !== undefined && isFinite(num) ? ` data-num="${num}" data-format="${format}" data-key="${key || label}"` : "";
  return `<div class="tile${tone ? ` ${tone}` : ""}"><div class="label">${escapeHtml(label)}${helpButton}</div>
    <div class="value"${counting}>${escapeHtml(value)}</div></div>`;
}

const notes = (text) => `<details><summary>Notes</summary><p>${escapeHtml(text)}</p></details>`;

function listHtml(entries) {
  // entries: { name, number, href?, ranked? }
  return `<div class="list">${entries.map((e, i) => `<div class="row">
      <span>${e.ranked ? `<span class="rank">${i + 1}</span>` : ""}${e.href
        ? `<a href="${e.href}" data-link>${escapeHtml(e.name)}</a>` : escapeHtml(e.name)}</span>
      <span class="num">${escapeHtml(e.number)}</span></div>`).join("")}</div>`;
}

// Tables people can download, keyed by a short name.
const downloads = {};

function csvButton(key, filename, rows) {
  downloads[key] = { filename, rows };
  return `<button class="button small" type="button" data-csv="${key}">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v12M6 11l6 6 6-6M5 20h14"/></svg>
    Download CSV</button>`;
}

function sectionHead(title, csv) {
  return `<div class="section-head"><h2>${escapeHtml(title)}</h2>${csv || ""}</div>`;
}

function skeleton() {
  return `<div class="skeleton" aria-label="Loading"><div></div><div></div></div>`;
}

/** Show the state, industry and loan size inputs, then call onChange with the choices. */
function pickLoan(table, place, start, onChange) {
  const choices = {};
  place.innerHTML = `<div class="pickers">${PICKERS.map((column) => {
    const names = column === "Loan size"
      ? SIZE_ORDER
      : [...new Set(table.map((row) => row[column]))]
        .filter((name) => name !== "All" && !String(name).includes("ot reported"))
        .sort();
    const options = ["All", ...names];
    choices[column] = options.includes(start[column]) ? start[column] : "All";
    return `<label class="field">${column}<select data-column="${column}">${options.map((name) =>
      `<option${name === choices[column] ? " selected" : ""}>${escapeHtml(name)}</option>`).join("")}
      </select></label>`;
  }).join("")}</div>`;

  place.querySelectorAll("select").forEach((select) => {
    select.addEventListener("change", () => {
      choices[select.dataset.column] = select.value;
      onChange({ ...choices });
    });
  });
  onChange({ ...choices });
}

/** With too few similar loans, ignore industry first, then loan size. */
function widen(choices, countLoans, minimum) {
  const widened = [];
  for (const [column, label] of [["Industry", "all industries"], ["Loan size", "all loan sizes"]]) {
    if (countLoans(choices) < minimum && choices[column] !== "All") {
      choices[column] = "All";
      widened.push(label);
    }
  }
  let html = "";
  if (widened.length) {
    html += `<div class="notice info">Limited data for this selection. Results include ${widened.join(" and ")}.</div>`;
  }
  const total = countLoans(choices);
  if (total < minimum) {
    html += `<div class="notice warn">Based on only ${whole(total)} loans. Results may not be representative.</div>`;
  }
  return html;
}

function keepSimilar(table, choices) {
  return table.filter((row) => PICKERS.every((column) =>
    choices[column] === "All" || row[column] === choices[column]));
}

function describeChoices(choices) {
  const parts = [];
  if (choices["Loan size"] !== "All") parts.push(choices["Loan size"].replace("Up to", "up to"));
  parts.push(choices.Industry !== "All" ? choices.Industry.toLowerCase() : "all industries");
  if (choices.State !== "All") parts.push(choices.State);
  return parts.join(", ");
}


// ---------- Lender search box ----------

function lenderSearch(place, lenders, onPick, placeholder) {
  place.innerHTML = `<div class="search">
      <input type="search" placeholder="${escapeHtml(placeholder)}" aria-label="Search lenders"
        autocomplete="off" role="combobox" aria-expanded="false" aria-autocomplete="list">
      <ul class="results" role="listbox" hidden></ul></div>`;
  const input = place.querySelector("input");
  const results = place.querySelector(".results");
  const entries = lenders.map((lender) => ({ lender, lower: lenderLabel(lender).toLowerCase() }));
  let matches = [], active = -1;

  const close = () => { results.hidden = true; input.setAttribute("aria-expanded", "false"); active = -1; };
  const highlight = (i) => {
    active = i;
    results.querySelectorAll("li[role=option]").forEach((li, j) => li.setAttribute("aria-selected", String(j === i)));
    results.querySelectorAll("li[role=option]")[i]?.scrollIntoView({ block: "nearest" });
  };
  const choose = (entry) => { input.value = entry.lender.BankName; close(); onPick(entry.lender); };

  function show() {
    const query = input.value.trim().toLowerCase();
    if (!query) { close(); return; }
    const starts = entries.filter((e) => e.lower.startsWith(query));
    const contains = entries.filter((e) => !e.lower.startsWith(query) && e.lower.includes(query));
    matches = [...starts, ...contains].slice(0, 8);
    active = matches.length ? 0 : -1;
    results.innerHTML = matches.length
      ? matches.map((e, i) => `<li role="option" aria-selected="${i === active}" data-i="${i}">
          ${escapeHtml(e.lender.BankName)} <small>${escapeHtml(e.lender.BankCity)}, ${escapeHtml(e.lender.BankState)}</small></li>`).join("")
      : `<li class="empty">No lenders found</li>`;
    results.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  input.addEventListener("input", show);
  input.addEventListener("focus", () => { if (input.value) show(); });
  input.addEventListener("keydown", (event) => {
    if (results.hidden) return;
    if (event.key === "ArrowDown" && matches.length) { event.preventDefault(); highlight((active + 1) % matches.length); }
    else if (event.key === "ArrowUp" && matches.length) { event.preventDefault(); highlight((active - 1 + matches.length) % matches.length); }
    else if (event.key === "Enter" && active >= 0) { event.preventDefault(); choose(matches[active]); }
    else if (event.key === "Escape") close();
  });
  results.addEventListener("mousedown", (event) => {
    const li = event.target.closest("li[data-i]");
    if (li) { event.preventDefault(); choose(matches[Number(li.dataset.i)]); }
  });
  input.addEventListener("blur", () => setTimeout(close, 120));
  return input;
}


// ---------- Charts ----------

/** Round chart axis steps to 1, 2, 2.5 or 5 times a power of ten. */
function niceStep(max, ticks) {
  const rough = max / ticks;
  const power = 10 ** Math.floor(Math.log10(rough));
  return [1, 2, 2.5, 5, 10].find((m) => m * power >= rough) * power;
}

function lineChart({ xs, ys, height = 300, label, band }) {
  const width = 960, left = 64, right = 16, top = 34, bottom = 30;
  const peakIndex = ys.indexOf(Math.max(...ys));
  const yMax = ys[peakIndex] * 1.15;
  const step = niceStep(yMax, 4);
  const digits = step < 0.01 ? 1 : 0;
  const xMin = xs[0], xMax = xs[xs.length - 1];
  const x = (year) => left + ((year - xMin) / (xMax - xMin)) * (width - left - right);
  const y = (value) => top + (1 - value / yMax) * (height - top - bottom);

  let grid = "";
  for (let v = 0; v <= yMax + 1e-9; v += step) {
    grid += `<line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}" stroke="#2c2c2e"/>
      <text x="${left - 10}" y="${y(v) + 4}" text-anchor="end">${percent(v, digits)}</text>`;
  }
  let ticks = "";
  for (let year = Math.ceil(xMin / 5) * 5; year <= xMax; year += 5) {
    ticks += `<text x="${x(year)}" y="${height - 6}" text-anchor="middle">${year}</text>`;
  }
  const points = xs.map((year, i) => `${x(year).toFixed(1)},${y(ys[i]).toFixed(1)}`);
  const area = `M${x(xMin)},${y(0)} L${points.join(" L")} L${x(xMax)},${y(0)} Z`;
  const bandHtml = band && band[0] >= xMin && band[1] <= xMax
    ? `<rect class="band" x="${x(band[0])}" y="${top - 18}" width="${x(band[1]) - x(band[0])}" height="${height - top - bottom + 18}" rx="6"/>
       <text class="band-label" x="${(x(band[0]) + x(band[1])) / 2}" y="${top - 24}" text-anchor="middle">${escapeHtml(band[2])}</text>` : "";
  const id = `g${Math.random().toString(36).slice(2, 8)}`;
  return `<svg class="chart line" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(label)}"
      data-xs="${xs.join(",")}" data-ys="${ys.join(",")}" data-left="${left}" data-right="${right}">
    <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0" stop-color="${BLUE}" stop-opacity="0.35"/><stop offset="1" stop-color="${BLUE}" stop-opacity="0"/>
    </linearGradient></defs>
    ${bandHtml}${grid}
    <path class="area" d="${area}" fill="url(#${id})"/>
    <polyline class="draw" pathLength="1" points="${points.join(" ")}" fill="none" stroke="${BLUE}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
    <circle class="peak-dot" cx="${x(xs[peakIndex])}" cy="${y(ys[peakIndex])}" r="5" fill="${BLUE}" stroke="#000" stroke-width="2"/>
    <text class="peak" x="${x(xs[peakIndex])}" y="${y(ys[peakIndex]) - 14}" text-anchor="middle">${percent(ys[peakIndex])}</text>
    <line class="guide" x1="0" x2="0" y1="${top}" y2="${height - bottom}" stroke="#a1a1a6" stroke-dasharray="3 3" visibility="hidden"/>
    <circle class="marker" r="5" fill="${BLUE}" stroke="#000" stroke-width="2" visibility="hidden"/>
    ${ticks}</svg>`;
}

function sparkline(ys) {
  const width = 300, height = 48, max = Math.max(...ys);
  const points = ys.map((v, i) => `${((i / (ys.length - 1)) * width).toFixed(1)},${(height - 4 - (v / max) * (height - 8)).toFixed(1)}`);
  return `<svg class="spark" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
    <polyline points="${points.join(" ")}" fill="none" stroke="${BLUE}" stroke-width="2.5" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}

function barChart({ xs, ys, xMin, xMax, height = 260, label }) {
  const width = 960, left = 64, right = 8, top = 16, bottom = 30;
  const yMax = Math.max(1, ...ys);
  const step = niceStep(yMax, 3);
  const top_ = Math.ceil(yMax / step) * step;
  const slots = xMax - xMin + 1.2;
  const x = (year) => left + ((year - xMin + 0.6) / slots) * (width - left - right);
  const y = (value) => top + (1 - value / top_) * (height - top - bottom);
  const barWidth = ((width - left - right) / slots) * 0.72;

  let grid = "";
  for (let v = 0; v <= top_ + 1e-9; v += step) {
    grid += `<line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}" stroke="#2c2c2e"/>
      <text x="${left - 10}" y="${y(v) + 4}" text-anchor="end">${whole(v)}</text>`;
  }
  let ticks = "";
  for (let year = Math.ceil(xMin / 4) * 4; year <= xMax; year += 4) {
    ticks += `<text x="${x(year)}" y="${height - 6}" text-anchor="middle">${year}</text>`;
  }
  const bars = xs.map((year, i) => {
    const h = Math.max(0, y(0) - y(ys[i]));
    const r = Math.min(5, barWidth / 2, h / 2);
    return `<path class="bar" style="transition-delay:${(i * 0.035).toFixed(2)}s" d="M${x(year) - barWidth / 2},${y(0)} v${-(h - r)} q0,${-r} ${r},${-r}
      h${barWidth - 2 * r} q${r},0 ${r},${r} v${h - r} z" fill="${BLUE}" data-tip="${year}: ${whole(ys[i])} loans"/>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(label)}">
    ${grid}${bars}${ticks}</svg>`;
}

function gauge(reading) {
  const span = GAUGE_LIMIT * 1.1;
  const at = (value) => ((value + span) / (2 * span)) * 100;
  const clamped = Math.max(-GAUGE_LIMIT, Math.min(GAUGE_LIMIT, reading));
  const tickAt = GAUGE_LIMIT * 0.9;
  return `<div class="gauge" role="img" aria-label="Bank standards reading ${reading.toFixed(1)}, on a scale from easier to tighter">
    <div class="track"></div>
    <div class="dot" data-left="${at(clamped)}%" data-tip="Share of banks tightening minus share easing: ${reading.toFixed(1)}%"></div>
    <span class="tick" style="left:${at(-tickAt)}%">Easier</span>
    <span class="tick" style="left:${at(0)}%">Steady</span>
    <span class="tick" style="left:${at(tickAt)}%">Tighter</span>
  </div>`;
}

// US states laid out on a grid: [column, row]
const TILES = {
  AK: [0, 0], ME: [11, 0], VT: [10, 1], NH: [11, 1], WA: [1, 2], ID: [2, 2], MT: [3, 2], ND: [4, 2], MN: [5, 2],
  IL: [6, 2], WI: [7, 2], MI: [8, 2], NY: [9, 2], RI: [10, 2], MA: [11, 2], OR: [1, 3], NV: [2, 3], WY: [3, 3],
  SD: [4, 3], IA: [5, 3], IN: [6, 3], OH: [7, 3], PA: [8, 3], NJ: [9, 3], CT: [10, 3], CA: [1, 4], UT: [2, 4],
  CO: [3, 4], NE: [4, 4], MO: [5, 4], KY: [6, 4], WV: [7, 4], VA: [8, 4], MD: [9, 4], DE: [10, 4], AZ: [2, 5],
  NM: [3, 5], KS: [4, 5], AR: [5, 5], TN: [6, 5], NC: [7, 5], SC: [8, 5], DC: [9, 5], OK: [4, 6], LA: [5, 6],
  MS: [6, 6], AL: [7, 6], GA: [8, 6], HI: [0, 7], TX: [4, 7], FL: [9, 7], GU: [0, 6], PR: [10, 7], VI: [11, 7],
};
const STATE_CODES = {
  Alabama: "AL", Alaska: "AK", Arizona: "AZ", Arkansas: "AR", California: "CA", Colorado: "CO", Connecticut: "CT",
  Delaware: "DE", "District of Columbia": "DC", Florida: "FL", Georgia: "GA", Guam: "GU", Hawaii: "HI", Idaho: "ID",
  Illinois: "IL", Indiana: "IN", Iowa: "IA", Kansas: "KS", Kentucky: "KY", Louisiana: "LA", Maine: "ME", Maryland: "MD",
  Massachusetts: "MA", Michigan: "MI", Minnesota: "MN", Mississippi: "MS", Missouri: "MO", Montana: "MT", Nebraska: "NE",
  Nevada: "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
  "North Dakota": "ND", Ohio: "OH", Oklahoma: "OK", Oregon: "OR", Pennsylvania: "PA", "Puerto Rico": "PR",
  "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", Tennessee: "TN", Texas: "TX",
  "U.S. Virgin Islands": "VI", Utah: "UT", Vermont: "VT", Virginia: "VA", Washington: "WA", "West Virginia": "WV",
  Wisconsin: "WI", Wyoming: "WY",
};

/** Blue below the average, grey near it, orange above it. */
function rampColor(ratio) {
  const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
  const low = [10, 90, 190], mid = [72, 72, 74], high = [255, 159, 10];
  const t = Math.max(-1, Math.min(1, (ratio - 1) / 0.6));
  const rgb = t < 0 ? mix(mid, low, -t) : mix(mid, high, t);
  return `rgb(${rgb.join(",")})`;
}

function stateMap(rates, average, selected) {
  return `<div class="map" role="group" aria-label="Charge-off rate by state. Select a state to filter.">${
    Object.entries(STATE_CODES).map(([name, code]) => {
      const [col, row] = TILES[code];
      const entry = rates.get(name);
      const place = `grid-column:${col + 1};grid-row:${row + 1}`;
      if (!entry || entry.loans < MAP_MIN_LOANS) {
        return `<button type="button" class="none" style="${place}" data-tip="${escapeHtml(name)}: not enough loans" aria-label="${escapeHtml(name)}: not enough loans" disabled>${code}</button>`;
      }
      const rate = entry.defaults / entry.loans;
      const text = `${name}: ${percent(rate)} of ${whole(entry.loans)} loans`;
      return `<button type="button" style="${place};background:${rampColor(rate / average)};color:#fff"
        data-state="${escapeHtml(name)}" aria-pressed="${name === selected}" data-tip="${escapeHtml(text)}"
        aria-label="${escapeHtml(text)}">${code}</button>`;
    }).join("")}</div>
    <div class="legend"><span>Below average</span>
      <span class="ramp" style="background:linear-gradient(90deg,${rampColor(0.4)},${rampColor(1)},${rampColor(1.6)})"></span>
      <span>Above average</span><span>· Grey: fewer than ${MAP_MIN_LOANS} loans</span></div>`;
}


// ---------- Motion ----------

const lastNumbers = new Map();

/** Count tile numbers up (or across) to their new values. */
function countUp(root) {
  root.querySelectorAll("[data-num]").forEach((el) => {
    const target = Number(el.dataset.num), format = FORMATS[el.dataset.format], key = el.dataset.key;
    const from = lastNumbers.has(key) ? lastNumbers.get(key) : (el.dataset.format === "rate" ? target : 0);
    lastNumbers.set(key, target);
    if (REDUCED_MOTION || from === target) { el.textContent = format(target); return; }
    const start = performance.now(), duration = 900;
    const step = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = format(from + (target - from) * eased);
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}

const revealer = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (!entry.isIntersecting) continue;
    showRevealed(entry.target);
    revealer.unobserve(entry.target);
  }
}, { threshold: 0.18, rootMargin: "0px 0px -40px 0px" }) : null;

function showRevealed(el) {
  el.classList.add("in");
  el.querySelectorAll("[data-left]").forEach((dot) => { dot.style.left = dot.dataset.left; });
  if (el.dataset.count !== undefined) countUp(el);
}

/** Fade sections in as they scroll into view. */
function watchReveals(root = app) {
  root.querySelectorAll(".reveal:not(.in)").forEach((el) => {
    if (REDUCED_MOTION || !revealer) showRevealed(el);
    else revealer.observe(el);
  });
}


// ---------- Tooltips and downloads ----------

function showTip(text, clientX, clientY) {
  tip.textContent = text;
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  tip.style.left = `${Math.min(window.innerWidth - box.width - 8, Math.max(8, clientX - box.width / 2))}px`;
  tip.style.top = `${Math.max(8, clientY - box.height - 14)}px`;
}

function hideTip() {
  tip.hidden = true;
  document.querySelectorAll("svg.line .guide, svg.line .marker").forEach((el) => el.setAttribute("visibility", "hidden"));
}

function handlePointer(event) {
  const target = event.target.closest("[data-tip]");
  if (target) { showTip(target.dataset.tip, event.clientX, event.clientY); return; }
  const svg = event.target.closest("svg.line");
  if (svg) {
    const xs = svg.dataset.xs.split(",").map(Number), ys = svg.dataset.ys.split(",").map(Number);
    const box = svg.getBoundingClientRect(), view = svg.viewBox.baseVal;
    const scale = view.width / box.width;
    const left = Number(svg.dataset.left), right = Number(svg.dataset.right);
    const share = ((event.clientX - box.left) * scale - left) / (view.width - left - right);
    const i = Math.max(0, Math.min(xs.length - 1, Math.round(share * (xs.length - 1))));
    const point = svg.querySelector("polyline").getAttribute("points").split(" ")[i].split(",").map(Number);
    const guide = svg.querySelector(".guide"), marker = svg.querySelector(".marker");
    guide.setAttribute("x1", point[0]); guide.setAttribute("x2", point[0]); guide.setAttribute("visibility", "visible");
    marker.setAttribute("cx", point[0]); marker.setAttribute("cy", point[1]); marker.setAttribute("visibility", "visible");
    showTip(`${xs[i]}: ${percent(ys[i])}`, box.left + point[0] / scale, box.top + point[1] / scale);
    return;
  }
  hideTip();
}

document.addEventListener("pointermove", handlePointer);
document.addEventListener("pointerdown", handlePointer);
document.addEventListener("focusin", (event) => {
  const target = event.target.closest("[data-tip]");
  if (target) { const box = target.getBoundingClientRect(); showTip(target.dataset.tip, box.left + box.width / 2, box.top); }
});
document.addEventListener("focusout", hideTip);
window.addEventListener("scroll", hideTip, { passive: true });

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-csv]");
  if (!button) return;
  const { filename, rows } = downloads[button.dataset.csv];
  const columns = Object.keys(rows[0] || {});
  const cell = (v) => (/[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  const text = [columns.join(","), ...rows.map((row) => columns.map((c) => cell(row[c])).join(","))].join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});


// ---------- Home ----------

async function homePage() {
  app.innerHTML = `<section class="hero"><div class="big-number">&nbsp;</div></section>`;
  const [vintageTable, lookupTable, conditions, terms, lenders] = await loadTables(
    ["sba_vintages", "sba_lookup", "lending_conditions", "lender_terms", "lenders"]);

  const vintages = vintageTable.filter((row) => row.window_years === 5);
  const rates = vintages.map((row) => row.defaults / row.loans);
  const peakIndex = rates.indexOf(Math.max(...rates));
  const peak = vintages[peakIndex];
  const recent = vintages.filter((row) => row.fiscal_year >= RECENT_START);
  const recentRate = sum(recent, "defaults") / sum(recent, "loans");
  const totalLoans = sum(vintageTable.filter((row) => row.window_years === 2), "loans");
  const asOf = readDate(vintageTable[0].as_of);

  const lookup = lookupTable.filter((row) => row.window_years === 5);
  const byIndustry = new Map();
  for (const row of lookup) {
    const e = byIndustry.get(row.Industry) || { loans: 0, defaults: 0 };
    e.loans += row.loans; e.defaults += row.defaults; byIndustry.set(row.Industry, e);
  }
  const industryRates = [...byIndustry]
    .filter(([name, e]) => e.loans >= MIN_LOANS && name !== "Not reported")
    .map(([name, e]) => [name, e.defaults / e.loans]).sort((a, b) => b[1] - a[1]);

  const survey = conditions.find((row) => row.name === "bank_standards");
  const [standardsLabel, standardsSentence] = describeStandards(survey.value);
  const surveyDate = readDate(survey.date);
  const typical = terms.find((row) => row.State === "All" && row.Industry === "All" && row["Loan size"] === "All");

  const statRows = (entries, tone) => entries.map(([name, rate]) =>
    `<div class="stat-row"><span>${escapeHtml(name)}</span><span class="stat ${tone}">${percent(rate)}</span></div>`).join("");

  app.innerHTML = `
    <section class="hero">
      <div class="eyebrow fade-in">SBA 7(a) small business loans approved in ${peak.fiscal_year}</div>
      <div class="big-number" data-count><span data-num="${rates[peakIndex]}" data-format="pct1" data-key="hero">0.0%</span></div>
      <p class="lead fade-in">were charged off within five years. For loans approved since ${RECENT_START}, it's ${percent(recentRate)}.
        See how loans like yours have performed.</p>
      <div class="hero-actions fade-in">
        <a class="button" href="/loan-risk" data-link>Check loan risk</a>
        <div id="hero-search"></div>
      </div>
      <p class="trust fade-in">Built on ${(totalLoans / 1e6).toFixed(1)} million SBA 7(a) loans since 1991 · Data updated ${asOf.month} ${asOf.day}, ${asOf.year}</p>
    </section>

    <section class="story">
      <div class="story-inner reveal">
        <div class="eyebrow">Vintage analysis</div>
        <h2>The 2008 crisis, in one line.</h2>
        <p class="lead">Each point is every SBA loan approved that year. Loans made just before the crisis were charged off at
          ${(rates[peakIndex] / recentRate).toFixed(0)} times today's rate.</p>
        <div class="chart-card">${lineChart({ xs: vintages.map((r) => r.fiscal_year), ys: rates, height: 340,
          label: "Share of SBA 7(a) loans charged off within 5 years, by year approved", band: [2007, 2009, "Great Recession"] })}</div>
        <p class="caption">Share of loans charged off within 5 years, by fiscal year approved. Hover for each year.</p>
      </div>
    </section>

    <section class="story">
      <div class="story-inner reveal">
        <div class="eyebrow">By industry, since ${RECENT_START}</div>
        <h2>Not every business is equal.</h2>
        <p class="lead">Five-year charge-off rates by industry, for industries with at least ${whole(MIN_LOANS)} loans.</p>
        <div class="duo">
          <div class="panel"><h3>Highest</h3>${statRows(industryRates.slice(0, 3), "hot")}</div>
          <div class="panel"><h3>Lowest</h3>${statRows(industryRates.slice(-3).reverse(), "cool")}</div>
        </div>
      </div>
    </section>

    <section class="story center">
      <div class="story-inner reveal">
        <div class="eyebrow">Right now</div>
        <h2>Are banks tightening?</h2>
        <div class="gauge-big">
          <div class="gauge-label">${escapeHtml(standardsLabel)}</div>
          <p class="lead">${escapeHtml(standardsSentence)}</p>
          ${gauge(survey.value)}
          <p class="caption">Federal Reserve survey of senior loan officers, ${surveyDate.month} ${surveyDate.year}.</p>
        </div>
      </div>
    </section>

    <section class="story">
      <div class="story-inner reveal">
        <div class="eyebrow">Explore</div>
        <h2>Four ways in.</h2>
        <div class="tools">
          <a class="tool" href="/loan-risk" data-link><strong>Loan Risk</strong>How often loans like yours are charged off, by state, industry and size.
            <div class="preview"><span class="stat">${percent(recentRate)}</span>average 5-year charge-off rate${sparkline(rates)}</div>
            <span class="go">Check a loan ›</span></a>
          <a class="tool" href="/find-a-lender" data-link><strong>Find a Lender</strong>Typical terms and the most active lenders for your loan.
            <div class="preview"><span class="stat">${money(typical.amount)}</span>typical SBA loan at ${typical.rate.toFixed(2)}%</div>
            <span class="go">Compare lenders ›</span></a>
          <a class="tool" href="/lender-profile" data-link><strong>Lender Profiles</strong>Any lender's SBA activity, loan sizes and track record.
            <div class="preview"><span class="stat">${whole(lenders.length)}</span>active SBA lenders</div>
            <span class="go">Look one up ›</span></a>
          <a class="tool" href="/lending-conditions" data-link><strong>Lending Conditions</strong>Whether banks are tightening or easing, and the prime rate.
            <div class="preview"><span class="stat">${escapeHtml(standardsLabel)}</span>bank lending standards</div>
            <span class="go">See conditions ›</span></a>
        </div>
      </div>
    </section>`;

  lenderSearch(document.getElementById("hero-search"), lenders,
    (lender) => go(`/lender-profile?lender=${lender.lender_id}`), `Search ${whole(lenders.length)} lenders`);
  countUp(app.querySelector(".hero"));
}


// ---------- Loan Risk ----------

async function riskPage() {
  const query = params();
  if (["2", "5"].includes(query.get("w"))) saved.window = Number(query.get("w"));
  const fromUrl = choicesFromUrl("");
  if (fromUrl) saved.loan = fromUrl;
  const compareFromUrl = choicesFromUrl("c");
  if (compareFromUrl) saved.compare = compareFromUrl;

  app.innerHTML = `<div class="page">${pageHead("Loan Risk", "How often are loans like yours charged off?",
    "Pick a state, industry and loan size to see how similar SBA 7(a) loans have performed since " + RECENT_START + ".")}
    <div class="toolbar">
      <div class="segmented" role="group" aria-label="Charged off within">
        <button type="button" data-window="2">Within 2 years</button>
        <button type="button" data-window="5">Within 5 years</button>
      </div>
      <button class="button small" type="button" id="compare-toggle"></button>
    </div>
    <div id="pick-a"></div><div id="pick-b"></div><div id="out">${skeleton()}</div></div>`;
  const [lookupTable, vintageTable] = await loadTables(["sba_lookup", "sba_vintages"]);
  const buttons = app.querySelectorAll(".segmented button");
  const toggle = document.getElementById("compare-toggle");

  function draw() {
    const w = saved.window;
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.window) === w)));
    toggle.textContent = saved.compare ? "Remove comparison" : "+ Compare with another loan";
    const lookup = lookupTable.filter((row) => row.window_years === w);
    const vintages = vintageTable.filter((row) => row.window_years === w);
    const average = sum(lookup, "defaults") / sum(lookup, "loans");
    let picksA, picksB = null;

    const update = () => {
      setParams({ w: w === 5 ? null : w, ...choicesToParams(picksA, ""), ...choicesToParams(picksB, "c") });
      render(lookup, vintages, average, w, { ...picksA }, picksB && { ...picksB });
    };

    const placeA = document.getElementById("pick-a"), placeB = document.getElementById("pick-b");
    if (saved.compare) {
      placeB.innerHTML = `<div class="compare-head"><span class="chip b">B</span>Compare with</div><div></div>`;
    } else placeB.innerHTML = "";
    let ready = false;
    pickLoan(lookup, placeA, saved.loan, (choices) => {
      picksA = choices; saved.loan = { ...choices };
      if (ready) update();
    });
    if (saved.compare) {
      placeA.insertAdjacentHTML("afterbegin", `<div class="compare-head" style="margin-top:0"><span class="chip a">A</span>Your loan</div>`);
      pickLoan(lookup, placeB.lastElementChild, saved.compare, (choices) => {
        picksB = choices; saved.compare = { ...choices };
        if (ready) update();
      });
    }
    ready = true;
    update();
  }

  function render(lookup, vintages, average, w, choices, compare) {
    const count = (picked) => sum(keepSimilar(lookup, picked), "loans");
    let html = widen(choices, count, SMALL_SAMPLE);
    const similar = keepSimilar(lookup, choices);
    const total = sum(similar, "loans");
    const rate = total ? sum(similar, "defaults") / total : NaN;
    const lastYear = Math.max(...vintages.map((row) => row.fiscal_year));

    let rateB = NaN, totalB = 0;
    if (compare) {
      html += widen(compare, count, SMALL_SAMPLE);
      const similarB = keepSimilar(lookup, compare);
      totalB = sum(similarB, "loans");
      rateB = totalB ? sum(similarB, "defaults") / totalB : NaN;
    }

    const help = `Share of similar loans written off as a loss within ${w} years of approval.`;
    html += `<div class="tiles">
      ${tile(compare ? "A · Charge-off rate" : "Charge-off rate", isFinite(rate) ? percent(rate) : "No data",
        { help, num: rate, format: "pct1", key: "riskA", tone: compare ? "a" : "" })}
      ${compare ? tile("B · Charge-off rate", isFinite(rateB) ? percent(rateB) : "No data", { num: rateB, format: "pct1", key: "riskB", tone: "b" }) : ""}
      ${tile("SBA average", percent(average), { num: average, format: "pct1", key: "riskAvg" })}
    </div>
    <p class="caption">Based on ${whole(total)} similar loans${compare ? ` (A) and ${whole(totalB)} (B)` : ""} approved from ${RECENT_START} to ${lastYear}</p>`;

    if (compare && isFinite(rate) && isFinite(rateB) && rateB > 0) {
      html += `<div class="takeaway">Loans like A (${escapeHtml(describeChoices(choices))}) were charged off ${howOften(rate / rateB)} loans like B (${escapeHtml(describeChoices(compare))}).</div>`;
    } else if (isFinite(rate)) {
      html += `<div class="takeaway">Loans like this (${escapeHtml(describeChoices(choices))}) were charged off ${howOften(rate / average)} the average SBA loan within ${w} years.</div>`;
    }

    // Map: every state, for the chosen industry and loan size
    const forMap = keepSimilar(lookup, { ...choices, State: "All" });
    const byState = new Map();
    for (const row of forMap) {
      const e = byState.get(row.State) || { loans: 0, defaults: 0 };
      e.loans += row.loans; e.defaults += row.defaults; byState.set(row.State, e);
    }
    const mapAverage = sum(forMap, "defaults") / sum(forMap, "loans");
    const stateRows = [...byState].filter(([name]) => STATE_CODES[name]).map(([name, e]) =>
      ({ state: name, loans: e.loans, charged_off: e.defaults, charge_off_rate: (e.defaults / e.loans).toFixed(4) }));
    html += `<div class="reveal">${sectionHead("By state", csvButton("states", `charge-offs-by-state-${w}yr.csv`, stateRows))}
      <p class="caption" style="margin:-0.5rem 0 1rem">For ${escapeHtml(describeChoices({ ...choices, State: "All" }))}. Select a state to filter.</p>
      ${stateMap(byState, mapAverage, choices.State)}</div>`;

    // History and industries cover all SBA loans
    const xs = vintages.map((row) => row.fiscal_year), ys = vintages.map((row) => row.defaults / row.loans);
    const peakYear = xs[ys.indexOf(Math.max(...ys))];
    html += `<div class="reveal">${sectionHead(`Charge-offs peaked for loans approved in ${peakYear}`)}
      <div class="chart-card">${lineChart({ xs, ys, label: `Share of SBA 7(a) loans charged off within ${w} years, by year approved`,
        band: [2007, 2009, "Great Recession"] })}</div>
      <p class="caption">Share of all SBA 7(a) loans charged off within ${w} years, by year approved</p></div>`;
    html += industriesHtml(lookup, w);
    html += notes("A charge-off means the loan was written off as a loss. Rates for recent years may rise as more charge-offs are recorded, and COVID-era relief payments likely lowered them. The chart and industry lists cover all SBA 7(a) loans.");

    const out = document.getElementById("out");
    out.innerHTML = html;
    out.querySelectorAll(".map button[data-state]").forEach((button) => button.addEventListener("click", () => {
      saved.loan = { ...saved.loan, State: button.dataset.state === saved.loan.State ? "All" : button.dataset.state };
      draw();
    }));
    countUp(out);
    watchReveals(out);
  }

  buttons.forEach((button) => button.addEventListener("click", () => { saved.window = Number(button.dataset.window); draw(); }));
  toggle.addEventListener("click", () => {
    saved.compare = saved.compare ? null : { ...saved.loan, Industry: "All" };
    draw();
  });
  draw();
}

function industriesHtml(lookup, w) {
  const table = new Map();
  for (const row of lookup) {
    const e = table.get(row.Industry) || { loans: 0, defaults: 0 };
    e.loans += row.loans; e.defaults += row.defaults; table.set(row.Industry, e);
  }
  const rated = [...table]
    .filter(([name, e]) => e.loans >= MIN_LOANS && name !== "Not reported")
    .map(([name, e]) => ({ name, loans: e.loans, defaults: e.defaults, rate: e.defaults / e.loans }))
    .sort((a, b) => b.rate - a.rate);
  const show = (rows) => listHtml(rows.map((r) => ({ name: r.name, number: percent(r.rate) })));
  const csv = csvButton("industries", `charge-offs-by-industry-${w}yr.csv`,
    rated.map((r) => ({ industry: r.name, loans: r.loans, charged_off: r.defaults, charge_off_rate: r.rate.toFixed(4) })));
  return `<div class="reveal">${sectionHead("By industry", csv)}<div class="cols">
    <div><h3>Highest</h3>${show(rated.slice(0, 3))}</div>
    <div><h3>Lowest</h3>${show(rated.slice(-3).reverse())}</div></div></div>`;
}


// ---------- Find a Lender ----------

async function lendersPage() {
  const fromUrl = choicesFromUrl("");
  if (fromUrl) saved.loan = fromUrl;
  app.innerHTML = `<div class="page">${pageHead("Find a Lender", "Who lends, and on what terms.",
    "Typical terms and the most active SBA lenders for your state, industry and loan size over the last three years.")}
    <div id="pick"></div><div id="out">${skeleton()}</div></div>`;
  const [terms, counts, lenders] = await loadTables(["lender_terms", "lender_counts", "lenders"]);
  const lenderById = new Map(lenders.map((lender) => [lender.lender_id, lender]));
  const overall = terms.find((row) => row.State === "All" && row.Industry === "All" && row["Loan size"] === "All");
  const findTerms = (choices) => terms.filter((row) => PICKERS.every((column) => row[column] === choices[column]));

  pickLoan(terms, document.getElementById("pick"), saved.loan, (picked) => {
    saved.loan = { ...picked };
    setParams(choicesToParams(picked, ""));
    const choices = { ...picked };
    let html = widen(choices, (c) => sum(findTerms(c), "loans"), MIN_SIMILAR);
    const similar = findTerms(choices)[0];

    if (similar) {
      html += `<div class="tiles">
        ${tile("Typical loan", money(similar.amount), { num: similar.amount, format: "money", key: "amount" })}
        ${tile("Interest rate", `${similar.rate.toFixed(2)}%`, { help: "The rate at approval. Many SBA loans have variable rates.", num: similar.rate, format: "rate", key: "rate" })}
        ${tile("Loan term", `${sigFigs(similar.term_months / 12)} years`, { num: similar.term_months / 12, format: "years", key: "term" })}
        ${tile("SBA guarantee", percent(similar.guaranteed, 0), { help: "The share of the loan the SBA guarantees to the lender. The borrower is still responsible for the full balance.", num: similar.guaranteed, format: "pct0", key: "guar" })}
      </div>
      <p class="caption">Median of ${whole(similar.loans)} similar loans approved in fiscal years ${similar.first_year} to ${similar.last_year}</p>`;
      const diff = similar.rate - overall.rate;
      if (similar !== overall) {
        html += `<div class="takeaway">The typical loan here is <strong>${money(similar.amount)}</strong> at <strong>${similar.rate.toFixed(2)}%</strong>, ${
          Math.abs(diff) < 0.05 ? "about the same rate as" : `${Math.abs(diff).toFixed(2)} points ${diff > 0 ? "higher" : "lower"} than`
        } the typical SBA loan overall (${overall.rate.toFixed(2)}%).</div>`;
      }
    } else {
      html += `<div class="notice warn">No loans match this selection.</div>`;
    }

    const totals = new Map();
    for (const row of keepSimilar(counts, choices)) totals.set(row.lender_id, (totals.get(row.lender_id) || 0) + row.loans);
    const top = [...totals].filter(([id]) => lenderById.has(id))
      .map(([id, loans]) => ({ ...lenderById.get(id), loans }))
      .sort((a, b) => b.loans - a.loans || (a.BankName < b.BankName ? -1 : a.BankName > b.BankName ? 1 : 0))
      .slice(0, TOP_LENDERS);

    const csv = top.length ? csvButton("lenders", "most-active-lenders.csv",
      top.map((l) => ({ lender: l.BankName, city: l.BankCity, state: l.BankState, similar_loans: l.loans }))) : "";
    html += `<div class="reveal">${sectionHead("Most active lenders", csv)}
      <p class="caption" style="margin:-0.5rem 0 1rem">Ranked by number of similar loans. Select a lender to see its profile.</p>
      ${top.length ? listHtml(top.map((l) => ({ name: l.BankName, number: `${whole(l.loans)} loans`, href: `/lender-profile?lender=${l.lender_id}`, ranked: true })))
        : `<p class="caption">No lenders found for this selection.</p>`}</div>`;
    html += notes("Lenders are ranked by number of similar loans. This is not a recommendation. Loans are listed under their current holder, which may differ from the original lender. The data covers approved loans only, so it cannot show approval odds.");

    const out = document.getElementById("out");
    out.innerHTML = html;
    countUp(out);
    watchReveals(out);
  });
}


// ---------- Lender Profiles ----------

async function profilePage() {
  app.innerHTML = `<div class="page">${pageHead("Lender Profiles", "Look up any SBA lender.",
    "Loans per year, typical loan size, top industries and five-year charge-off rate.")}
    <div id="search"></div><div id="out">${skeleton()}</div></div>`;
  const [lenders, counts, years, vintageTable] = await loadTables(["lenders", "lender_counts", "lender_years", "sba_vintages"]);
  const out = document.getElementById("out");

  const vintages = vintageTable.filter((row) => row.window_years === 5 && row.fiscal_year >= RECENT_START);
  const first = Math.min(...vintages.map((row) => row.fiscal_year));
  const last = Math.max(...vintages.map((row) => row.fiscal_year));
  const average = sum(vintages, "defaults") / sum(vintages, "loans");
  const yearMin = Math.min(...years.map((row) => row.fiscal_year));
  const yearMax = Math.max(...years.map((row) => row.fiscal_year));

  const input = lenderSearch(document.getElementById("search"), lenders, (lender) => {
    setParams({ lender: lender.lender_id });
    showLender(lender);
  }, `Search ${whole(lenders.length)} lenders by name`);

  function showLender(lender) {
    input.value = lender.BankName;
    const enough = lender.funded_loans >= SMALL_SAMPLE;
    const rate = lender.charged_off / lender.funded_loans;
    const own = years.filter((row) => row.lender_id === lender.lender_id);
    const ownLoans = counts.filter((row) => row.lender_id === lender.lender_id);
    const byIndustry = new Map();
    for (const row of ownLoans) byIndustry.set(row.Industry, (byIndustry.get(row.Industry) || 0) + row.loans);
    const total = sum(ownLoans, "loans");
    const shares = [...byIndustry].filter(([name]) => name !== "Not reported")
      .sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, 5);

    out.innerHTML = `
      <h2 style="margin:2.5rem 0 0.25rem">${escapeHtml(lender.BankName)}</h2>
      <p class="caption" style="margin:0">${escapeHtml(lender.BankCity)}, ${escapeHtml(lender.BankState)}</p>
      <div class="tiles">
        ${tile("Loans, last 3 years", whole(lender.recent_loans), { num: lender.recent_loans, format: "int", key: "recent" })}
        ${tile("Typical loan", money(lender.typical_amount), { num: lender.typical_amount, format: "money", key: "typical" })}
        ${tile("Charge-off rate", enough ? percent(rate) : "Limited data",
          { help: "Share of loans written off as a loss within 5 years of approval.", ...(enough ? { num: rate, format: "pct1", key: "lenderRate" } : {}) })}
      </div>
      <p class="caption">${enough
        ? `Charge-off rate covers ${whole(lender.funded_loans)} loans approved from ${first} to ${last}. The SBA average is ${percent(average)}.`
        : `A charge-off rate requires at least ${SMALL_SAMPLE} loans from ${first} to ${last}.`}</p>
      ${enough ? `<div class="takeaway">${escapeHtml(lender.BankName)}'s loans were charged off ${howOften(rate / average)} the SBA average. Lenders serve different businesses, so this alone doesn't measure lending quality.</div>` : ""}
      <div class="reveal">${sectionHead("Loans approved per year", own.length ? csvButton("years", "loans-per-year.csv",
        own.map((r) => ({ fiscal_year: r.fiscal_year, loans: r.loans }))) : "")}
        <div class="chart-card">${barChart({ xs: own.map((r) => r.fiscal_year), ys: own.map((r) => r.loans), xMin: yearMin, xMax: yearMax,
          label: `Loans approved per year by ${lender.BankName}` })}</div></div>
      <div class="reveal">${sectionHead("Top industries")}
        ${shares.length ? listHtml(shares.map(([name, loans]) => ({ name, number: percent(loans / total, 0) })))
          : `<p class="caption">No recent loans with a reported industry.</p>`}</div>
      ${notes("Top industries cover the last 3 fiscal years. Lenders serve different types of businesses, so a higher charge-off rate does not necessarily mean weaker lending.")}`;
    countUp(out);
    watchReveals(out);
  }

  const id = Number(params().get("lender"));
  const opened = id && lenders.find((l) => l.lender_id === id);
  if (opened) showLender(opened);
  else out.innerHTML = `<p class="caption" style="margin-top:1rem">Includes ${whole(lenders.length)} lenders with SBA 7(a) loans approved in the last 3 fiscal years.</p>`;
}


// ---------- Lending Conditions ----------

function describeStandards(reading) {
  // Turn the bank survey reading into a short label and a sentence.
  if (Math.abs(reading) < 2) {
    return ["Steady", "About as many banks are tightening standards for small businesses as easing them."];
  }
  let size, start;
  if (Math.abs(reading) < 10) [size, start] = ["Slightly ", "Slightly more"];
  else if (Math.abs(reading) < 30) [size, start] = ["", "More"];
  else [size, start] = ["Much ", "Far more"];
  const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1).toLowerCase();
  if (reading > 0) return [capital(`${size}tighter`), `${start} banks are tightening standards for small businesses than easing them.`];
  return [capital(`${size}easier`), `${start} banks are easing standards for small businesses than tightening them.`];
}

async function conditionsPage() {
  app.innerHTML = `<div class="page"><div id="out">${skeleton()}</div></div>`;
  const [conditions] = await loadTables(["lending_conditions"]);
  const byName = Object.fromEntries(conditions.map((row) => [row.name, row]));
  const survey = byName.bank_standards, prime = byName.prime_rate;
  const surveyDate = readDate(survey.date), primeDate = readDate(prime.date);
  const [label, sentence] = describeStandards(survey.value);

  const out = document.getElementById("out");
  out.innerHTML = `${pageHead("Lending Conditions", label, escapeHtml(sentence))}
    <div class="chart-card reveal" style="padding:28px 24px 20px">${gauge(survey.value)}</div>
    <div class="tiles wide">
      ${tile("Bank lending standards", label)}
      ${tile("Prime rate", `${prime.value.toFixed(2)}%`, { help: "The base rate banks use to price many loans, including many SBA loans.", num: prime.value, format: "rate", key: "prime" })}
    </div>
    <p class="caption">Bank survey: ${surveyDate.month} ${surveyDate.year}. Prime rate: ${primeDate.month} ${primeDate.day}, ${primeDate.year}.</p>
    ${notes("The survey covers bank loans to small firms in general, not only SBA loans. Tighter standards can mean stricter requirements or a harder approval process.")}`;
  countUp(out);
  watchReveals(out);
}


// ---------- Methodology and About ----------

async function methodologyPage() {
  app.innerHTML = `<div class="page"><div id="out">${skeleton()}</div></div>`;
  const [vintages, conditions] = await loadTables(["sba_vintages", "lending_conditions"]);
  const asOf = readDate(vintages[0].as_of);
  const survey = readDate(conditions.find((row) => row.name === "bank_standards").date);
  const last5 = Math.max(...vintages.filter((r) => r.window_years === 5).map((r) => r.fiscal_year));
  const last2 = Math.max(...vintages.filter((r) => r.window_years === 2).map((r) => r.fiscal_year));

  document.getElementById("out").innerHTML = `${pageHead("Methodology", "How the numbers work.",
    "Every figure on this site comes from public data and a few simple, consistent rules.")}
    <div class="prose">
      <h2>Charge-off rate</h2>
      <p>Loans are grouped by the fiscal year they were approved, which is called vintage analysis. The charge-off rate is the
        share of those loans written off as a loss within 2 or 5 years of approval. Only years old enough to have the full window
        are counted: through fiscal year ${last2} for 2 years and ${last5} for 5 years.</p>
      <p>Banks usually define default as 90 or more days past due, but the SBA does not publish missed payments, so charge-off
        is used instead.</p>
      <h2>Similar loans</h2>
      <p>A selection matches loans by state, industry and loan size. When fewer than ${SMALL_SAMPLE} loans match
        (${MIN_SIMILAR} for lender terms), the search widens to all industries, then all loan sizes, and says so on screen.</p>
      <h2>What the data covers</h2>
      <ul>
        <li><strong>Approved loans only.</strong> Declined applications are not published, so the site cannot show approval odds.</li>
        <li><strong>Not included:</strong> cancelled loans and exact duplicate rows. Charge-off rates also leave out loans not yet paid out.</li>
        <li><strong>Lenders</strong> are listed under the current holder of each loan, which may differ from the original lender.</li>
        <li><strong>Recent years</strong> may rise as more charge-offs are recorded, and COVID-era relief payments likely lowered them.</li>
        <li><strong>Losses</strong> are before the SBA guarantee, so a lender's own loss is usually smaller.</li>
      </ul>
      <h2>Sources</h2>
      <ul>
        <li><a href="${SOURCE_URL}">SBA 7(a) and 504 FOIA data</a>, as of ${asOf.month} ${asOf.day}, ${asOf.year}</li>
        <li><a href="${FRED_URL}">Federal Reserve Senior Loan Officer Survey via FRED</a>, as of ${survey.month} ${survey.year}</li>
      </ul>
      <p>This site is not affiliated with the SBA or the Federal Reserve. Nothing here is a lending recommendation.</p>
      <p><a href="${CODE_URL}">View the code and data pipeline on GitHub</a></p>
    </div>`;
}

function aboutPage() {
  app.innerHTML = `<div class="page">${pageHead("About", "Built by Justin Reeves.")}
    <div class="prose">
      <p>I'm a finance student at The Ohio State University interested in credit. I built Lenders Lens to make 35 years of
        SBA small business loan data easy to explore: how often loans are charged off, who lends, and how lending conditions are changing.</p>
      <p>I'm always open to connecting with people interested in credit.</p>
      <div class="contact">
        <a class="button" href="${LINKEDIN_URL}">Connect on LinkedIn</a>
        <a class="button small" href="mailto:${EMAIL}">Email me</a>
        <a class="button small" href="${CODE_URL}">View the code</a>
      </div>
      <p style="margin-top:2rem"><a href="/methodology" data-link>Read the methodology ›</a></p>
    </div></div>`;
}

function renderFooter() {
  document.getElementById("footer").innerHTML = `<div class="footer-inner">
    <span>Lenders Lens · Built by <a href="/about" data-link>Justin Reeves</a></span>
    <span class="links">
      <a href="/methodology" data-link>Methodology</a>
      <a href="${LINKEDIN_URL}">LinkedIn</a>
      <a href="${CODE_URL}">Code</a>
      <a href="${SOURCE_URL}">SBA data</a>
    </span>
    <span>Not affiliated with the SBA. Not lending advice.</span></div>`;
}


// ---------- Moving between pages ----------

function route() {
  const path = location.pathname.replace(/\/+$/, "") || "/";
  const page = PAGES[path] || PAGES["/"];
  document.title = page === PAGES["/"] ? `${SITE_NAME}: SBA loan data, made simple` : `${page.title} · ${SITE_NAME}`;
  document.querySelectorAll(".nav-links a").forEach((a) => {
    if (a.getAttribute("href") === path) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  hideTip();
  Promise.resolve(page.render())
    .then(() => watchReveals())
    .catch((error) => {
      app.insertAdjacentHTML("beforeend", `<div class="page"><div class="notice warn">Something went wrong loading this page. Please refresh. (${escapeHtml(error.message)})</div></div>`);
    });
}

function go(href) {
  history.pushState({}, "", href);
  window.scrollTo(0, 0);
  if (document.startViewTransition && !REDUCED_MOTION) document.startViewTransition(() => { route(); });
  else route();
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-link]");
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
  event.preventDefault();
  go(link.getAttribute("href"));
});

window.addEventListener("popstate", route);
renderFooter();
route();
