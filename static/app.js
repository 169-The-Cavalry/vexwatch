// VEX Watch front end: a tiny single-page app with four screens.
//
//   #/events                     choose a tournament
//   #/event/<id>                 match list for your teams (the front screen)
//   #/event/<id>/team/<teamId>   one team's page
//   #/settings                   team pattern (e.g. 169*)
//
// The server does all the work; this file fetches JSON and draws it.

// ------------------------------------------------------------------ storage
// localStorage remembers your choices on this device. It can be unavailable
// (private browsing), so every use is wrapped in try/catch.
const store = {
  get(key, fallback) {
    try { const v = localStorage.getItem("vexwatch." + key); return v === null ? fallback : v; }
    catch { return fallback; }
  },
  set(key, value) {
    try {
      if (value === null) localStorage.removeItem("vexwatch." + key);
      else localStorage.setItem("vexwatch." + key, value);
    } catch { /* not saved; that's OK */ }
  },
};

const state = {
  config: null,
  serverAnchor: 0,    // server's time at the last fetch...
  clientAnchor: 0,    // ...and the phone's time at that moment
  refresher: null,    // function that reloads the current screen
  showEarlier: false,
  boardScroll: 0,
};

const $ = (sel) => document.querySelector(sel);
const view = () => $("#view");

// ------------------------------------------------------------------ helpers
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function pattern() {
  return store.get("pattern", state.config?.default_pattern || "169*");
}

async function api(path) {
  const sep = path.includes("?") ? "&" : "?";
  const resp = await fetch(`${path}${sep}pattern=${encodeURIComponent(pattern())}`, { cache: "no-store" });
  let data = {};
  try { data = await resp.json(); } catch { /* not JSON */ }
  if (!resp.ok) throw new Error(data.error || `Server error ${resp.status}`);
  if (data.server_now) {
    state.serverAnchor = Date.parse(data.server_now);
    state.clientAnchor = Date.now();
  }
  return data;
}

// "Now" by the server's clock: its last reported time, plus however long it's
// been since, times the demo speed (1 for real data). This keeps countdowns
// right even if the phone's clock is off, or the demo is running fast.
function now() {
  if (!state.serverAnchor) return Date.now();
  return state.serverAnchor + (Date.now() - state.clientAnchor) * (state.config?.speed || 1);
}

