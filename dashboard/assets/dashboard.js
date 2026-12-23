// Edge AI Migration Dashboard — client bridge.
// Offline: all code is local. Polls /state from the lab coordinator on
// 127.0.0.1:8080 at 2 Hz. If the coordinator is unreachable, the view
// stays functional and shows the last known state with a stale badge,
// so a tunnel drop never blanks the kiosk.

const POLL_URL = "http://127.0.0.1:8080/state";
const POLL_MS = 500;

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

// --- Tab switcher -----------------------------------------------------
$$(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".tab").forEach((b) => b.classList.remove("is-active"));
    $$(".view").forEach((v) => v.classList.remove("is-active"));
    btn.classList.add("is-active");
    $("#view-" + btn.dataset.view).classList.add("is-active");
  });
});

// --- Clock ------------------------------------------------------------
setInterval(() => {
  $("#clock-tag").textContent = new Date().toISOString().replace("T", " ").slice(0, 19) + "Z";
}, 1000);

// --- Static milestone status (would be pulled from docs/execution-status
// in a later pass; for now baked in so the Overview card is honest about
// what's VERIFIED vs IN_PROGRESS).
const MILESTONE_STATE = {
  M0: "verified", M1: "verified", M2: "inprog",
  M3: "inprog",   M4: "inprog",   M5: "",
  M6: "inprog",   M7: "inprog",   M8: "",
};
$$(".milestones li").forEach((li) => {
  const m = li.dataset.m;
  if (MILESTONE_STATE[m]) li.classList.add(MILESTONE_STATE[m]);
});

// --- State layer ------------------------------------------------------
let lastState = null;
let lastGoodTs = 0;
const scenesHistory = [];
const disagreements = [];
const logTrail = [];

async function fetchState() {
  try {
    const res = await fetch(POLL_URL, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const s = await res.json();
    lastState = s;
    lastGoodTs = Date.now();
    render(s);
  } catch (e) {
    renderStale(e);
  }
}

function fmt(n, digits = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toFixed(digits);
}

function renderStale(err) {
  const ageS = lastGoodTs ? ((Date.now() - lastGoodTs) / 1000).toFixed(1) : "—";
  $("#phase-badge").textContent = `coord stale ${ageS}s`;
  $("#phase-badge").className = "badge badge-warn";
  logTrail.unshift({ t: new Date().toISOString(), m: `coordinator unreachable: ${err.message}` });
  renderLog();
}

function render(s) {
  // Top bar
  $("#session-id").textContent = (s.id || "—").slice(0, 10);
  $("#session-demo").textContent = s.demo || "—";
  $("#session-frame").textContent = s.frame ?? "—";
  const phase = s.phase || "—";
  const badge = $("#phase-badge");
  badge.textContent = phase;
  badge.className = "badge " + (s.error ? "badge-err"
                                : phase === "display" || phase === "run" ? "badge-ok"
                                : phase === "idle" ? "" : "badge-warn");

  // Worker online badges
  const online = s.online || {};
  renderOnline("jetson", online.jetson);
  renderOnline("verdin", online.toradex);

  // Diag raw
  $("#raw-state").textContent = JSON.stringify(s, null, 2);

  // Live comparison
  if (s.shown) {
    renderScene("j", s.shown.results.jetson, s.shown.frame);
    renderScene("v", s.shown.results.toradex, s.shown.frame);
    recordScene(s.shown);
  }
}

function renderOnline(which, backend) {
  const el = which === "jetson" ? $("#jetson-online") : $("#verdin-online");
  const prefix = which === "jetson" ? "#jetson-" : "#verdin-";
  if (backend) {
    el.textContent = backend;
    el.className = "badge badge-ok";
    $(prefix + "backend").textContent = backend;
  } else {
    el.textContent = "offline";
    el.className = "badge";
    $(prefix + "backend").textContent = "—";
  }
}

function renderScene(side, result, frame) {
  if (!result) return;
  const idSel = side === "j" ? "#scene-idx-j" : "#scene-idx-v";
  const msSel = side === "j" ? "#scene-ms-j" : "#scene-ms-v";
  const occSel = side === "j" ? "#scene-occ-j" : "#scene-occ-v";
  const totSel = side === "j" ? "#scene-tot-j" : "#scene-tot-v";
  const lotSel = side === "j" ? "#lot-jetson" : "#lot-verdin";
  const slots = result.slots || [];
  const totalMs = result.latency_ms ?? result.lat_ms ?? "—";
  $(idSel).textContent = result.index ?? "—";
  $(msSel).textContent = typeof totalMs === "number" ? fmt(totalMs, 2) : totalMs;
  $(occSel).textContent = slots.filter((x) => (typeof x === "object" ? x.occ : x) === "occupied" || x === 1 || x === "1" || (typeof x === "object" && x.label === "occupied")).length;
  $(totSel).textContent = slots.length;
  // Render slot overlays — procedural grid layout when no bbox hints.
  const lot = $(lotSel);
  lot.innerHTML = "";
  const cols = Math.ceil(Math.sqrt(slots.length));
  const rows = Math.ceil(slots.length / cols);
  const w = 100 / cols, h = 100 / rows;
  slots.forEach((slot, i) => {
    const label = typeof slot === "object" ? (slot.label || slot.occ) : (slot === 1 ? "occupied" : "empty");
    const div = document.createElement("div");
    div.className = "slot " + (label === "occupied" || label === 1 ? "occupied" : "empty");
    const r = Math.floor(i / cols), c = i % cols;
    const pad = 1.2;
    div.style.left = (c * w + pad) + "%";
    div.style.top = (r * h + pad) + "%";
    div.style.width = (w - 2 * pad) + "%";
    div.style.height = (h - 2 * pad) + "%";
    div.textContent = (typeof slot === "object" && slot.id) ? slot.id : (i + 1);
    lot.appendChild(div);
  });
}

function recordScene(shown) {
  // Push to history & disagreement list.
  const key = `${shown.frame}`;
  if (scenesHistory.length && scenesHistory[scenesHistory.length - 1].key === key) return;
  scenesHistory.push({ key, shown });
  const j = shown.results.jetson || {};
  const v = shown.results.toradex || {};
  const n = Math.min((j.slots || []).length, (v.slots || []).length);
  for (let i = 0; i < n; i++) {
    const jl = labelOf((j.slots || [])[i]);
    const vl = labelOf((v.slots || [])[i]);
    if (jl !== vl) {
      disagreements.unshift({ frame: shown.frame, slot: i, jetson: jl, verdin: vl });
    }
  }
  renderDisagreements();
}

function labelOf(s) {
  if (s === undefined) return undefined;
  if (typeof s === "object") return s.label || s.occ;
  if (s === 1 || s === "1" || s === "occupied") return "occupied";
  return "empty";
}

function renderDisagreements() {
  const el = $("#disagree-list");
  if (!disagreements.length) {
    el.innerHTML = '<p class="muted">No disagreements observed yet.</p>';
    return;
  }
  el.innerHTML = disagreements.slice(0, 12).map((d) =>
    `<div class="entry">frame ${d.frame} · slot ${d.slot} ·
      jetson <b>${d.jetson}</b> · verdin <b>${d.verdin}</b></div>`
  ).join("");
}

function renderLog() {
  const el = $("#log-trail");
  el.innerHTML = logTrail.slice(0, 20).map((row) =>
    `<div class="row"><b>${row.t.slice(11, 19)}</b> ${escapeHtml(row.m)}</div>`
  ).join("");
}

function escapeHtml(s) {
  return String(s).replace(/[<>&"]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;" }[c]));
}

