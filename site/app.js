/* Lenders Lens: the static website.
 *
 * It does the same job as app.py (the Streamlit version), but runs entirely in the
 * visitor's browser. It reads the same small summary tables from data/processed/,
 * which the hosting service copies into /data/ when it builds the site.
 */

// ---------- Settings (the same numbers as app.py) ----------

const SITE_NAME = "Lenders Lens";
const SOURCE_URL = "https://data.sba.gov/dataset/7a-504-foia";
const FRED_URL = "https://fred.stlouisfed.org/series/DRTSCIS";
const CODE_URL = "https://github.com/j8reeves/credit-risk-lab";
const EMAIL = "reeves.457@osu.edu";
const LINKEDIN_URL = "https://www.linkedin.com/in/justinxreeves/";
const BLUE = "#0a84ff";
const RECENT_START = 2010; // compare loans approved since the 2008 crisis
const MIN_LOANS = 1000; // leave smaller industries out of the comparison
const SMALL_SAMPLE = 50; // widen the risk search below this many loans
const MIN_SIMILAR = 30; // widen the lender search below this many loans
const TOP_LENDERS = 10;
const GAUGE_LIMIT = 80; // the bank survey has ranged from about -25 to 75
const SIZE_ORDER = ["Up to $50K", "$50K to $150K", "$150K to $350K", "$350K to $1M", "Over $1M"];
const PICKERS = ["State", "Industry", "Loan size"];

const PAGES = {
  "/": { title: SITE_NAME, render: homePage },
  "/find-a-lender": { title: "Find a Lender", render: lendersPage },
  "/lender-profile": { title: "Lender Profile", render: profilePage },
  "/lending-conditions": { title: "Lending Conditions", render: conditionsPage },
  "/loan-risk": { title: "Loan Risk", render: riskPage },
  "/about": { title: "About", render: aboutPage },
};

// Choices carry over from one page to the next, like st.session_state.
const saved = { loan: {}, window: 5, openLender: null };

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

function loadTables(names) {
  return Promise.all(names.map(loadTable));
}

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

function sum(rows, column) {
  return rows.reduce((total, row) => total + row[column], 0);
}

function lenderLabel(lender) {
  // City and state tell apart lenders that share a name.
  return `${lender.BankName} (${lender.BankCity}, ${lender.BankState})`;
}


// ---------- Formatting ----------

const whole = (n) => Math.round(n).toLocaleString("en-US");
const money = (n) => "$" + whole(n);
const percent = (share, digits = 1) => (share * 100).toFixed(digits) + "%";
const sigFigs = (n) => String(Number(n.toPrecision(3))); // like Python's :.3g
const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];

function readDate(text) {
  const [year, month, day] = String(text).split("-").map(Number);
  return { year, month: MONTHS[month - 1], day };
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}


// ---------- Shared pieces ----------

const ICONS = {
  back: '<path d="M15 5l-7 7 7 7"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  bank: '<path d="M3 10l9-6 9 6M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 20h18"/>',
  speed: '<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/>',
  shield: '<path d="M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z"/>',
};

function icon(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;
}

function startPage(title) {
  return `<a class="back" href="/" data-link><svg width="18" height="18" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
    aria-hidden="true">${ICONS.back}</svg>Home</a><h1>${escapeHtml(title)}</h1>`;
}

function tile(label, value, help) {
  const helpButton = help
    ? `<button class="help" type="button" aria-label="${escapeHtml(help)}" data-tip="${escapeHtml(help)}">?</button>`
    : "";
  return `<div class="tile"><div class="label">${escapeHtml(label)}${helpButton}</div>
    <div class="value">${escapeHtml(value)}</div></div>`;
}

function notes(text) {
  return `<details><summary>Notes</summary><p>${escapeHtml(text)}</p></details>`;
}

function listHtml(entries) {
  // entries: [name, number text] pairs, or [html, number text, true] for links
  return `<div class="list">${entries.map(([name, number, isHtml]) =>
    `<div class="row"><span>${isHtml ? name : escapeHtml(name)}</span>
      <span class="num">${escapeHtml(number)}</span></div>`).join("")}</div>`;
}

