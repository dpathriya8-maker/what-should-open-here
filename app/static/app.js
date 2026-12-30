// The page. It only shows what the server says; it does no modelling of its own.
import * as maplibregl from "/static/vendor/maplibre-gl.mjs";
maplibregl.setWorkerUrl("/static/vendor/maplibre-gl-worker.mjs");

const $ = (s, root = document) => root.querySelector(s);
const view = $("#view"), note = $("#map-note");
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const state = { view: "place", area: null, other: null, kind: null, picking: false, meta: null };
let map, dots = [];

// ---- small helpers -----------------------------------------------------------------------------------------
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const rupees = (n) => (n < 0 ? "\u2212" : "") + "\u20b9" + Math.abs(n).toLocaleString("en-IN");
async function get(url, body) {
  let reply;
  try {
    reply = await fetch(url, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch { throw new Error("The app's server is not running. Start it again with: python -m app.server"); }
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the numbers and try again.");
  return data;
}
const problem = (e) => `<p class="error" role="alert">${esc(e.message)}</p>`;
let turn = 0;                                            // a slow old answer must never replace a newer one
async function show(work) {
  const mine = ++turn;
  const late = setTimeout(() => { if (mine === turn) view.innerHTML = `<p class="wait">Loading</p>`; }, 250);
  try { const html = await work(); if (mine === turn) view.innerHTML = html; return mine === turn; }
  catch (e) { if (mine === turn) view.innerHTML = problem(e); return false; }
  finally { clearTimeout(late); }
}
const FINDING = ["No clear gap", "Weak hint", "Clear gap"];
const confidence = (o) => `<span class="conf l${o.level}">${FINDING[o.level]}</span>, ${o.confidence.toLowerCase()} confidence`;

// ---- drawings ----------------------------------------------------------------------------------------------
function shutters(o) {
  const missing = Math.max(0, Math.round(o.expected) - o.mapped), fits = 8;
  const total = Math.min(fits, Math.max(1, o.mapped + missing)), solid = Math.min(o.mapped, fits - (missing ? 1 : 0));
  let out = "";
  for (let i = 0; i < total; i++) {
    const x = 4 + i * 50;
    out += i < solid
      ? `<g><rect x="${x}" y="13" width="42" height="49" fill="#2c7480"/><path d="M${x} 22h42M${x} 30h42M${x} 38h42M${x} 46h42M${x} 54h42" stroke="#a9cbce" stroke-width="1.4"/><rect x="${x - 2}" y="5" width="46" height="9" fill="#10333a"/></g>`
      : i < solid + missing
        ? `<g class="missing" style="animation-delay:${calm ? 0 : (i - solid) * 90}ms"><rect x="${x + 1}" y="14" width="40" height="47" fill="#fdf0cc" stroke="#b88300" stroke-width="2"/><rect x="${x - 1}" y="6" width="44" height="8" fill="none" stroke="#b88300" stroke-width="2"/></g>`
        : `<g><rect x="${x + 1}" y="14" width="40" height="47" fill="none" stroke="#bfcdca" stroke-width="2"/></g>`;
  }
  const label = `${o.mapped} on the map, about ${o.expected.toFixed(1)} expected`;
  return `<svg class="shutters" viewBox="0 0 408 70" role="img" aria-label="${label}">${out}<path d="M0 63.5h408" stroke="#10333a" stroke-width="3"/></svg>`;
}
function rangeBar(o) {
  const top = Math.max(4, o.high, o.mapped, o.expected) * 1.08, x = (v) => 5 + (v / top) * 106;
  return `<svg class="range" viewBox="0 0 116 24" role="img" aria-label="Likely range ${o.low} to ${o.high}, on the map ${o.mapped}">
    <path d="M5 12h106" stroke="#bfcdca" stroke-width="2"/><rect x="${x(o.low)}" y="7" width="${Math.max(3, x(o.high) - x(o.low))}" height="10" fill="#f0ac00" opacity=".55"/>
    <path d="M${x(o.expected)} 3v18" stroke="#6d4b00" stroke-width="2.5"/><circle cx="${x(o.mapped)}" cy="12" r="5" fill="#2c7480" stroke="#fff" stroke-width="1.5"/></svg>`;
}

// ---- views -------------------------------------------------------------------------------------------------
const about = (o) => o.expected < 0.95 ? "fewer than one" : `about ${o.expected.toFixed(1)}`;
function optionRow(o) {
  return `<details class="option" data-kind="${o.type}"><summary><span><b>${esc(o.label)}</b><span class="sub">${o.mapped} on the map, ${about(o)} expected</span></span>${rangeBar(o)}</summary>
    <div class="body"><p class="small">${confidence(o)}. Gap score ${o.score}: of 100 squares like this, about ${o.score} would show more of these shops on the map.</p>
    ${o.notes.map((n) => `<p class="small muted">${esc(n)}.</p>`).join("")}${why(o)}<div class="near small muted">Finding shops nearby</div></div></details>`;
}
const why = (o) => o.reasons.length ? `<ul class="why small">${o.reasons.map((r) => `<li class="${r.effect}"><span>${esc(r.text[0].toUpperCase() + r.text.slice(1))}. ${r.effect === "up" ? "Raises" : "Lowers"} the expected number.</span></li>`).join("")}</ul>` : `<p class="small">Nothing about this square stands out.</p>`;

function placePage(r) {
  const top = r.options[0], rest = r.options.slice(1, 5), last = r.options.slice(5);
  const gone = Object.values(state.meta.test).filter((t) => !t.kept).map((t) => t.label.toLowerCase());
  const title = !r.judged ? "Too little is mapped here to judge" : top.level === 2 ? `Fewer ${esc(top.many)} than usual` : top.level === 1 ? `Weak hint: fewer ${esc(top.many)} than usual` : "No clear gap here";
  const says = !r.judged ? `Fewer than 10 businesses are on the map in and around this square. That says more about the map than about the street. Go and look.`
    : top.level ? `The map shows <b>${top.mapped}</b>. Squares like this usually show <b>${about(top)}</b>, anywhere from ${top.low} to ${top.high}.`
    : `Every shop type we can judge is about as common here as in similar squares. The closest to a gap is ${esc(top.label.toLowerCase())}: ${top.mapped} on the map, ${about(top)} expected.`;
  const asked = state.asked?.area === r.id && !r.name.toLowerCase().includes(state.asked.name.toLowerCase()) ? `${state.asked.name}, in the 500 m square ` : "";
  return `<p class="where"><span>${asked ? esc(asked + r.name) : `${esc(r.name)}, a 500 m square`}</span><button class="link no-print" data-do="compare">Compare</button></p>
    <h2>${title}</h2>
    ${r.judged ? shutters(top) : ""}
    <p>${says}</p>
    ${r.judged && top.level ? `<p style="margin-top:8px">${confidence(top)}. ${esc(top.notes[0])}.</p>` : ""}
    <div class="risk"><strong>A gap is not a chance of success.</strong><ul>${r.risks.slice(0, 3).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
    ${r.judged ? `<h3>${top.level ? "Why the model expects more" : `What shapes the estimate for ${esc(top.many)}`}</h3>${why(top)}` : ""}
    <h3>All shop types here</h3>
    <p class="small muted" style="margin-bottom:8px">Dot: shops on the map. Line: expected. Band: likely range. The order of this list is a weak guide: in tests it was not clearly better than listing the most common shop types first.</p>
    <div>${[top, ...rest].map(optionRow).join("")}</div>
    ${last.length ? `<details class="more"><summary>${last.length} more</summary><div>${last.map(optionRow).join("")}</div></details>` : ""}
    <p class="small muted" style="margin-top:12px">Not judged, because the data or the test was too weak: ${esc(gone.join(", "))}.</p>
    <details class="more" style="margin-top:18px"><summary>Facts about this square</summary><div><ul class="list small">${r.facts.map((f) => `<li>${esc(f)}</li>`).join("")}</ul></div></details>
    <details class="more"><summary>Similar areas</summary><div><p class="small muted">Alike in roads, land use, transport and institutions.</p><ul class="list small">${r.similar.map((s) => `<li><button data-go="${s.id}">${esc(s.name)}</button>: ${s.mapped[top.type]} ${esc(top.many)} on the map</li>`).join("")}</ul></div></details>
    <details class="more"><summary>What could make this wrong</summary><div><ul class="list small">${r.risks.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div></details>`;
}
async function place() {
  clearDots();
  if (state.area === null) {
    view.innerHTML = `<h2>Pick a place on the map</h2><p>Tap any square, or search above. You will see which shop types look thin there, how sure the model is, and why.</p>
      <div class="risk"><strong>This is a scouting tool, not a promise.</strong> It works from a shop map dated ${esc(state.meta.shops_date)} that misses most shops. Use it to decide where to walk, not where to invest.</div>
      <h3>Try one of these</h3><div class="pick">${["SDA", "Lajpat Nagar", "Defence Colony", "Satya Niketan"].map((n) => `<button data-find="${n}">${n}</button>`).join("")}</div>`;
    return;
  }
  await show(async () => placePage(await get(`/api/area/${state.area}`)));
}

const kinds = () => `<div class="pick" role="group" aria-label="Shop type">${Object.entries(state.meta.types).map(([k, l]) => `<button data-kind="${k}" aria-pressed="${k === state.kind}">${esc(l)}</button>`).join("")}</div>`;
async function best() {
  clearDots();
  state.kind ??= Object.keys(state.meta.types)[0];
  await show(async () => {
    const r = await get(`/api/best/${state.kind}`), t = state.meta.test[state.kind];
    return `<h2>Where are there fewer than usual?</h2>${kinds()}
      <p>${r.found ? `<b>${r.found}</b> of ${state.meta.areas} squares show at least a weak hint of fewer ${esc(r.many)} than usual, ${r.clear || "none"} of them a clear gap.${r.found > r.areas.length ? ` The strongest ${r.areas.length}:` : ""}` : `No square shows even a weak hint for ${esc(r.many)}. That is a real answer: the map gives no reason to pick one area over another.`}</p>
      <ul class="rank" style="margin-top:10px">${r.areas.map((a) => `<li><button data-go="${a.id}"><b>${esc(a.name)}</b><span class="small conf l${a.level}">${FINDING[a.level]}</span><span class="small muted">${a.mapped} on the map, ${about(a)} expected</span><span class="small muted">${a.confidence} confidence</span></button></li>`).join("")}</ul>
      <div class="risk"><strong>How good is this type's model?</strong> On hidden areas its error was ${improvement(t)}% lower than the best simple guess. For ranking areas it is no better than that guess: its top tenth of squares held ${Math.round(t.scores[t.chosen].top10_south * 100)}% of the hidden shops, the simple guess ${Math.round(t.scores[t.best_simple].top10_south * 100)}%. It learned from ${t.shops} mapped shops.</div>`;
  });
}
const improvement = (t) => Math.round((1 - t.scores[t.chosen].deviance / t.scores[t.best_simple].deviance) * 100);

async function comparePage() {
  clearDots();
  if (state.area === null) { view.innerHTML = `<h2>Compare two places</h2><p>Pick the first square on the map or search for it.</p>`; state.picking = true; return; }
  if (state.other === null) {
    state.picking = true;
    await show(async () => { const a = await get(`/api/area/${state.area}`); return `<h2>Compare ${esc(a.name)} with</h2><p>Pick the second square on the map or search for it.</p>`; });
    return;
  }
  await show(async () => {
    const c = await get(`/api/compare?a=${state.area}&b=${state.other}`);
    const cell = (o) => `<b>${FINDING[o.level]}</b><br><span class="small muted">${o.mapped} mapped, ${about(o)} expected${o.level ? `<br>${o.confidence} confidence` : ""}</span>`;
    return `<h2>${esc(c.a.name)} and ${esc(c.b.name)}</h2><p class="small muted">A bigger gap on the map does not mean a better business.</p>
      <table style="margin-top:12px"><thead><tr><th scope="col">Shop type</th><th scope="col">${esc(c.a.name)}</th><th scope="col">${esc(c.b.name)}</th></tr></thead>
      <tbody>${c.rows.map((r) => `<tr><th scope="row">${esc(r.label)}</th><td>${cell(r.a)}</td><td>${cell(r.b)}</td></tr>`).join("")}</tbody></table>
      <h3>The two areas</h3><table><tbody>${c.a.facts.map((f, i) => `<tr><td class="small">${esc(f)}</td><td class="small">${esc(c.b.facts[i])}</td></tr>`).join("")}</tbody></table>
      <p style="margin-top:18px"><button class="ghost" data-do="swap-second">Change the second place</button></p>`;
  });
}

const FIELDS = [["rent", "Rent per month", "Ask a broker for this lane"], ["other_fixed", "Other fixed costs per month", "Staff, power, internet, loan"], ["price", "Average bill", "What one customer pays"],
  ["cost_per_sale", "Cost of that bill", "Ingredients, stock, packing, delivery fee"], ["customers_per_day", "Customers per day", "Count at a similar shop"], ["days_open", "Days open per month", ""], ["setup", "Money to set up", "Optional. Deposit, interiors, machines"]];
const typed = {};
function costs() {
  clearDots(); turn++;
  view.innerHTML = `<h2>Would the sums work?</h2><p>Type your own numbers. The app has no rent or sales data, so it fills in nothing for you.</p>
    <form id="costs" novalidate style="margin-top:12px">${FIELDS.map(([k, l, h]) => `<div class="field"><label for="c-${k}">${l}${h ? `<small>${h}</small>` : ""}</label><input id="c-${k}" name="${k}" type="number" min="0" step="any" inputmode="decimal" value="${esc(typed[k] ?? "")}"></div>`).join("")}
    <p class="error" id="cost-error" role="alert"></p><button class="go">Work it out</button></form><div id="sum" aria-live="polite"></div>`;
}
async function workOut(form) {
  const body = {};
  for (const [k, l] of FIELDS) {
    const raw = form[k].value.trim(); typed[k] = raw;
    if (raw === "" && k !== "setup") { $("#cost-error").textContent = `Fill in "${l}".`; form[k].focus(); $("#sum").innerHTML = ""; return; }
    body[k] = Number(raw || 0);
  }
  $("#cost-error").textContent = "";
  try {
    const r = await get("/api/costs", body), loss = r.profit < 0;
    $("#sum").innerHTML = `<div class="sum ${loss ? "loss" : ""}"><h2>${r.break_even_customers === null ? "This can never cover its costs" : `${r.break_even_customers} customers a day to break even`}</h2>
      <p>${r.break_even_customers === null ? "Each sale costs you as much as it brings in, or more. Raise the price or lower the cost first." : `With ${esc(typed.customers_per_day)} customers a day the month ends at <b>${rupees(r.profit)}</b>${loss ? ", a loss" : ""}.`}</p>
      <ul class="list small" style="margin-top:10px"><li>Sales: ${rupees(r.sales)} a month</li><li>Fixed costs: ${rupees(r.fixed)} a month</li><li>You keep ${rupees(r.margin)} from each bill</li>${r.months_to_recover ? `<li>${r.months_to_recover} months to earn back the setup money</li>` : ""}</ul>
      <p class="small muted" style="margin-top:10px">Before tax. A new shop usually starts with fewer customers, so try a lower number too.</p></div>`;
  } catch (e) { $("#cost-error").textContent = e.message; }
}

function askPage() {
  clearDots(); turn++;
  const tips = state.area !== null ? ["What is missing here?", "Which cafes are nearby?", "Will a cafe succeed here?", "Can I trust this?"] : ["What is missing in Saket?", "Best area for a pharmacy?", "Compare SDA and Green Park"];
  view.innerHTML = `<h2>Ask about an area</h2><p class="mode">${esc(state.meta.ask_mode)}. Numbers come only from this app's data.</p>
    <form id="ask"><label for="question">Your question${state.area !== null ? ` about ${esc(squares?.features.find((f) => f.id === state.area)?.properties.name ?? "the square you picked")}` : ""}</label><textarea id="question" maxlength="400"></textarea>
    <div class="pick no-print">${tips.map((t) => `<button type="button" data-tip="${esc(t)}">${esc(t)}</button>`).join("")}</div><button class="go">Write the report</button></form><div id="report" aria-live="polite"></div>`;
}
async function sendQuestion(text) {
  const box = $("#report");
  if (text.trim().length < 4) { box.innerHTML = `<p class="error" role="alert">Type a question first.</p>`; return; }
  box.innerHTML = `<p class="wait" style="margin-top:18px">Reading the data</p>`;
  try {
    const r = await get("/api/ask", { question: text, area: state.area });
    if (!box.isConnected) return;
    box.innerHTML = `<article class="report"><h2 style="margin-top:22px">${esc(r.title)}</h2><p>${esc(r.answer)}</p>
      ${r.sections.map((s) => `<h3>${esc(s.head)}</h3><ul class="plain">${s.items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`).join("")}
      ${r.visit.length ? `<h3>Check in person</h3><div class="checks">${r.visit.map((v) => `<label><input type="checkbox"><span>${esc(v)}</span></label>`).join("")}</div>` : ""}
      ${r.offer ? `<p class="muted" style="margin-top:14px">${esc(r.offer)}</p>` : ""}
      ${r.kind === "report" ? `<p class="no-print" style="margin-top:16px"><button class="ghost" data-do="print">Print this page</button></p>` : ""}</article>`;
  } catch (e) { box.innerHTML = problem(e); }
}

const VIEWS = { place, best, compare: comparePage, costs, ask: askPage };
function open(name) {
  state.view = name; state.picking = false;
  for (const b of $("#views").children) b.setAttribute("aria-current", String(b.dataset.view === name));
  VIEWS[name](); paint();
}
function choose(id, fly = true) {
  if (state.view === "compare" && state.picking && state.area !== null && id !== state.area) { state.other = id; state.picking = false; comparePage(); }
  else {
    state.area = id; state.other = null;
    if (state.view === "compare") comparePage(); else open(state.view === "ask" ? "ask" : "place");
  }
  history.replaceState(null, "", `#${id}`);
  $("#panel").scrollTo({ top: 0 });
  paint(); if (fly) flyTo(id);
}

// ---- events ------------------------------------------------------------------------------------------------
$("#views").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) open(b.dataset.view); });
view.addEventListener("click", async (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.go) { state.view = "place"; choose(Number(b.dataset.go)); }
  else if (b.dataset.find) { const [hit] = await get(`/api/search?q=${encodeURIComponent(b.dataset.find)}`); if (hit) choose(hit.area); }
  else if (b.dataset.kind) { state.kind = b.dataset.kind; best(); paint(); }
  else if (b.dataset.tip) { $("#question").value = b.dataset.tip; sendQuestion(b.dataset.tip); }
  else if (b.dataset.do === "compare") { state.other = null; open("compare"); }
  else if (b.dataset.do === "swap-second") { state.other = null; comparePage(); paint(); }
  else if (b.dataset.do === "print") print();
});
view.addEventListener("submit", (e) => { e.preventDefault(); if (e.target.id === "costs") workOut(e.target); else sendQuestion($("#question").value); });
view.addEventListener("toggle", async (e) => {
  const d = e.target; if (!d.matches?.(".option") || !d.open) return;
  const box = $(".near", d);
  try {
    const c = await get(`/api/competitors/${state.area}/${d.dataset.kind}`);
    box.innerHTML = c.count ? `<b>${c.count}</b> on the map within ${c.within_km} km, shown as blue squares. Nearest: ${c.shops.slice(0, 4).map((s) => `${esc(s.name)} (${s.km} km)`).join(", ")}.` : `None on the map within ${c.within_km} km.`;
    showDots(c.shops);
  } catch (err) { box.textContent = err.message; }
}, true);