// --- Bench chart: render whatever benchmark-aggregator writes to window.__BENCH
// (loadBench() is intended to be called by report.py-generated HTML or
// a manual drop; keeps the dashboard useful even without live results)
function renderBenchChart(rows) {
  if (!rows || !rows.length) return;
  const svg = document.getElementById("latency-chart");
  const W = 1200, H = 320, pad = { l: 60, r: 20, t: 20, b: 50 };
  const max = Math.max(...rows.map((r) => r.p99 || r.p95 || r.p50 || 1)) * 1.1;
  const bw = (W - pad.l - pad.r) / rows.length * 0.65;
  const gap = (W - pad.l - pad.r) / rows.length;
  let s = "";
  rows.forEach((r, i) => {
    const h = ((r.p50 || 0) / max) * (H - pad.t - pad.b);
    const h95 = ((r.p95 || 0) / max) * (H - pad.t - pad.b);
    const x = pad.l + i * gap + (gap - bw) / 2;
    const cls = r.dut.includes("jetson") ? "bar-jetson" : (r.dut.includes("verdin") ? "bar-verdin" : "bar-host");
    s += `<rect class="${cls}" x="${x}" y="${H - pad.b - h}" width="${bw}" height="${h}" opacity="0.9"/>`;
    s += `<rect class="${cls}" x="${x + bw * 0.1}" y="${H - pad.b - h95}" width="${bw * 0.8}" height="2" opacity="1"/>`;
    s += `<text x="${x + bw / 2}" y="${H - pad.b + 16}" text-anchor="middle" fill="#8a94a6" font-family="ui-monospace" font-size="11">${r.dut}</text>`;
    s += `<text x="${x + bw / 2}" y="${H - pad.b + 30}" text-anchor="middle" fill="#5a6478" font-family="ui-monospace" font-size="10">${r.backend}</text>`;
  });
  s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${H - pad.b}" y2="${H - pad.b}" stroke="#273142"/>`;
  for (let i = 0; i <= 4; i++) {
    const y = pad.t + i * (H - pad.t - pad.b) / 4;
    const v = (max - i * max / 4).toFixed(1);
    s += `<text x="${pad.l - 10}" y="${y + 4}" text-anchor="end" fill="#8a94a6" font-family="ui-monospace" font-size="11">${v}</text>`;
    s += `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y}" y2="${y}" stroke="#1a2230"/>`;
  }
  svg.innerHTML = s;
}

function renderBenchRows(rows) {
  const tb = $("#bench-rows");
  if (!rows || !rows.length) return;
  tb.innerHTML = rows.map((r) => `
    <tr>
      <td>${r.dut}</td><td>${r.backend}</td><td>${r.precision}</td>
      <td>${fmt(r.p50)}</td><td>${fmt(r.p95)}</td><td>${fmt(r.p99)}</td>
      <td>${fmt(r.ips, 0)}</td><td>${r.n}</td><td>${r.started_at || "—"}</td>
    </tr>`).join("");
}

// If window.__BENCH already seeded by a sidecar <script>, render it now.
if (typeof window.__BENCH !== "undefined") {
  renderBenchRows(window.__BENCH);
  renderBenchChart(window.__BENCH);
}

// Poll loop
fetchState();
setInterval(fetchState, POLL_MS);