/** Show the state, industry and loan size inputs. Calls onChange with the choices. */
function pickLoan(table, place, onChange) {
  const choices = {};
  place.innerHTML = `<div class="pickers">${PICKERS.map((column) => {
    const names = column === "Loan size"
      ? SIZE_ORDER
      : [...new Set(table.map((row) => row[column]))]
        .filter((name) => name !== "All" && !String(name).includes("ot reported"))
        .sort();
    const options = ["All", ...names];
    choices[column] = options.includes(saved.loan[column]) ? saved.loan[column] : "All";
    return `<label class="field">${column}<select data-column="${column}">${options.map((name) =>
      `<option${name === choices[column] ? " selected" : ""}>${escapeHtml(name)}</option>`).join("")}
      </select></label>`;
  }).join("")}</div>`;

  place.querySelectorAll("select").forEach((select) => {
    select.addEventListener("change", () => {
      choices[select.dataset.column] = select.value;
      saved.loan = { ...choices };
      onChange({ ...choices });
    });
  });
  saved.loan = { ...choices };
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


// ---------- Charts ----------

/** Round chart axis steps to 1, 2, 2.5 or 5 times a power of ten. */
function niceStep(max, ticks) {
  const rough = max / ticks;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].find((m) => m * power >= rough) * power;
  return step;
}