const q = $("#q"), hits = $("#hits"); let found = [], mark = -1, wait;
function closeHits() { hits.hidden = true; q.setAttribute("aria-expanded", "false"); q.removeAttribute("aria-activedescendant"); mark = -1; }
function drawHits() {
  hits.innerHTML = found.length ? found.map((p, i) => `<li role="option" id="hit-${i}" aria-selected="${i === mark}" data-i="${i}"><span>${esc(p.name)}</span><small>${p.kind}</small></li>`).join("")
    : `<li class="none">No place with that name in South Delhi.</li>`;
  hits.hidden = false; q.setAttribute("aria-expanded", "true");
  if (mark >= 0) { q.setAttribute("aria-activedescendant", `hit-${mark}`); $(`#hit-${mark}`).scrollIntoView({ block: "nearest" }); }
}
async function lookUp() {
  const text = q.value.trim(); if (text.length < 2) return closeHits();
  try { const r = await get(`/api/search?q=${encodeURIComponent(text)}`); if (text === q.value.trim()) { found = r; mark = -1; drawHits(); } }
  catch (e) { hits.innerHTML = `<li class="none">${esc(e.message)}</li>`; hits.hidden = false; }
}
const take = (p) => { q.value = p.name; closeHits(); state.asked = { area: p.area, name: p.name }; choose(p.area); };
q.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(lookUp, 120); });
q.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeHits();
  else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && found.length && !hits.hidden) { e.preventDefault(); mark = (mark + (e.key === "ArrowDown" ? 1 : -1) + found.length) % found.length; drawHits(); }
});
$("#search").addEventListener("submit", async (e) => { e.preventDefault(); clearTimeout(wait); const picked = mark; if (picked < 0) await lookUp(); const p = found[Math.max(0, picked)]; if (p && q.value.trim().length > 1) take(p); });
hits.addEventListener("mousedown", (e) => { const li = e.target.closest("[data-i]"); if (li) { e.preventDefault(); take(found[li.dataset.i]); } });
q.addEventListener("blur", () => setTimeout(closeHits, 120));

