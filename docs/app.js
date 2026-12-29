"use strict";

const DATA = "data/";
const HORIZONS = ["1", "5", "20"];
const SEGMENTS = [
  ["rvol", "Volumen"], ["catalyst", "Catalizador"], ["move", "Subida"], ["close", "Cierre"], ["size", "Tamaño"],
];

const $ = (sel) => document.querySelector(sel);

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function safeUrl(u) {
  try { const url = new URL(u); return ["http:", "https:"].includes(url.protocol) ? url.href : "#"; }
  catch { return "#"; }
}
async function getJSON(path) {
  const res = await fetch(DATA + path, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

const fmtPct = (v, digits = 1) => (v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(digits)}%`);
const signCls = (v) => (v == null ? "dim" : v > 0 ? "pos" : v < 0 ? "neg" : "");
function fmtMoney(v) {
  if (v == null) return "—";
  if (v >= 1e12) return `${(v / 1e12).toFixed(2)} B$`;
  if (v >= 1e9) return `${(v / 1e9).toFixed(1)} mil M$`;
  return `${(v / 1e6).toFixed(0)} M$`;
}
function fmtDate(iso) {
  return new Date(iso + "T12:00:00").toLocaleDateString("es-ES", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}
function timeAgo(iso) {
  const h = (Date.now() - new Date(iso)) / 36e5;
  if (h < 1) return `hace ${Math.max(1, Math.round(h * 60))} min`;
  if (h < 48) return `hace ${Math.round(h)} h`;
  return `hace ${Math.round(h / 24)} d`;
}
function qualityClass(q) {
  if (q >= 0.8) return "q-high";
  if (q >= 0.5) return "q-mid";
  if (q >= 0.25) return "q-low";
  return "q-none";
}

/* ---------- Top del día ---------- */

/* ---------- Reloj de Wall Street en hora española ---------- */

// Festivos de la bolsa de Nueva York (cerrada) y cierres anticipados (13:00 en Nueva York)
const NYSE_HOLIDAYS = new Set([
  "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
  "2026-09-07", "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26",
  "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
]);
const NYSE_EARLY_CLOSE = new Set(["2026-11-27", "2026-12-24", "2027-07-02", "2027-11-26"]);

// Partes de una fecha vista desde una zona horaria
function zoned(date, tz) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", {
    timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(date).map((x) => [x.type, x.value]));
  return { y: +p.year, m: +p.month, d: +p.day, h: +p.hour % 24, mi: +p.minute, iso: `${p.year}-${p.month}-${p.day}` };
}

// Instante (Date) de una hora "de pared" en Nueva York, con su horario de verano/invierno correcto
function nyTime(isoDay, h, mi) {
  const [y, m, d] = isoDay.split("-").map(Number);
  let t = Date.UTC(y, m - 1, d, h, mi);
  for (let k = 0; k < 2; k++) {  // dos pasadas bastan para ajustar el desfase
    const z = zoned(new Date(t), "America/New_York");
    t -= (Date.UTC(z.y, z.m - 1, z.d, z.h, z.mi) - Date.UTC(y, m - 1, d, h, mi));
  }
  return new Date(t);
}

function nyseSession(isoDay) {
  const wd = new Date(isoDay + "T12:00:00Z").getUTCDay();
  if (wd === 0 || wd === 6 || NYSE_HOLIDAYS.has(isoDay)) return null;
  return { open: nyTime(isoDay, 9, 30), close: nyTime(isoDay, NYSE_EARLY_CLOSE.has(isoDay) ? 13 : 16, 0), early: NYSE_EARLY_CLOSE.has(isoDay) };
}

// Primera sesión de bolsa posterior a un día dado (fines de semana y festivos incluidos)
function nextSessionAfter(isoDay) {
  let day = isoDay, s = null;
  for (let k = 0; k < 10 && !s; k++) {
    const dt = new Date(day + "T12:00:00Z"); dt.setUTCDate(dt.getUTCDate() + 1);
    day = dt.toISOString().slice(0, 10); s = nyseSession(day);
  }
  return s && { ...s, day };
}

function marketClock(now = new Date()) {
  const es = (d) => d.toLocaleTimeString("es-ES", { timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit" });
  const dur = (ms) => {
    const m = Math.round(ms / 60000), h = Math.floor(m / 60);
    return h >= 24 ? `${Math.floor(h / 24)} d ${h % 24} h` : h ? `${h} h ${m % 60} min` : `${m} min`;
  };
  let day = zoned(now, "America/New_York").iso, s = nyseSession(day);
  const hours = (x) => `abre <b>${es(x.open)}</b> · cierra <b>${es(x.close)}</b>${x.early ? " (cierre anticipado)" : ""}`;
  if (s && now >= s.open && now < s.close) return `🟢 Wall Street <b>abierto</b> · ${hours(s)} hora española · cierra en ${dur(s.close - now)}`;
  // siguiente sesión
  for (let k = 0; k < 10 && !(s && now < s.open); k++) {
    const dt = new Date(day + "T12:00:00Z"); dt.setUTCDate(dt.getUTCDate() + 1);
    day = dt.toISOString().slice(0, 10); s = nyseSession(day);
  }
  const madrid = (d) => zoned(d, "Europe/Madrid").iso;
  const tomorrow = new Date(now.getTime() + 86400000);
  const when = madrid(s.open) === madrid(now) ? "hoy" : madrid(s.open) === madrid(tomorrow) ? "mañana"
    : s.open.toLocaleDateString("es-ES", { timeZone: "Europe/Madrid", weekday: "long", day: "numeric" });
  return `🔴 Wall Street <b>cerrado</b> · próxima sesión ${when}: ${hours(s)} hora española · abre en ${dur(s.open - now)}`;
}

function renderClock() {
  const el = $("#market-clock");
  if (el) el.innerHTML = marketClock();
}
renderClock();
setInterval(renderClock, 30000);

// Siguiente día laborable tras la sesión mostrada (no contempla festivos de EE.UU.)
function nextSession(iso) {
  const d = new Date(iso + "T12:00:00");
  do d.setDate(d.getDate() + 1); while (d.getDay() === 0 || d.getDay() === 6);
  return d.toISOString().slice(0, 10);
}

function marketPill(m) {
  const items = Object.values(m || {});
  if (!items.length) return "";
  return `<span class="pill" title="Variación del día de los índices (vía sus ETF SPY, QQQ, IWM)">Mercado: ${items
    .map((x) => `${esc(x.label)} <b class="${signCls(x.change_pct)}">${fmtPct(x.change_pct, 2)}</b>`).join(" · ")}</span>`;
}

// Termómetro del mercado (scanner/sentiment.py): 0 = miedo, 100 = euforia
function thermoPill(t) {
  if (!t) return "";
  const tip = t.parts.map((p) => `${p.label}: ${p.score}/100 (${p.text})`).join(" · ");
  return `<span class="pill thermo" title="${esc(tip)}">${t.icon} Termómetro: <b>${t.score}/100</b> · ${esc(t.label)}
    <button type="button" class="thermo-btn">ver detalle</button></span>`;
}

function thermoDetail(t) {
  if (!t) return "";
  return `<div class="thermo-box" hidden>
    <div class="thermo-bar"><span style="left:${t.score}%"></span></div>
    <div class="thermo-scale"><span>😨 Miedo</span><span>Neutral</span><span>Euforia ☀️</span></div>
    <ul>${t.parts.map((p) => `<li><b>${esc(p.label)}</b> ${p.score}/100 <span class="dim">— ${esc(p.text)}</span></li>`).join("")}</ul>
    <p class="hint">Mide el ambiente general del mercado (0 = miedo, 100 = euforia); no dice si mañana subirá.
      Con los datos de octubre y noviembre, comprar al día siguiente de un termómetro <b>de 60 o más</b> salió peor (todas las selecciones: 43% de aciertos frente a 66%),
      y tras días de miedo, mejor: una acción que sube fuerte en un día malo muestra fuerza de verdad.
      Solo son 6 días de euforia: tómalo como aviso para ir con menos tamaño, no como regla. En el Laboratorio tienes el filtro «Termómetro» para comprobarlo.</p></div>`;
}

// Auditoría 20/24-nov: hueco de apertura > 15% y cierre lejos del máximo del día -> las 2-3 sesiones
// siguientes suelen ir mal (32% de aciertos con +3%/−5%/3s, n=19). Las OPAs no cuentan: se quedan planas.
function gapWarning(r) {
  if (r.gap_pct == null || r.gap_pct < 15 || r.close_strength == null || r.close_strength >= 0.8) return "";
  if (["takeover", "acquisition"].includes(r.catalyst?.type)) return "";
  return `<div class="warn-box">⚠️ <b>Abrió con un hueco de ${fmtPct(r.gap_pct)} y cerró lejos del máximo del día.</b>
    La subida se hizo en la apertura y luego vendieron: en el histórico, este tipo acierta solo ~1 de cada 3 a +3%.</div>`;
}

// Auditoría del 8-dic: "sin noticia clara" es el peor grupo del histórico (−2,8% a 5 sesiones, −16% a 20)
function noNewsWarning(r) {
  if (r.catalyst?.type !== "none") return "";
  return `<div class="warn-box">⚠️ <b>Sube sin noticia clara.</b> En el histórico es el peor grupo: de media −2,8% a las 5 sesiones
    y −16% a las 20. Sin un motivo, la subida suele desinflarse.</div>`;
}

function earningsWarning(e) {
  if (!e || e.timing !== "upcoming") return "";
  const at = new Date(e.at);
  const ny = at.toLocaleString("en-US", { timeZone: "America/New_York", hour: "2-digit", minute: "2-digit", hour12: false });
  const when = ny >= "16:00" ? "tras el cierre" : ny <= "09:30" ? "antes de la apertura" : `a las ${ny} (NY)`;
  const day = at.toLocaleDateString("es-ES", { timeZone: "America/New_York", weekday: "long", day: "numeric", month: "short" });
  return `<div class="warn-box">⚠️ <b>Presenta resultados el ${esc(day)}, ${esc(when)}.</b> La subida de hoy fue antes de conocerlos: riesgo de movimiento brusco en cualquier sentido.</div>`;
}

function renderSummary(d) {
  const f = d.filters;
  // "PRE" tras medianoche de Nueva York es el premercado del día SIGUIENTE: el cierre ya es definitivo
  const provisional = d.market_state === "REGULAR";
  const isLatest = $("#date-select").value === "" || $("#date-select").value === $("#date-select").options[0]?.value;
  $("#summary").innerHTML = `
    <span class="pill">Última sesión cerrada: <b>${esc(fmtDate(d.date))}</b></span>
    ${isLatest && !provisional ? `<span class="pill" title="El escaneo se lanza tras el cierre de Wall Street (22:00 h en España) y se reintenta varias veces por si GitHub lo retrasa; siempre antes de la apertura siguiente">Próxima: <b>${esc(fmtDate(nextSession(d.date)))}</b>, de madrugada (como tarde ≈ 12:30 h)</span>` : ""}
    ${typeof labTodaySummary === "function" ? labTodaySummary(d) : ""}
    ${extrasPill(d)}
    ${thermoPill(d.sentiment)}
    ${marketPill(d.market)}
    <span class="pill"><b>${d.universe.raw_gainers}</b> suben &gt;${f.min_change_pct}% · <b>${d.universe.passed_filters}</b> pasan filtros</span>
    <span class="pill">Cap. &gt; ${fmtMoney(f.min_market_cap)} · Precio &gt; ${f.min_price}$ · RVOL &gt; ${f.min_rvol}</span>
    ${provisional ? `<span class="pill warn">Datos provisionales: escaneo con el mercado abierto</span>` : ""}
    ${thermoDetail(d.sentiment)}`;
  $("#updated").textContent = `Actualizado ${new Date(d.generated_at).toLocaleString("es-ES")}`;
}

// Qué hay detrás de cada color de la puntuación (pesos y escalas de scanner/scoring.py)
function scoreExplain(r, k, pts) {
  const p = `${pts.toFixed(1)} de`;
  const avgMoney = r.avg_volume && r.price ? r.avg_volume * r.price : null;
  switch (k) {
    case "rvol": return `Volumen: ${p} 30 pts. Hoy negoció ${r.rvol.toFixed(1)}× su volumen medio (1,5× = 0 pts; 6× o más = 30).`;
    case "catalyst": return `Catalizador: ${p} 30 pts. «${r.catalyst?.label || "—"}»: resultados, OPA o aprobación FDA puntúan alto; sin noticia clara, poco.`;
    case "move": return `Subida: ${p} 20 pts. Subió ${fmtPct(r.change_pct)} (6 % = 0 pts; 26 % o más = 20).`;
    case "close": return `Cierre: ${p} 10 pts. Cerró al ${Math.round((r.close_strength || 0) * 100)} % del rango del día (100 % = en el máximo, señal de fuerza).`;
    case "size": return `Tamaño: ${p} 10 pts. Capitalización ${fmtMoney(r.market_cap)} (1.000 M$ = 0 pts; 100.000 M$ = 10). Dinero negociado hoy ${fmtMoney(r.dollar_volume)}; media diaria ${fmtMoney(avgMoney)}. Con menos de 100 M$ al día los precios dan más saltos.`;
  }
  return "";
}

function scoreBar(r) {
  const parts = r.score_parts || {};
  const tip = (k) => esc(scoreExplain(r, k, parts[k] || 0));
  const segs = SEGMENTS.map(([k]) => `<span class="seg-${k}" style="width:${parts[k] || 0}%" title="${tip(k)}"></span>`).join("");
  return `
    <div class="score">
      <div class="score-top"><span>Puntuación</span><b class="num">${r.score.toFixed(0)}/100</b></div>
      <div class="bar" role="img" aria-label="Puntuación ${r.score} de 100">${segs}</div>
      <div class="legend">${SEGMENTS.map(([k, l]) => `<span title="${tip(k)}"><i class="seg-${k}"></i>${l} ${(parts[k] || 0).toFixed(0)}</span>`).join("")}</div>
      <details class="score-why"><summary>¿Qué significa cada color?</summary>
        <ul>${SEGMENTS.map(([k]) => `<li><i class="seg-${k}"></i>${tip(k)}</li>`).join("")}</ul>
      </details>
    </div>`;
}

const ATH_BADGE = {
  new_ath: ["🚀 Máx. histórico", "ath-new"],
  near: ["🔝 Cerca de máximos", "ath-near"],
  rebound: ["↩️ Rebote", "ath-rebound"],
};

function athTitle(a) {
  const since = a.short_history ? ` · cotiza solo desde ${fmtDate(a.listed_since)}` : "";
  return `Máximo histórico ${a.ath} $ el ${fmtDate(a.ath_date)}${since}`;
}

function athBadge(a) {
  const b = a && ATH_BADGE[a.status];
  return b ? `<span class="ath ${b[1]}" title="${esc(athTitle(a))}">${b[0]}</span>` : "";
}

// Distancia al máximo de 52 semanas y al histórico en una sola métrica
function athMetric(r) {
  const a = r.ath && !r.ath.suspect ? r.ath : null;  // histórico no fiable: no lo mostramos
  const hist = a ? `${fmtPct(a.pct_from_ath, 0)}${a.short_history ? "*" : ""}` : "—";
  return `<div class="metric" title="${a ? esc(athTitle(a)) : ""}"><span class="k">vs máx. 52s / hist.</span>
    <span class="v num"><span class="${signCls(r.pct_from_52w_high)}">${fmtPct(r.pct_from_52w_high, 0)}</span> / <span class="${signCls(a?.pct_from_ath)}">${hist}</span></span></div>`;
}

function repeatBadge(a) {
  if (!a || a.count < 2) return "";
  const prev = a.previous.map(fmtDate).join(", ");
  return `<span class="repeat" title="Ya salió el ${esc(prev)}">🔁 ${a.count}ª vez en ${a.window} sesiones</span>`;
}

// Filas de tabla con las primeras `limit` visibles y un botón para mostrar el resto
function rowsWithMore(rows, limit, noun) {
  if (rows.length <= limit) return rows.join("");
  const hidden = rows.slice(limit).map((r) => r.replace("<tr", '<tr class="more-row" hidden'));
  return rows.slice(0, limit).join("") + hidden.join("") +
    `<tr class="more-toggle"><td colspan="99"><button type="button">Ver ${rows.length - limit} ${noun} más</button></td></tr>`;
}
document.addEventListener("click", (e) => {
  if (e.target.classList.contains("thermo-btn")) {
    const box = $("#summary .thermo-box");
    box.hidden = !box.hidden;
    e.target.textContent = box.hidden ? "ver detalle" : "ocultar";
    return;
  }
  if (e.target.classList.contains("extras-btn")) {
    $("#extras-title").scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  if (e.target.classList.contains("rule-only-btn")) {
    const cls = `only-s${e.target.dataset.slot}`, cards = $("#cards");
    const on = !cards.classList.contains(cls);
    cards.className = "cards" + (on ? ` ${cls}` : "");  // un filtro a la vez
    document.querySelectorAll(".rule-only-btn").forEach((b) => (b.textContent = "ver solo esas"));
    e.target.textContent = on ? "ver todas" : "ver solo esas";
    return;
  }
  const btn = e.target.closest(".more-toggle button");
  if (!btn) return;
  const tbody = btn.closest("tbody");
  tbody.querySelectorAll(".more-row").forEach((r) => (r.hidden = false));
  btn.closest("tr").remove();
});

function renderHolders(h) {
  const t = $("#holders-table");
  if (!h) { $("#holders-hint").textContent = ""; t.innerHTML = ""; return; }
  $("#holders-hint").textContent = h.tracked
    ? `${h.items.length} de las ${h.tracked} acciones del top de las últimas ${h.window} sesiones siguen por encima del cierre del día en que salieron.`
    : `Aparecerán aquí cuando haya selecciones de sesiones anteriores.`;
  if (!h.items.length) { t.innerHTML = ""; return; }
  t.innerHTML = `
    <thead><tr><th>Acción</th><th>Salió el</th><th>Catalizador</th><th class="r">Sesiones</th>
      <th class="r">Precio entonces</th><th class="r">Ahora</th><th class="r">Desde entonces</th>
      <th class="r" title="Distancia al cierre más alto desde que salió. 0% = en máximos">vs máx.</th>
      <th class="r" title="Volumen de la última sesión frente a su media de 20 sesiones">Vol. rel.</th></tr></thead>
    <tbody>${rowsWithMore(h.items.map((x) => `
      <tr><td><button type="button" class="sym-link" data-fund="${esc(x.symbol)}">${esc(x.symbol)}</button> <span class="dim">${esc(x.name.slice(0, 26))}</span>${x.appearances > 1 ? ` <span class="repeat">🔁 ${x.appearances}</span>` : ""}</td>
        <td>${esc(fmtDate(x.picked_on))}</td><td>${esc(x.catalyst_label)}</td>
        <td class="r num">${x.sessions_since}</td>
        <td class="r num">${x.picked_price.toFixed(2)}</td><td class="r num">${x.price.toFixed(2)}</td>
        <td class="r num pos">${fmtPct(x.change_since_pct)}</td>
        <td class="r num ${x.from_peak_pct < -5 ? "neg" : "dim"}">${fmtPct(x.from_peak_pct)}</td>
        <td class="r num">${x.last_rvol == null ? "—" : x.last_rvol.toFixed(1) + "×"}</td></tr>`), 15, "acciones")}
    </tbody>`;
}

let CURRENT_DAY = null;  // día mostrado (lo usa el plan de la regla guardada)

// Resultados con cierre fuerte que no cupieron en el Top 10 (scanner/extras.py, desde el 29-dic).
// Solo se enseñan las que cumplen alguna regla guardada; sin reglas guardadas, todas.
const EXTRA_RANK = 10;  // la primera de fuera es la n.º 11: así los filtros por puesto también valen
function matchingExtras(d) {
  const list = (d.extras || []).map((r, k) => ({ r, i: EXTRA_RANK + k }));
  const hasRules = typeof labSlots === "function" && labSlots().some(Boolean);
  return hasRules ? list.filter(({ r, i }) => labTodaySlots(r, i, d).length) : list;
}

function renderExtras(d) {
  const shown = matchingExtras(d), total = (d.extras || []).length;
  $("#extras-hint").textContent = !d.extras
    ? "En esta sesión todavía no se guardaban las acciones de fuera del Top (se guardan desde finales de diciembre de 2026)."
    : !total ? "Ninguna acción de resultados con cierre fuerte se quedó fuera del Top en esta sesión."
    : !shown.length ? `${total} de resultados con cierre fuerte ${total === 1 ? "se quedó" : "se quedaron"} fuera del Top, pero ninguna cumple tus reglas.`
    : "Pasan los filtros y cumplen tus reglas, pero no cupieron en el Top 10. Apúntalas en papel, sin abrirlas: estamos comprobando si rinden igual que las del Top.";
  $("#extra-cards").innerHTML = shown.map(({ r, i }) => card(r, i, true)).join("");
}

function extrasPill(d) {
  const n = matchingExtras(d).length;
  return n ? `<span class="pill" title="Acciones que cumplen tus reglas pero no cupieron en el Top 10. Están debajo del Top, solo para apuntar en papel">📋 Fuera del Top: <b>${n}</b> (solo papel) <button type="button" class="extras-btn">ver</button></span>` : "";
}

function card(r, i, extra = false) {
  const plan = typeof labTodayPlan === "function" ? labTodayPlan(r, i, CURRENT_DAY) : "";  // lab.js
  const slotCls = typeof labTodaySlots === "function" ? labTodaySlots(r, i, CURRENT_DAY).map((k) => ` rule-s${k}`).join("") : "";
  const c = r.catalyst;
  const sym = encodeURIComponent(r.symbol);
  const news = (r.news || []).slice(0, 3).map((n) => `
    <li><a href="${esc(safeUrl(n.link))}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>
      <span class="src">${esc(n.source)} · ${esc(timeAgo(n.published))}</span></li>`).join("");
  // Dinero negociado: hoy y media diaria (por debajo de 100 M$/día la regla 1 ha ido mucho peor)
  const moneyMetric = (r) => {
    const avg = r.avg_volume && r.price ? r.avg_volume * r.price : null;
    const low = avg != null && avg < 100e6;
    return `<div class="metric${low ? " low-liq" : ""}" title="Dinero negociado hoy (precio × acciones) y media diaria de los últimos meses${low ? ". Menos de 100 M$ al día: poca liquidez, más saltos y peores precios de compra" : ""}"><span class="k">Dinero hoy · media/día</span><span class="v num">${fmtMoney(r.dollar_volume)} · ${fmtMoney(avg)}${low ? " ⚠️" : ""}</span></div>`;
  };
  const metric = (k, v, cls = "") => `<div class="metric"><span class="k">${k}</span><span class="v num ${cls}">${v}</span></div>`;

  return `
  <article class="card${plan ? " has-rule" : ""}${extra ? " is-extra" : ""}${slotCls}">
    <div class="card-head">
      <div style="min-width:0">
        <div class="ticker"><span class="rank">${i + 1}</span><button type="button" class="symbol sym-link" data-fund="${esc(r.symbol)}" title="Ver ficha financiera">${esc(r.symbol)}</button>${typeof qualityBadge === "function" ? qualityBadge(r.quality, true) : ""}${athBadge(r.ath)}${repeatBadge(r.appearance)}</div>
        <div class="name" title="${esc(r.name)}">${esc(r.name)}</div>
      </div>
      <div class="change">
        <div class="pct num">${fmtPct(r.change_pct)}</div>
        <div class="price num">${r.price.toFixed(2)} $</div>
      </div>
    </div>

    <div class="catalyst">
      <span class="badge ${qualityClass(c.quality)}">${esc(c.label)}</span>
      <span class="note">${esc(c.note)}</span>
    </div>
    ${earningsWarning(r.earnings_event)}
    ${gapWarning(r)}
    ${noNewsWarning(r)}
    ${extra ? `<div class="paper-box">📝 <b>Solo papel.</b> Quedó fuera del Top 10: apúntala, pero no la operes todavía.</div>` : ""}
    ${plan}

    ${scoreBar(r)}

    <div class="metrics">
      ${metric("Vol. relativo", `${r.rvol.toFixed(1)}×`)}
      ${metric("Gap apertura", fmtPct(r.gap_pct), signCls(r.gap_pct))}
      ${metric("Cierre en rango", `${Math.round(r.close_strength * 100)}%`)}
      ${metric("Capitalización", fmtMoney(r.market_cap))}
      ${moneyMetric(r)}
      ${athMetric(r)}
      ${metric("Media 50 / 200", `${r.above_sma50 ? "▲" : "▼"} / ${r.above_sma200 ? "▲" : "▼"}`)}
    </div>

    ${news ? `<ul class="news">${news}</ul>` : `<p class="note">Sin titulares recientes encontrados.</p>`}

    <div class="links">
      <a href="https://finance.yahoo.com/quote/${sym}" target="_blank" rel="noopener noreferrer">Yahoo</a>
      <a href="https://www.tradingview.com/chart/?symbol=${sym}" target="_blank" rel="noopener noreferrer">Gráfico</a>
      <a href="https://finviz.com/quote.ashx?t=${sym}" target="_blank" rel="noopener noreferrer">Finviz</a>
    </div>
  </article>`;
}

async function loadDay(date) {
  const d = await getJSON(date ? `daily/${date}.json` : "latest.json");
  CURRENT_DAY = d;
  renderSummary(d);
  $("#cards").innerHTML = d.top.length
    ? d.top.map((r, i) => card(r, i)).join("")
    : `<p class="empty">Ninguna acción cumplió todos los filtros en esta sesión.</p>`;
  renderExtras(d);
  renderHolders(d.holding_up);
  fillHelp(d);
  return d;
}

function fillHelp(d) {
  const f = d.filters;
  $("#h-min").textContent = `${f.min_change_pct}% en el día`;
  $("#h-filters").innerHTML = [
    `Solo NYSE y Nasdaq (sin OTC), sin SPACs, warrants ni preferentes.`,
    `Capitalización mayor de ${fmtMoney(f.min_market_cap)} y precio mayor de ${f.min_price} $.`,
    `Más de ${fmtMoney(f.min_dollar_volume)} negociados en el día.`,
    `Volumen relativo (RVOL) mayor de ${f.min_rvol}× su media.`,
    `Si una empresa tiene varias clases de acción, solo se muestra la más líquida.`,
  ].map((t) => `<li>${esc(t)}</li>`).join("");
}

/* ---------- Seguimiento ---------- */

async function loadTracking() {
  let picks = [];
  try { picks = (await getJSON("history.json")).picks; } catch { /* aún no hay histórico */ }
  const t = $("#tracking-table");
  if (!picks.length) { t.innerHTML = `<tr><td class="empty">Todavía no hay histórico.</td></tr>`; return; }

  const cell = (p, h) => {
    const v = p.returns[h], ex = p.excess[h];
    if (v == null) return `<td class="r dim">pend.</td>`;
    return `<td class="r num"><span class="${signCls(v)}">${fmtPct(v)}</span> <span class="dim">(${fmtPct(ex)})</span></td>`;
  };
  const sorted = [...picks].sort((a, b) => b.date.localeCompare(a.date) || a.rank - b.rank);
  const lastDates = new Set([...new Set(sorted.map((p) => p.date))].slice(0, 5));  // últimas 5 sesiones visibles
  const visible = sorted.filter((p) => lastDates.has(p.date)).length;
  t.innerHTML = `
    <thead><tr><th>Fecha</th><th>#</th><th>Acción</th><th>Catalizador</th><th class="r">Subida día</th><th class="r">Punt.</th>
      ${HORIZONS.map((h) => `<th class="r">+${h} ${h === "1" ? "sesión" : "sesiones"}</th>`).join("")}</tr></thead>
    <tbody>${rowsWithMore(sorted.map((p) => `
      <tr><td>${esc(p.date)}</td><td class="dim">${p.rank}</td>
        <td><button type="button" class="sym-link" data-fund="${esc(p.symbol)}">${esc(p.symbol)}</button> <span class="dim">${esc(p.name.slice(0, 28))}</span>${p.quality ? ` <span class="qual q-${esc(p.quality)} small">${esc(p.quality)}</span>` : ""}</td>
        <td>${esc(p.catalyst_label)}</td>
        <td class="r num pos">${fmtPct(p.change_pct)}</td><td class="r num">${p.score.toFixed(0)}</td>
        ${HORIZONS.map((h) => cell(p, h)).join("")}</tr>`), visible, "selecciones")}
    </tbody>`;
}

/* ---------- Estadísticas ---------- */

const EMPTY_ROW = `<tr><td class="empty">Todavía no hay estadísticas.</td></tr>`;

function horizonTable(t, firstCol, groups) {
  const rows = Object.entries(groups || {});
  if (!rows.length) { t.innerHTML = EMPTY_ROW; return; }
  const cells = (s) => s
    ? `<td class="r num ${signCls(s.avg)}" title="Media; debajo, la mediana (menos sensible a casos extremos)">${fmtPct(s.avg, 2)}<small class="med ${signCls(s.median)}">med ${fmtPct(s.median, 2)}</small></td><td class="r num">${s.win_rate.toFixed(0)}%</td><td class="r num ${signCls(s.avg_excess)}">${fmtPct(s.avg_excess, 2)}</td><td class="r dim num">${s.n}</td>`
    : `<td class="r dim" colspan="4">sin datos aún</td>`;
  t.innerHTML = `
    <thead>
      <tr><th rowspan="2">${firstCol}</th><th class="r" rowspan="2">Casos</th>
        ${HORIZONS.map((h) => `<th class="r" colspan="4">+${h} ${h === "1" ? "sesión" : "sesiones"}</th>`).join("")}</tr>
      <tr>${HORIZONS.map(() => `<th class="r">Media</th><th class="r">% aciertos</th><th class="r">vs SPY</th><th class="r">n</th>`).join("")}</tr>
    </thead>
    <tbody>${rows.map(([k, s]) => `
      <tr${k === "all" ? ' style="font-weight:700"' : ""}><td>${esc(s.label)}</td><td class="r num">${s.count}</td>
        ${HORIZONS.map((h) => cells(s.horizons[h])).join("")}</tr>`).join("")}
    </tbody>`;
}

function holdTable(t, sig) {
  if (!sig) { t.innerHTML = EMPTY_ROW; return; }
  t.innerHTML = `
    <thead><tr><th>A las 5 sesiones…</th><th class="r">Casos</th><th class="r">Media sesión 5→20</th>
      <th class="r">Mediana</th><th class="r">% que siguió subiendo</th></tr></thead>
    <tbody>${Object.values(sig).map(({ label, stats: s }) => `
      <tr><td>${esc(label)}</td>${s
        ? `<td class="r num">${s.n}</td><td class="r num ${signCls(s.avg)}">${fmtPct(s.avg, 2)}</td><td class="r num ${signCls(s.median)}">${fmtPct(s.median, 2)}</td><td class="r num">${s.win_rate.toFixed(0)}%</td>`
        : `<td class="r dim" colspan="4">sin datos aún (hacen falta 20 sesiones)</td>`}</tr>`).join("")}
    </tbody>`;
}

async function loadStats() {
  let stats = {};
  try { stats = await getJSON("stats.json"); } catch { /* aún no hay estadísticas */ }
  const cats = stats.catalysts || {};
  const sorted = Object.fromEntries(Object.entries(cats).sort(([a, x], [b, y]) => (a === "all" ? -1 : b === "all" ? 1 : y.count - x.count)));
  horizonTable($("#stats-table"), "Catalizador", sorted);
  horizonTable($("#stats-score"), "Puntuación", stats.score_buckets);
  horizonTable($("#stats-ath"), "Respecto al máximo histórico", stats.ath_buckets);
  horizonTable($("#stats-quality"), "Calidad", stats.quality_buckets);
  horizonTable($("#stats-appearance"), "Aparición", stats.appearance);
  holdTable($("#stats-hold"), stats.hold_signal);
}

/* ---------- Navegación ---------- */

function setupTabs() {
  const loaded = {};
  const loaders = { tracking: loadTracking, stats: loadStats, lab: () => loadLab() };  // loadLab está en lab.js
  document.querySelectorAll(".tabs button").forEach((btn) => btn.addEventListener("click", () => {
    const tab = btn.dataset.tab;
    document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b === btn));
    document.querySelectorAll(".tab-panel").forEach((p) => (p.hidden = p.id !== `tab-${tab}`));
    $("#date-select").parentElement.style.visibility = tab === "today" ? "visible" : "hidden";
    // la regla del Laboratorio vive en la dirección (#lab=...); al salir de él se limpia para no volver ahí al recargar
    if (tab !== "lab" && location.hash.startsWith("#lab")) history.replaceState(null, "", location.pathname + location.search);
    if (loaders[tab] && !loaded[tab]) { loaded[tab] = true; loaders[tab](); }
  }));
}

async function init() {
  setupTabs();
  try {
    const latest = await loadDay(null);
    let dates = [latest.date];
    try { dates = await getJSON("dates.json"); } catch { /* opcional */ }
    const sel = $("#date-select");
    sel.innerHTML = dates.map((d) => `<option value="${esc(d)}">${esc(fmtDate(d))}</option>`).join("");
    sel.value = latest.date;
    sel.addEventListener("change", () => loadDay(sel.value));
  } catch (e) {
    $("#cards").innerHTML = `<p class="empty">No se pudieron cargar los datos (${esc(e.message)}).<br>Si abres el archivo directamente, usa un servidor local: <code>python -m http.server -d docs</code></p>`;
  }
}

init();