function barChart({ xs, ys, xMin, xMax, height, label }) {
  const width = 720, left = 64, right = 8, top = 16, bottom = 26;
  const yMax = Math.max(1, ...ys);
  const step = niceStep(yMax, 3);
  const top_ = Math.ceil(yMax / step) * step;
  const slots = xMax - xMin + 1.2;
  const x = (year) => left + ((year - xMin + 0.6) / slots) * (width - left - right);
  const y = (value) => top + (1 - value / top_) * (height - top - bottom);
  const barWidth = ((width - left - right) / slots) * 0.8;

  let grid = "";
  for (let v = 0; v <= top_ + 1e-9; v += step) {
    grid += `<line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}" stroke="#2c2c2e"/>
      <text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${whole(v)}</text>`;
  }
  let ticks = "";
  for (let year = Math.ceil(xMin / 4) * 4; year <= xMax; year += 4) {
    ticks += `<text x="${x(year)}" y="${height - 6}" text-anchor="middle">${year}</text>`;
  }
  const bars = xs.map((year, i) => {
    const h = Math.max(0, y(0) - y(ys[i]));
    const r = Math.min(4, barWidth / 2, h / 2);
    return `<path d="M${x(year) - barWidth / 2},${y(0)} v${-(h - r)} q0,${-r} ${r},${-r}
      h${barWidth - 2 * r} q${r},0 ${r},${r} v${h - r} z" fill="${BLUE}"
      data-tip="${year}: ${whole(ys[i])} loans"/>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(label)}">
    ${grid}${bars}${ticks}</svg>`;
}

function lineChart({ xs, ys, peakIndex, height, label }) {
  const width = 720, left = 64, right = 12, top = 20, bottom = 26;
  const yMax = ys[peakIndex] * 1.15;
  const step = niceStep(yMax, 4);
  const digits = step < 0.01 ? 1 : 0;
  const xMin = xs[0], xMax = xs[xs.length - 1];
  const x = (year) => left + ((year - xMin) / (xMax - xMin)) * (width - left - right);
  const y = (value) => top + (1 - value / yMax) * (height - top - bottom);

  let grid = "";
  for (let v = 0; v <= yMax + 1e-9; v += step) {
    grid += `<line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}" stroke="#2c2c2e"/>
      <text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${percent(v, digits)}</text>`;
  }
  let ticks = "";
  for (let year = Math.ceil(xMin / 5) * 5; year <= xMax; year += 5) {
    ticks += `<text x="${x(year)}" y="${height - 6}" text-anchor="middle">${year}</text>`;
  }
  const points = xs.map((year, i) => `${x(year).toFixed(1)},${y(ys[i]).toFixed(1)}`).join(" ");
  const peakX = x(xs[peakIndex]), peakY = y(ys[peakIndex]);
  return `<svg class="chart line" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(label)}"
      data-xs="${xs.join(",")}" data-ys="${ys.join(",")}" data-left="${left}" data-right="${right}">
    ${grid}
    <polyline points="${points}" fill="none" stroke="${BLUE}" stroke-width="2" stroke-linejoin="round"/>
    <text class="peak" x="${peakX}" y="${peakY - 10}" text-anchor="middle">${percent(ys[peakIndex])}</text>
    <line class="guide" x1="0" x2="0" y1="${top}" y2="${height - bottom}" stroke="#98989d" stroke-dasharray="3 3" visibility="hidden"/>
    <circle class="marker" r="4" fill="${BLUE}" stroke="#000" stroke-width="2" visibility="hidden"/>
    ${ticks}</svg>`;
}

function gauge(reading) {
  const span = GAUGE_LIMIT * 1.1;
  const at = (value) => ((value + span) / (2 * span)) * 100;
  const clamped = Math.max(-GAUGE_LIMIT, Math.min(GAUGE_LIMIT, reading));
  const tickAt = GAUGE_LIMIT * 0.9;
  return `<div class="gauge" role="img" aria-label="Bank standards reading ${reading.toFixed(1)}, on a scale from easier to tighter">
    <div class="track"></div>
    <div class="dot" style="left:${at(clamped)}%" data-tip="Share tightening minus share easing: ${reading.toFixed(1)}%"></div>
    <span style="position:absolute;top:34px;left:${at(-tickAt)}%;transform:translateX(-50%);color:var(--muted);font-size:12px">Easier</span>
    <span style="position:absolute;top:34px;left:${at(0)}%;transform:translateX(-50%);color:var(--muted);font-size:12px">Steady</span>
    <span style="position:absolute;top:34px;left:${at(tickAt)}%;transform:translateX(-50%);color:var(--muted);font-size:12px">Tighter</span>
  </div>`;
}


// ---------- Tooltips ----------

function showTip(text, clientX, clientY) {
  tip.textContent = text;
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  const left = Math.min(window.innerWidth - box.width - 8, Math.max(8, clientX - box.width / 2));
  tip.style.left = `${left}px`;
  tip.style.top = `${Math.max(8, clientY - box.height - 12)}px`;
}

function hideTip() {
  tip.hidden = true;
  document.querySelectorAll("svg.line .guide, svg.line .marker")
    .forEach((el) => el.setAttribute("visibility", "hidden"));
}

function handlePointer(event) {
  const target = event.target.closest("[data-tip]");
  if (target) {
    showTip(target.dataset.tip, event.clientX, event.clientY);
    return;
  }
  const svg = event.target.closest("svg.line");
  if (svg) {
    const xs = svg.dataset.xs.split(",").map(Number), ys = svg.dataset.ys.split(",").map(Number);
    const box = svg.getBoundingClientRect(), view = svg.viewBox.baseVal;
    const scale = view.width / box.width;
    const left = Number(svg.dataset.left), right = Number(svg.dataset.right);
    const inner = (event.clientX - box.left) * scale - left;
    const share = inner / (view.width - left - right);
    const i = Math.max(0, Math.min(xs.length - 1, Math.round(share * (xs.length - 1))));
    const px = left + (i / (xs.length - 1)) * (view.width - left - right);
    const poly = svg.querySelector("polyline").getAttribute("points").split(" ")[i].split(",");
    const guide = svg.querySelector(".guide"), marker = svg.querySelector(".marker");
    guide.setAttribute("x1", px); guide.setAttribute("x2", px); guide.setAttribute("visibility", "visible");
    marker.setAttribute("cx", poly[0]); marker.setAttribute("cy", poly[1]); marker.setAttribute("visibility", "visible");
    showTip(`${xs[i]}: ${percent(ys[i])}`, box.left + px / scale, box.top + Number(poly[1]) / scale);
    return;
  }
  hideTip();
}

document.addEventListener("pointermove", handlePointer);
document.addEventListener("pointerdown", handlePointer);
document.addEventListener("focusin", (event) => {
  const target = event.target.closest("[data-tip]");
  if (target) {
    const box = target.getBoundingClientRect();
    showTip(target.dataset.tip, box.left + box.width / 2, box.top);
  }
});
document.addEventListener("focusout", hideTip);
window.addEventListener("scroll", hideTip, { passive: true });


// ---------- Pages ----------

function homePage() {
  const cards = [
    ["/find-a-lender", "search", "Find a Lender", "Compare lenders and typical terms"],
    ["/lender-profile", "bank", "Lender Profile", "Look up a specific lender's SBA activity"],
    ["/lending-conditions", "speed", "Lending Conditions", "See whether banks are tightening or easing"],
    ["/loan-risk", "shield", "Loan Risk", "See how often similar loans are charged off"],
  ];
  app.innerHTML = `
    <section class="hero"><h1>${SITE_NAME}</h1><p>SBA loan data, made simple.</p></section>
    <nav class="cards" aria-label="Sections">${cards.map(([path, iconName, title, text]) =>
      `<a class="card" href="${path}" data-link>${icon(iconName)}<strong>${title}</strong>${text}</a>`).join("")}
    </nav>
    <div class="footer"><a href="/about" data-link>About</a></div>`;
}

async function lendersPage() {
  app.innerHTML = `${startPage("Find a Lender")}<div id="pick"></div><div id="out"></div>`;
  const [terms, counts, lenders] = await loadTables(["lender_terms", "lender_counts", "lenders"]);
  const lenderById = new Map(lenders.map((lender) => [lender.lender_id, lender]));

  const findTerms = (choices) => terms.filter((row) =>
    PICKERS.every((column) => row[column] === choices[column]));

  pickLoan(terms, document.getElementById("pick"), (choices) => {
    const notices = widen(choices, (picked) => sum(findTerms(picked), "loans"), MIN_SIMILAR);
    const similar = findTerms(choices)[0];
    let html = notices;

    if (similar) {
      html += `<div class="tiles">
        ${tile("Typical loan", money(similar.amount))}
        ${tile("Interest rate", `${similar.rate.toFixed(2)}%`, "The rate at approval. Many SBA loans have variable rates.")}
        ${tile("Loan term", `${sigFigs(similar.term_months / 12)} years`)}
        ${tile("SBA guarantee", percent(similar.guaranteed, 0), "The share of the loan the SBA guarantees to the lender. The borrower is still responsible for the full balance.")}
      </div>
      <p class="caption">Median of ${whole(similar.loans)} similar loans approved in fiscal years ${similar.first_year} to ${similar.last_year}</p>`;
    } else {
      html += `<div class="notice warn">No loans match this selection.</div>`;
    }

    const totals = new Map();
    for (const row of keepSimilar(counts, choices)) {
      totals.set(row.lender_id, (totals.get(row.lender_id) || 0) + row.loans);
    }
    const top = [...totals]
      .filter(([id]) => lenderById.has(id))
      .map(([id, loans]) => ({ ...lenderById.get(id), loans }))
      .sort((a, b) => b.loans - a.loans || (a.BankName < b.BankName ? -1 : a.BankName > b.BankName ? 1 : 0))
      .slice(0, TOP_LENDERS);

    html += `<h2>Most active lenders</h2><p class="caption" style="margin:-0.25rem 0 0.75rem">Select a lender to see its profile.</p>`;
    html += top.length
      ? listHtml(top.map((lender) => [
        `<a href="/lender-profile" data-link data-lender="${escapeHtml(lenderLabel(lender))}">${escapeHtml(lender.BankName)}</a>`,
        `${whole(lender.loans)} loans`, true]))
      : `<p class="caption">No lenders found for this selection.</p>`;
    html += notes("Lenders are ranked by number of similar loans. This is not a recommendation. Loans are listed under their current holder, which may differ from the original lender. The data covers approved loans only, so it cannot show approval odds.");
    document.getElementById("out").innerHTML = html;
  });
}

async function profilePage() {
  app.innerHTML = `${startPage("Lender Profile")}
    <div class="search">
      <input type="search" id="lender" placeholder="Type a lender's name" aria-label="Lender"
        autocomplete="off" role="combobox" aria-expanded="false" aria-controls="results">
      <ul class="results" id="results" role="listbox" hidden></ul>
    </div>
    <div id="out"></div>`;
  const [lenders, counts, years, vintageTable] = await loadTables(
    ["lenders", "lender_counts", "lender_years", "sba_vintages"]);

  const labeled = lenders.map((lender) => ({ lender, label: lenderLabel(lender), lower: lenderLabel(lender).toLowerCase() }));
  const input = document.getElementById("lender");
  const results = document.getElementById("results");
  const out = document.getElementById("out");
  let matches = [], active = -1;

  function choose(entry) {
    input.value = entry.label;
    saved.openLender = entry.label;
    closeResults();
    showLender(entry.lender);
  }

  function closeResults() {
    results.hidden = true;
    input.setAttribute("aria-expanded", "false");
    active = -1;
  }

  function showResults() {
    const query = input.value.trim().toLowerCase();
    if (!query) { closeResults(); return; }
    const starts = labeled.filter((e) => e.lower.startsWith(query));
    const contains = labeled.filter((e) => !e.lower.startsWith(query) && e.lower.includes(query));
    matches = [...starts, ...contains].slice(0, 8);
    active = matches.length ? 0 : -1;
    results.innerHTML = matches.length
      ? matches.map((e, i) => `<li role="option" id="opt${i}" aria-selected="${i === active}" data-i="${i}">${escapeHtml(e.label)}</li>`).join("")
      : `<li class="empty">No lenders found</li>`;
    results.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  function highlight(i) {
    active = i;
    results.querySelectorAll("li[role=option]").forEach((li, j) => li.setAttribute("aria-selected", String(j === i)));
    results.querySelector(`#opt${i}`)?.scrollIntoView({ block: "nearest" });
  }

  input.addEventListener("input", showResults);
  input.addEventListener("focus", () => { if (input.value) showResults(); });
  input.addEventListener("keydown", (event) => {
    if (results.hidden) return;
    if (event.key === "ArrowDown" && matches.length) { event.preventDefault(); highlight((active + 1) % matches.length); }
    else if (event.key === "ArrowUp" && matches.length) { event.preventDefault(); highlight((active - 1 + matches.length) % matches.length); }
    else if (event.key === "Enter" && active >= 0) { event.preventDefault(); choose(matches[active]); }
    else if (event.key === "Escape") closeResults();
  });
  results.addEventListener("mousedown", (event) => {
    const li = event.target.closest("li[data-i]");
    if (li) { event.preventDefault(); choose(matches[Number(li.dataset.i)]); }
  });
  input.addEventListener("blur", () => setTimeout(closeResults, 100));

  const vintages = vintageTable.filter((row) => row.window_years === 5 && row.fiscal_year >= RECENT_START);
  const first = Math.min(...vintages.map((row) => row.fiscal_year));
  const last = Math.max(...vintages.map((row) => row.fiscal_year));
  const average = sum(vintages, "defaults") / sum(vintages, "loans");
  const yearMin = Math.min(...years.map((row) => row.fiscal_year));
  const yearMax = Math.max(...years.map((row) => row.fiscal_year));

  function showLender(lender) {
    const enough = lender.funded_loans >= SMALL_SAMPLE;
    const own = years.filter((row) => row.lender_id === lender.lender_id);
    const ownLoans = counts.filter((row) => row.lender_id === lender.lender_id);
    const byIndustry = new Map();
    for (const row of ownLoans) byIndustry.set(row.Industry, (byIndustry.get(row.Industry) || 0) + row.loans);
    const total = sum(ownLoans, "loans");
    const shares = [...byIndustry]
      .filter(([name]) => name !== "Not reported")
      .sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1))
      .slice(0, 5)
      .map(([name, loans]) => [name, percent(loans / total, 0)]);

    out.innerHTML = `
      <div class="tiles">
        ${tile("Loans, last 3 years", whole(lender.recent_loans))}
        ${tile("Typical loan", money(lender.typical_amount))}
        ${tile("Charge-off rate", enough ? percent(lender.charged_off / lender.funded_loans) : "Limited data",
          "Share of loans written off as a loss within 5 years of approval.")}
      </div>
      <p class="caption">${enough
        ? `Charge-off rate covers ${whole(lender.funded_loans)} loans approved from ${first} to ${last}. The SBA average is ${percent(average)}.`
        : `A charge-off rate requires at least ${SMALL_SAMPLE} loans from ${first} to ${last}.`}</p>
      <h2>Loans approved per year</h2>
      ${barChart({ xs: own.map((r) => r.fiscal_year), ys: own.map((r) => r.loans), xMin: yearMin, xMax: yearMax,
        height: 240, label: `Loans approved per year by ${lender.BankName}` })}
      <h2>Top industries</h2>
      ${shares.length ? listHtml(shares) : `<p class="caption">No recent loans with a reported industry.</p>`}
      ${notes("Top industries cover the last 3 fiscal years. Lenders serve different types of businesses, so a higher charge-off rate does not necessarily mean weaker lending.")}`;
  }

  const opened = saved.openLender && labeled.find((e) => e.label === saved.openLender);
  if (opened) choose(opened);
  else out.innerHTML = `<p class="caption">Includes lenders with SBA 7(a) loans approved in the last 3 fiscal years.</p>`;
}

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
  if (reading > 0) {
    return [capital(`${size}tighter`), `${start} banks are tightening standards for small businesses than easing them.`];
  }
  return [capital(`${size}easier`), `${start} banks are easing standards for small businesses than tightening them.`];
}