// ---- the map -----------------------------------------------------------------------------------------------
function clearDots() { dots.forEach((d) => d.remove()); dots = []; }
function showDots(shops) {
  clearDots(); if (!map) return;
  dots = shops.map((s) => { const el = document.createElement("div"); el.className = "pin"; el.title = s.name; return new maplibregl.Marker({ element: el }).setLngLat([s.lon, s.lat]).addTo(map); });
}
let squares = null;
function flyTo(id) {
  const f = squares?.features.find((x) => x.id === id); if (!f || !map) return;
  const [[w, s], , [e, n]] = f.geometry.coordinates[0];
  map.easeTo({ center: [(w + e) / 2, (s + n) / 2], zoom: Math.max(map.getZoom(), 13.4), duration: calm ? 0 : 700 });
}
function paint() {
  if (!map?.getLayer("gap")) return;
  const k = state.view === "best" ? state.kind : "any";
  for (const [layer, v] of [["gap", 2], ["hint", 1], ["unmapped", -1]]) map.setFilter(layer, ["==", ["get", `v_${k}`], v]);
  map.setFilter("picked", ["in", ["id"], ["literal", [state.area, state.other].filter((v) => v !== null)]]);
}
async function drawMap() {
  const m = state.meta, [w, s, e, n] = m.bounds, line = (c, a, b) => ({ "line-color": c, "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 11, a, 16, b] });
  const road = (kind) => ["==", ["get", "kind"], kind], source = (name) => ({ type: "geojson", data: `/api/basemap/${name}` });
  squares = await get("/api/map");
  const outside = { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[[70, 20], [85, 20], [85, 35], [70, 35], [70, 20]], [[w, s], [w, n], [e, n], [e, s], [w, s]]] } };
  map = new maplibregl.Map({
    container: "map", bounds: [w, s, e, n], fitBoundsOptions: { padding: 14 }, minZoom: 10, maxZoom: 17, maxBounds: [w - 0.12, s - 0.1, e + 0.12, n + 0.1], dragRotate: false, pitchWithRotate: false, attributionControl: false,
    style: { version: 8, sources: { land: source("land"), roads: source("roads"), metro: source("metro"), squares: { type: "geojson", data: squares }, outside: { type: "geojson", data: outside } },
      layers: [
        { id: "bg", type: "background", paint: { "background-color": "#e6ecea" } },
        { id: "land", type: "fill", source: "land", paint: { "fill-color": ["match", ["get", "kind"], "green", "#c9dcc9", "water", "#a5c8d6", "market", "#d8d3dd", "industry", "#dadcd8", "closed", "#dde0db", "homes", "#edf1f0", "#e6ecea"] } },
        { id: "river", type: "line", source: "roads", filter: road("river"), paint: line("#a5c8d6", 1, 5) },
        { id: "street", type: "line", source: "roads", minzoom: 12, filter: road("street"), paint: line("#ffffff", 0.5, 7) },
        { id: "local", type: "line", source: "roads", filter: road("local"), paint: line("#ffffff", 1.1, 11) },
        { id: "main", type: "line", source: "roads", filter: road("main"), paint: line("#b4c3c5", 1.3, 13) },
        { id: "unmapped", type: "fill", source: "squares", filter: ["==", ["id"], -1], paint: { "fill-pattern": "dots" } },
        { id: "gap", type: "fill", source: "squares", filter: ["==", ["id"], -1], paint: { "fill-color": "#f0ac00", "fill-opacity": 0.85 } },
        { id: "hint", type: "fill", source: "squares", filter: ["==", ["id"], -1], paint: { "fill-pattern": "hatch" } },
        { id: "grid", type: "line", source: "squares", minzoom: 12, paint: { "line-color": "#48646a", "line-opacity": 0.22, "line-width": 0.7 } },
        { id: "metro-line", type: "line", source: "roads", filter: road("metro"), paint: { ...line("#2c7480", 1.4, 4), "line-dasharray": [2.5, 1.5] } },
        { id: "hit", type: "fill", source: "squares", paint: { "fill-opacity": 0 } },
        { id: "outside", type: "fill", source: "outside", paint: { "fill-color": "#f7faf9", "fill-opacity": 0.72 } },
        { id: "picked", type: "line", source: "squares", filter: ["==", ["id"], -1], paint: { "line-color": "#10333a", "line-width": 4 } },
        { id: "stations", type: "circle", source: "metro", minzoom: 11.5, paint: { "circle-radius": 4, "circle-color": "#fff", "circle-stroke-color": "#2c7480", "circle-stroke-width": 2 } },
        { id: "station-names", type: "symbol", source: "metro", minzoom: 12.6, layout: { "text-field": ["get", "name"], "text-font": ["Anek"], "text-size": 14, "text-offset": [0, 0.9], "text-anchor": "top" }, paint: { "text-color": "#10333a", "text-halo-color": "#ffffff", "text-halo-width": 1.6 } },
      ] },
  });
  const drawn = (size, colour, on) => {                     // small patterns, made here instead of downloaded
    const data = new Uint8Array(size * size * 4);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (on(x, y)) data.set(colour, (y * size + x) * 4);
    return { width: size, height: size, data };
  };
  const patterns = { hatch: drawn(12, [222, 156, 0, 255], (x, y) => (x + y) % 12 < 5), dots: drawn(12, [72, 100, 106, 120], (x, y) => x % 12 < 2 && y % 12 < 2) };
  map.setMissingStyleImageResolver((id) => { if (patterns[id] && !map.hasImage(id)) map.addImage(id, patterns[id], { pixelRatio: 1.5 }); });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  map.touchZoomRotate.disableRotation();
  map.on("click", (ev) => {
    const [f] = map.queryRenderedFeatures(ev.point, { layers: ["hit"] });
    if (f) { note.textContent = ""; choose(f.id, false); }
    else { note.textContent = "Outside this map. It covers South Delhi only."; setTimeout(() => (note.textContent = ""), 3500); }
  });
  map.on("mousemove", (ev) => { map.getCanvas().style.cursor = map.queryRenderedFeatures(ev.point, { layers: ["hit"] }).length ? "pointer" : "not-allowed"; });
  map.once("load", () => { note.textContent = ""; paint(); if (state.area !== null) flyTo(state.area); document.body.dataset.ready = "1"; });
}

// ---- start -------------------------------------------------------------------------------------------------
try {
  state.meta = await get("/api/meta");
  $("#footer").innerHTML = `Shop map: ${esc(state.meta.shops_date)}. Roads and land: Nov 2026. Data \u00a9 <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL), Overture Maps, Google Open Buildings, DataMeet.`;
  const asked = /^#\d+$/.test(location.hash) ? Number(location.hash.slice(1)) : null;
  if (asked !== null) state.area = asked;
  open("place");
  await document.fonts.load("16px Anek").catch(() => {});
  await drawMap();
} catch (e) {
  document.body.dataset.ready = "1";
  if (!state.meta) view.innerHTML = problem(e);
  note.textContent = state.meta ? "The map could not be drawn. Search still works." : "";
}