function clock(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function dateRange(startIso, endIso) {
  if (!startIso) return "";
  const opts = { weekday: "short", month: "short", day: "numeric" };
  const a = new Date(startIso).toLocaleDateString([], opts);
  const b = endIso ? new Date(endIso).toLocaleDateString([], opts) : a;
  return a === b ? a : `${a} – ${b}`;
}

function isDue(estIso) {
  return new Date(estIso) - now() <= 30000;
}

function countdown(estIso) {
  const mins = (new Date(estIso) - now()) / 60000;
  if (isDue(estIso)) return "Due now/On field";   // the API can be minutes late reporting a start
  if (mins < 1.5) return "~1 min";
  if (mins < 60) return `~${Math.round(mins)} min`;
  const h = Math.floor(mins / 60), m = Math.round(mins % 60);
  return `~${h} h ${m} m`;
}

function toast(message) {
  const box = $("#toast");
  box.textContent = message;
  box.hidden = !message;
}

function setBar({ title = "VEX Watch", back = null }) {
  $("#bar-title").textContent = title;
  const btn = $("#back");
  btn.hidden = !back;
  if (back) {
    btn.href = back.href;
    $("#back-label").textContent = back.label;
  }
}

// ------------------------------------------------------------------ router
function route() {
  const hash = location.hash || "#/";
  let m;
  // Leaving this tournament's pages: forget the match list's scroll position and
  // "earlier matches" choice. Team pages keep both, so Back returns you to the same view.
  if (!hash.startsWith("#/event/")) { state.boardScroll = 0; state.showEarlier = false; }
  if ((m = hash.match(/^#\/event\/(\d+)\/team\/(\d+)$/))) return showTeam(+m[1], +m[2]);
  if ((m = hash.match(/^#\/event\/(\d+)$/))) return showBoard(+m[1]);
  if (hash === "#/events") return showEvents();
  if (hash === "#/settings") return showSettings();
  return showHome();
}

async function run(screen) {
  // Call a screen's loader, showing errors without wiping the last good data.
  try {
    await screen();
    toast("");
  } catch (err) {
    toast("Can't refresh: " + err.message);
  }
}

// ------------------------------------------------------------------ home
// Opening the app: if the tournament you last picked is happening today,
// go straight to its match list. Otherwise, show the tournament picker.
async function showHome() {
  const saved = store.get("eventId", null);
  if (saved) {
    try {
      const board = await api(`/api/event/${saved}`);
      if (board.event.status === "today") {
        location.replace(`#/event/${saved}`);
        return;
      }
    } catch { /* fall through to the picker */ }
  }
  location.replace("#/events");
}

// ------------------------------------------------------------------ tournament picker
async function showEvents() {
  const saved = store.get("eventId", null);
  setBar({ title: "Choose tournament", back: saved ? { label: "Matches", href: `#/event/${saved}` } : null });
  state.refresher = null;
  view().innerHTML = `<p class="empty">Finding tournaments for ${esc(pattern())}…</p>`;

  await run(async () => {
    const data = await api("/api/events");
    const groups = { today: "Happening today", upcoming: "Coming up", past: "Earlier this season" };
    let html = `<p class="hint">Tournaments where ${esc(data.teams.join(", ") || pattern())} are registered.</p>`;

    if (!data.events.length) {
      html += `<p class="empty">No tournaments found for ${esc(pattern())}. Check the team pattern in ⚙︎ Settings, or look one up by its code below.</p>`;
    }
    for (const [key, label] of Object.entries(groups)) {
      const list = data.events.filter((e) => e.status === key);
      if (!list.length) continue;
      html += `<h2 class="section">${label}</h2>`;
      html += list.map((e) => `
        <a class="event-card ${key}" href="#/event/${e.id}" data-id="${e.id}">
          <div class="ev-name">${esc(e.name)}</div>
          <div class="ev-meta">${esc(dateRange(e.start, e.end))} · ${esc([e.city, e.region].filter(Boolean).join(", "))}</div>
          <div class="ev-sku">${esc(e.sku)}</div>
        </a>`).join("");
    }
    html += `
      <h2 class="section">Another tournament</h2>
      <form id="sku-form" class="inline-form">
        <input id="sku" placeholder="Event code, e.g. RE-V5RC-26-1234" autocapitalize="characters" autocomplete="off">
        <button>Go</button>
      </form>`;
    view().innerHTML = html;

    view().querySelectorAll(".event-card").forEach((a) =>
      a.addEventListener("click", () => store.set("eventId", a.dataset.id)));

    $("#sku-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const e = await api(`/api/events/lookup?sku=${encodeURIComponent($("#sku").value)}`);
        store.set("eventId", e.id);
        location.hash = `#/event/${e.id}`;
      } catch (err) { toast(err.message); }
    });
  });
}

// ------------------------------------------------------------------ match rows
// Used by both the match list and the team page.
function teamLink(eventId, t, highlightId) {
  const cls = ["team", t.mine ? "mine" : "", t.id === highlightId ? "this" : "", t.sitting ? "sitting" : ""].join(" ");
  return `<a class="${cls}" href="#/event/${eventId}/team/${t.id}">${esc(t.number)}</a>`;
}

function matchRow(m, eventId, highlightId = null) {
  const r = m.result;
  const resultClass = r ? `res-${r.kind}` : `st-${m.state}`;

  let status;
  if (m.state === "final") {
    const badge = r && r.kind !== "none" ? `<span class="badge ${r.kind}">${esc(r.label)}</span>` : "";
    status = `${badge}<span class="final-label">Final</span>`;
  } else if (m.state === "on_field") {
    status = `<span class="live">On field now</span>`;
  } else if (m.est_start) {
    status = `<span class="eta ${isDue(m.est_start) ? "due" : ""}" data-est="${m.est_start}">${countdown(m.est_start)}</span>
              <span class="est">est ${clock(m.est_start)}</span>`;
  } else {
    status = `<span class="est">Not yet scheduled</span>`;
  }

  const meta = [
    m.scheduled ? `Sched ${clock(m.scheduled)}` : "",
    m.state === "final" && m.finished ? `Ended ~${clock(m.finished)}` : "",
    m.field || "",
    m.division && m.division !== "Division 1" ? m.division : "",
  ].filter(Boolean).join(" · ");

  const side = (color) => {
    const a = m[color];
    const won = r && r.winner === color ? "won" : "";
    return `
      <div class="alliance ${color} ${won}">
        <span class="a-teams">${a.teams.map((t) => teamLink(eventId, t, highlightId)).join("")}</span>
        <span class="a-score">${a.score ?? ""}</span>
      </div>`;
  };

  return `
    <article class="match ${resultClass}">
      <div class="m-head">
        <span class="m-name">${esc(m.name)}</span>
        <span class="m-status">${status}</span>
      </div>
      <div class="m-meta">${esc(meta)}</div>
      ${side("red")}
      ${side("blue")}
    </article>`;
}

// Countdowns tick down between refreshes without asking the server.
setInterval(() => {
  document.querySelectorAll("[data-est]").forEach((el) => {
    el.textContent = countdown(el.dataset.est);
    el.classList.toggle("due", isDue(el.dataset.est));
  });
}, 15000);

// The row of links to your teams, on the match list and on each team's page.
function teamChips(eventId, teams, currentId = null) {
  return `<div class="chips">${teams.map((t) => teamLink(eventId, { ...t, mine: true }, currentId)).join("")}</div>`;
}

// ------------------------------------------------------------------ match list (front screen)
async function showBoard(eventId, { jumpToLatest = false } = {}) {
  store.set("eventId", eventId);
  state.refresher = () => showBoard(eventId);
  setBar({ title: "Matches", back: null });
  if (!view().querySelector(".board")) view().innerHTML = `<p class="empty">Loading matches…</p>`;

  const here = location.hash;
  await run(async () => {
    const d = await api(`/api/event/${eventId}`);
    if (location.hash !== here) return;      // moved to another screen while waiting
    setBar({ title: d.event.name, back: null });

    const earlier = d.matches.filter((m) => !m.recent);
    let shown = state.showEarlier ? d.matches : d.matches.filter((m) => m.recent);
    const nothingRecent = !shown.length && earlier.length;
    if (nothingRecent) shown = d.matches;                     // event over: show everything

    const pace = d.divisions.map((x) => {
      const prefix = d.divisions.length > 1 ? `${x.name}: ` : "";
      if (x.finished) return prefix + x.complete_label;
      if (!x.underway) return prefix + "Not started yet";
      const late = Math.round(x.late_minutes);
      const label = late >= 2 ? `Running ~${late} min behind` : late <= -2 ? `Running ~${-late} min ahead` : "On schedule";
      return `${prefix}${label} · ~${x.cycle_minutes} min per match`;
    });

    let html = `<div class="board">
      <div class="board-head">
        <a class="change-event" href="#/events">Change tournament</a>
        <div class="pace">${pace.map(esc).join("<br>")}</div>
        ${teamChips(eventId, d.my_teams)}
      </div>`;

    // The button sits just before the recent matches. Earlier ones unfold above it,
    // so "Hide" stays within reach instead of at the top of a long list.
    let toggle = "";
    if (earlier.length && !nothingRecent) {
      toggle = `<button id="toggle-earlier" class="ghost">${state.showEarlier
        ? "Hide earlier matches"
        : `Show ${earlier.length} earlier match${earlier.length === 1 ? "" : "es"}`}</button>`;
    }
    if (!d.matches.length) {
      html += `<p class="empty">No matches for ${esc(pattern())} yet. They appear here once the event's qualification schedule is posted.</p>`;
    }
    const split = shown.findLastIndex((m) => !m.recent) + 1;
    const rows = shown.map((m) => matchRow(m, eventId));
    html += rows.slice(0, split).join("") + toggle + rows.slice(split).join("");
    const speed = state.config.speed && state.config.speed !== 1 ? ` · demo running ${state.config.speed}× real time` : "";
    html += `<p class="updated">Updated ${clock(d.server_now)} · refreshes every ${state.config.refresh_seconds}s${speed}</p></div>`;

    view().innerHTML = html;
    $("#toggle-earlier")?.addEventListener("click", () => {
      state.showEarlier = !state.showEarlier;
      showBoard(eventId, { jumpToLatest: true });
    });
    if (jumpToLatest) {
      // Showing: put the last completed match at the top. Hiding: back to the top.
      const last = shown.findLastIndex((m) => m.state === "final");
      const row = state.showEarlier && view().querySelectorAll(".match")[last];
      window.scrollTo(0, row ? row.getBoundingClientRect().top + window.scrollY - $("#bar").offsetHeight - 8 : 0);
    }
    if (state.boardScroll) { window.scrollTo(0, state.boardScroll); state.boardScroll = 0; }
  });
}

// ------------------------------------------------------------------ team page
async function showTeam(eventId, teamId) {
  if (state.refresher && document.querySelector(".board")) state.boardScroll = window.scrollY;
  state.refresher = () => showTeam(eventId, teamId);
  setBar({ title: "Team", back: { label: "Matches", href: `#/event/${eventId}` } });
  if (!view().querySelector(".team-page")) view().innerHTML = `<p class="empty">Loading team…</p>`;

  const here = location.hash;
  await run(async () => {
    const d = await api(`/api/event/${eventId}/team/${teamId}`);
    if (location.hash !== here) return;      // moved to another team while waiting
    const refreshing = view().querySelector(".team-page")?.dataset.team === String(teamId);
    const t = d.team, rk = d.ranking, sk = d.skills, c = d.computed;
    setBar({ title: t.number, back: { label: "Matches", href: `#/event/${eventId}` } });

    const stat = (label, value, sub = "") =>
      `<div class="stat"><div class="s-val">${value ?? "–"}</div><div class="s-label">${label}</div>${sub ? `<div class="s-sub">${sub}</div>` : ""}</div>`;

    let next = "";
    if (d.next_match) {
      const m = d.next_match;
      const ours = m.red.teams.some((x) => x.id === teamId) ? "red" : "blue";
      const partners = m[ours].teams.filter((x) => x.id !== teamId).map((x) => x.number).join(", ");
      const opp = m[ours === "red" ? "blue" : "red"].teams.map((x) => x.number).join(", ");
      const when = m.state === "on_field" ? "On field now"
        : m.est_start ? `<span data-est="${m.est_start}">${countdown(m.est_start)}</span> (est ${clock(m.est_start)})` : "";
      next = `<div class="next ${ours}">
        <div class="next-title">Next: ${esc(m.name)} · ${when}</div>
        <div class="next-sub">${ours.toUpperCase()} with ${esc(partners || "—")} vs ${esc(opp)}${m.field ? " · " + esc(m.field) : ""}</div>
      </div>`;
    }

    view().innerHTML = `<div class="team-page" data-team="${teamId}">
      ${teamChips(eventId, d.my_teams, teamId)}
      <div class="team-head ${t.mine ? "mine" : ""}">
        <div class="t-number">${esc(t.number)}</div>
        <div class="t-name">${esc(t.name || "")}${t.robot ? ` · “${esc(t.robot)}”` : ""}</div>
        <div class="t-org">${esc(t.organization || "")}</div>
        <div class="t-org">${esc([t.city, t.region].filter(Boolean).join(", "))}</div>
      </div>
      ${next}
      <h2 class="section">At this tournament</h2>
      <div class="stats">
        ${stat("Rank", rk ? `${rk.rank}<small>/${rk.of}</small>` : null, rk && rk.division !== "Division 1" ? esc(rk.division) : "")}
        ${stat("Record", rk ? `${rk.wins}-${rk.losses}-${rk.ties}` : null, "W-L-T")}
        ${stat("WP / AP / SP", rk ? `${rk.wp} / ${rk.ap} / ${rk.sp}` : null)}
        ${stat("Avg score", c.avg_for, c.avg_against != null ? `opponents ${c.avg_against}` : "")}
        ${stat("High score", c.high)}
        ${stat("Skills", sk ? sk.combined : null, sk ? `#${sk.rank} · driver ${sk.driver ?? 0} · auton ${sk.programming ?? 0}` : "not run yet")}
      </div>
      ${d.awards.length ? `<h2 class="section">Awards</h2><ul class="awards">${d.awards.map((a) => `<li>🏆 ${esc(a)}</li>`).join("")}</ul>` : ""}
      <h2 class="section">Matches</h2>
      ${d.matches.length ? d.matches.map((m) => matchRow(m, eventId, teamId)).join("") : `<p class="empty">No matches yet.</p>`}
      <p class="updated">Updated ${clock(d.server_now)}</p>
    </div>`;
    if (!refreshing) window.scrollTo(0, 0);  // a refresh keeps your place
  });
}

// ------------------------------------------------------------------ settings
function showSettings() {
  state.refresher = null;
  const saved = store.get("eventId", null);
  setBar({ title: "Settings", back: { label: saved ? "Matches" : "Back", href: saved ? `#/event/${saved}` : "#/events" } });
  view().innerHTML = `
    <h2 class="section">Your teams</h2>
    <form id="pattern-form" class="inline-form">
      <input id="pattern" value="${esc(pattern())}" autocapitalize="characters" autocomplete="off">
      <button>Save</button>
    </form>
    <p class="hint">Use * for one letter: <b>169*</b> means 169A, 169B, … 169Z.
      Separate several with commas: <b>169*, 2915A</b>. Default: ${esc(state.config.default_pattern)}.</p>
    <h2 class="section">Tournament</h2>
    <a class="ghost block" href="#/events">Choose a different tournament</a>
    ${state.config.demo ? `<p class="hint">Demo mode: the tournament data is simulated.</p>` : ""}`;

  $("#pattern-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const value = $("#pattern").value.trim().toUpperCase();
    store.set("pattern", value === state.config.default_pattern ? null : value);
    location.hash = "#/events";
  });
}

// ------------------------------------------------------------------ device & startup
// Tag <body> with the layout in use (by screen size and touch, not device name).
function tagLayout() {
  const w = Math.min(window.innerWidth, window.innerHeight);
  const touch = navigator.maxTouchPoints > 0;
  const kind = !touch ? "desktop" : w < 600 ? "phone" : "tablet";
  const orientation = window.innerWidth > window.innerHeight ? "landscape" : "portrait";
  document.body.className = `${kind} ${orientation}`;
}

// Kiosk nicety: keep the screen awake while the app is showing.
function keepAwake() {
  if ("wakeLock" in navigator) navigator.wakeLock.request("screen").catch(() => {});
}

async function start() {
  tagLayout();
  window.addEventListener("resize", tagLayout);
  keepAwake();
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") { keepAwake(); state.refresher?.(); }
  });

  try {
    state.config = await (await fetch("/api/config")).json();
  } catch {
    state.config = { default_pattern: "169*", refresh_seconds: 30, demo: false };
  }

  $("#refresh").addEventListener("click", () => {
    // One quick turn, so you can tell the tap worked even if nothing has changed.
    $("#refresh").animate?.([{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }],
      { duration: 600, easing: "ease-in-out" });
    if (state.refresher) state.refresher(); else route();
  });
  window.addEventListener("hashchange", route);
  setInterval(() => {
    if (document.visibilityState === "visible") state.refresher?.();
  }, state.config.refresh_seconds * 1000);

  route();
}

start();