async function conditionsPage() {
  app.innerHTML = `${startPage("Lending Conditions")}<div id="out"><p class="loading">Loading…</p></div>`;
  const [conditions] = await loadTables(["lending_conditions"]);
  const byName = Object.fromEntries(conditions.map((row) => [row.name, row]));
  const survey = byName.bank_standards, prime = byName.prime_rate;
  const surveyDate = readDate(survey.date), primeDate = readDate(prime.date);
  const [label, sentence] = describeStandards(survey.value);

  document.getElementById("out").innerHTML = `
    <p>${sentence}</p>
    <div class="tiles wide">
      ${tile("Bank lending standards", label)}
      ${tile("Prime rate", `${prime.value.toFixed(2)}%`, "The base rate banks use to price many loans, including many SBA loans.")}
    </div>
    ${gauge(survey.value)}
    <p class="caption">Bank survey: ${surveyDate.month} ${surveyDate.year}. Prime rate: ${primeDate.month} ${primeDate.day}, ${primeDate.year}.</p>
    ${notes("The survey covers bank loans to small firms in general, not only SBA loans. Tighter standards can mean stricter requirements or a harder approval process.")}`;
}

async function riskPage() {
  app.innerHTML = `${startPage("Loan Risk")}
    <div class="segmented" role="group" aria-label="Charged off">
      <button type="button" data-window="2">Within 2 years</button>
      <button type="button" data-window="5">Within 5 years</button>
    </div>
    <div id="pick"></div><div id="out"></div>`;
  const [lookupTable, vintageTable] = await loadTables(["sba_lookup", "sba_vintages"]);

  const buttons = app.querySelectorAll(".segmented button");
  function draw() {
    const window_ = saved.window;
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.window) === window_)));
    const lookup = lookupTable.filter((row) => row.window_years === window_);
    const vintages = vintageTable.filter((row) => row.window_years === window_);

    pickLoan(lookup, document.getElementById("pick"), (choices) => {
      const notices = widen(choices, (picked) => sum(keepSimilar(lookup, picked), "loans"), SMALL_SAMPLE);
      const similar = keepSimilar(lookup, choices);
      const total = sum(similar, "loans");
      const lastYear = Math.max(...vintages.map((row) => row.fiscal_year));

      document.getElementById("out").innerHTML = `${notices}
        <div class="tiles">
          ${tile("Charge-off rate", total ? percent(sum(similar, "defaults") / total) : "No data",
            `Share of similar loans written off as a loss within ${window_} years of approval.`)}
          ${tile("SBA average", percent(sum(lookup, "defaults") / sum(lookup, "loans")))}
        </div>
        <p class="caption">Based on ${whole(total)} similar loans approved from ${RECENT_START} to ${lastYear}</p>
        ${historyHtml(vintages, window_)}
        ${industriesHtml(lookup)}
        ${notes("A charge-off means the loan was written off as a loss. Rates for recent years may rise as more charge-offs are recorded, and COVID-era relief payments likely lowered them. The chart and industry list cover all SBA 7(a) loans.")}`;
    });
  }
  buttons.forEach((button) => button.addEventListener("click", () => {
    saved.window = Number(button.dataset.window);
    draw();
  }));
  draw();
}

function historyHtml(vintages, window_) {
  const xs = vintages.map((row) => row.fiscal_year);
  const ys = vintages.map((row) => row.defaults / row.loans);
  const peakIndex = ys.indexOf(Math.max(...ys));
  return `<h2>Charge-offs peaked for loans approved in ${xs[peakIndex]}</h2>
    ${lineChart({ xs, ys, peakIndex, height: 260, label: `Share of SBA 7(a) loans charged off within ${window_} years, by year approved` })}
    <p class="caption">Share of all SBA 7(a) loans charged off within ${window_} years, by year approved</p>`;
}

function industriesHtml(lookup) {
  const table = new Map();
  for (const row of lookup) {
    const entry = table.get(row.Industry) || { loans: 0, defaults: 0 };
    entry.loans += row.loans;
    entry.defaults += row.defaults;
    table.set(row.Industry, entry);
  }
  const rates = [...table]
    .filter(([name, entry]) => entry.loans >= MIN_LOANS && name !== "Not reported")
    .map(([name, entry]) => [name, entry.defaults / entry.loans])
    .sort((a, b) => b[1] - a[1]);
  const show = (entries) => listHtml(entries.map(([name, rate]) => [name, percent(rate)]));
  return `<div class="cols">
    <div><h2>Highest by industry</h2>${show(rates.slice(0, 3))}</div>
    <div><h2>Lowest by industry</h2>${show(rates.slice(-3).reverse())}</div>
  </div>`;
}

async function aboutPage() {
  app.innerHTML = `${startPage("About")}<div id="out"><p class="loading">Loading…</p></div>`;
  const [vintages, conditions] = await loadTables(["sba_vintages", "lending_conditions"]);
  const asOf = readDate(vintages[0].as_of);
  const survey = readDate(conditions.find((row) => row.name === "bank_standards").date);

  document.getElementById("out").innerHTML = `<div class="about">
    <p>Hi, my name is Justin Reeves, and I built this website to gain more insight into historical
    trends in the SBA small business loan space. I am always open to connecting with other
    people interested in credit, so feel free to reach out below.</p>
    <p class="contact"><a href="mailto:${EMAIL}">${EMAIL}</a> · <a href="${LINKEDIN_URL}">LinkedIn</a> · <a href="${CODE_URL}">View the code</a></p>
    <h3>About the data</h3>
    <ul>
      <li><strong>Approved loans only.</strong> The data does not include declined applications, so it cannot show approval odds.</li>
      <li><strong>Charged off</strong> means the loan was written off as a loss within 2 or 5 years of approval.
        Only loans old enough to have the full 2 or 5 years of history are counted.</li>
      <li><strong>Not included:</strong> cancelled loans and exact duplicate rows. Charge-off rates also leave out loans not yet paid out.</li>
    </ul>
    <h3>Sources</h3>
    <ul>
      <li><a href="${SOURCE_URL}">SBA 7(a) and 504 FOIA data</a>, as of ${asOf.month} ${asOf.day}, ${asOf.year}</li>
      <li><a href="${FRED_URL}">Federal Reserve data from FRED</a>, bank survey as of ${survey.month} ${survey.year}</li>
    </ul>
    <p>This site is not affiliated with the SBA or the Federal Reserve.</p>
  </div>`;
}


// ---------- Moving between pages ----------

function route() {
  const path = location.pathname.replace(/\/+$/, "") || "/";
  const page = PAGES[path] || PAGES["/"];
  document.title = page === PAGES["/"] ? `${SITE_NAME}: SBA loan data, made simple` : `${page.title} · ${SITE_NAME}`;
  hideTip();
  Promise.resolve(page.render()).catch((error) => {
    app.innerHTML += `<div class="notice warn">Something went wrong loading this page. Please refresh. (${escapeHtml(error.message)})</div>`;
  });
}

document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-link]");
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  if (link.dataset.lender) saved.openLender = link.dataset.lender;
  if (link.getAttribute("href") !== location.pathname) history.pushState({}, "", link.getAttribute("href"));
  window.scrollTo(0, 0);
  route();
});

window.addEventListener("popstate", route);
route();
