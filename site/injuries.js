/* Rookie Injury Tracker — ESPN injury reports joined to recent games played.
 *
 * Data comes from site/data/injuries.json (written by `python -m src.injury_tracker`).
 * The page polls that file and falls back to data/injuries.js when opened from disk.
 */

(function () {
  "use strict";

  const DATA_URL = "data/injuries.json";
  const POLL_MS = 60000;

  const state = {
    data: null,
    players: [],
    filter: "All",
    selected: null,
    lastSeen: null,
  };

  const el = {
    seasonTitle: document.getElementById("season-title"),
    windowNote: document.getElementById("window-note"),
    statusPill: document.getElementById("status-pill"),
    statusText: document.getElementById("status-text"),
    summary: document.getElementById("injury-summary"),
    note: document.getElementById("injury-note"),
    filters: document.getElementById("injury-filters"),
    list: document.getElementById("injury-list"),
    detail: document.getElementById("injury-detail"),
    methodNote: document.getElementById("method-note"),
    footerStats: document.getElementById("footer-stats"),
    refresh: document.getElementById("refresh-btn"),
    toast: document.getElementById("toast"),
  };

  /* ── Formatting ────────────────────────────────────────────────────────── */

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  const one = (value) => (value == null ? "—" : Number(value).toFixed(1));
  const signed = (value) => {
    if (value == null) return "—";
    const number = Number(value);
    return (number > 0 ? "+" : "") + number.toFixed(1);
  };
  const tone = (value) => (value == null ? "" : Number(value) > 0 ? "pos" : Number(value) < 0 ? "neg" : "");

  function shortDate(value) {
    const parts = String(value || "").split("-");
    if (parts.length !== 3) return "—";
    const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return months[Number(parts[1]) - 1] + " " + Number(parts[2]);
  }

  function dateRange(start, end) {
    return start && end ? shortDate(start) + " – " + shortDate(end) : "—";
  }

  function category(player) {
    return ((player.injury || {}).category) || "Unreported absence";
  }

  const categoryClass = (value) =>
    "cat-" + String(value || "other").toLowerCase().replace(/[^a-z]+/g, "-").replace(/^-|-$/g, "");

  function statusOf(player) {
    const injury = player.injury || {};
    return injury.status || "No report";
  }

  function statusClass(player) {
    const status = statusOf(player).toLowerCase();
    if (status === "out") return "is-out";
    if (status.indexOf("day") !== -1) return "is-gtd";
    return "is-none";
  }

  /* ── Rendering ─────────────────────────────────────────────────────────── */

  function metric(label, value, hint, valueClass) {
    return (
      '<div class="summary-card"><span class="label">' + label + "</span>" +
      '<span class="value' + (valueClass ? " " + valueClass : "") + '">' + value + "</span>" +
      (hint ? '<span class="hint">' + hint + "</span>" : "") + "</div>"
    );
  }

  function renderSummary() {
    const data = state.data || {};
    const totals = data.totals || {};
    const deltas = state.players
      .map((player) => (player.efficiency || {}).delta)
      .filter((value) => value != null);
    const avgDelta = deltas.length
      ? deltas.reduce((sum, value) => sum + Number(value), 0) / deltas.length
      : null;

    el.summary.innerHTML =
      metric("Reported injuries", totals.reported_injuries || 0, (totals.active_out || 0) + " currently out") +
      metric("Missed games", totals.missed_games || 0, "in the recent window") +
      metric("Avg EFF swing", signed(avgDelta), "team EFF absent − active", tone(avgDelta)) +
      metric("Rookies tracked", totals.players || 0, "injured or absent");

    el.seasonTitle.textContent = "Rookie Injury Tracker · " + (data.season_label || "");
    el.windowNote.textContent =
      "last " + (data.window_days || 0) + " days · " + dateRange(data.window_start, data.window_end);
    el.note.textContent = data.source_error
      ? "ESPN feed unavailable — showing absences only"
      : "reported " + dateRange(data.window_start, data.window_end);
    el.footerStats.textContent =
      (totals.players || 0) + " rookies · " + (totals.reported_injuries || 0) + " injury reports · " +
      (totals.missed_games || 0) + " missed games";
    el.methodNote.textContent = data.eff_delta_note || "—";
  }

  function renderFilters() {
    const categories = ["All"];
    state.players.forEach((player) => {
      const name = category(player);
      if (categories.indexOf(name) === -1) categories.push(name);
    });
    if (categories.indexOf(state.filter) === -1) state.filter = "All";
    el.filters.innerHTML = categories
      .map((name) =>
        '<button type="button" class="chip-btn' + (state.filter === name ? " is-active" : "") +
        '" data-filter="' + escapeHtml(name) + '" aria-pressed="' + (state.filter === name) + '">' +
        escapeHtml(name) + "</button>"
      )
      .join("");
  }

  function gameStrip(player) {
    const games = (player.recent_games || []).slice(-12).reverse();
    if (!games.length) return "";
    return (
      '<span class="game-strip" title="' + games.length + " team games · " +
      games.filter((game) => !game.played).length + ' missed">' +
      games.map((game) =>
        '<i class="game-dot ' + (game.played ? "is-played" : "is-missed") +
        '" title="' + escapeHtml(shortDate(game.date)) + (game.played ? " · played" : " · missed") + '"></i>'
      ).join("") + "</span>"
    );
  }

  function playerCard(player) {
    const injury = player.injury || {};
    const availability = player.availability || {};
    const efficiency = player.efficiency || {};
    const active = player.player_id === state.selected ? " is-active" : "";
    const label = injury.body_part || category(player);
    const detail = [injury.detail, injury.report_date ? shortDate(injury.report_date) : ""]
      .filter(Boolean).join(" · ");

    return (
      '<button type="button" class="injury-card' + active + '" data-player="' + escapeHtml(player.player_id) + '">' +
      '<span class="injury-card-top">' +
      '<span><span class="injury-name">' + escapeHtml(player.name) + "</span>" +
      '<span class="injury-team">' + escapeHtml(player.team || "") +
      (player.position ? " · " + escapeHtml(player.position) : "") + "</span></span>" +
      '<span class="injury-badge ' + categoryClass(category(player)) + '">' + escapeHtml(label) + "</span>" +
      "</span>" +
      '<span class="injury-card-mid">' +
      '<span class="status-badge ' + statusClass(player) + '">' + escapeHtml(statusOf(player)) + "</span>" +
      '<span class="injury-comment">' + escapeHtml(detail || "no ESPN report") + "</span>" +
      "</span>" +
      '<span class="injury-card-foot">' +
      "<span><b>" + (availability.games_missed || 0) + "</b> missed / " + (availability.team_games || 0) + " games</span>" +
      '<span class="eff-delta ' + tone(efficiency.delta) + '">' + signed(efficiency.delta) + " EFF</span>" +
      gameStrip(player) +
      "</span></button>"
    );
  }

  function visiblePlayers() {
    if (state.filter === "All") return state.players;
    return state.players.filter((player) => category(player) === state.filter);
  }

  function renderList() {
    const players = visiblePlayers();
    if (!players.length) {
      el.list.innerHTML = '<div class="empty-state">No rookies match this injury type.</div>';
      return;
    }
    el.list.innerHTML = players.map(playerCard).join("");
  }

  function timelineEvents(player) {
    const injury = player.injury || {};
    const events = [];
    if (injury.report_date) {
      events.push({
        date: injury.report_date,
        title: (injury.body_part || "Injury") + " · " + statusOf(player),
        meta: [category(player), injury.return_date ? "est. return " + shortDate(injury.return_date) : ""]
          .filter(Boolean).join(" · "),
      });
    }
    (player.streaks || []).forEach((streak) => {
      events.push({
        date: streak.end,
        title: streak.games + (streak.games === 1 ? " game missed" : " games missed"),
        meta: dateRange(streak.start, streak.end) + " · " + streak.cause + " (" + streak.category + ")",
      });
    });
    if (!events.length) {
      return '<div class="empty-state">No reported injury or absence streak in this window.</div>';
    }
    return (
      '<div class="injury-event-list">' +
      events.map((event) =>
        '<div class="injury-event"><span class="event-date">' + escapeHtml(shortDate(event.date)) + "</span>" +
        '<span class="event-body"><b>' + escapeHtml(event.title) + "</b>" +
        '<span class="event-meta">' + escapeHtml(event.meta) + "</span></span></div>"
      ).join("") + "</div>"
    );
  }

  function gameRows(player) {
    const games = player.recent_games || [];
    if (!games.length) return '<div class="empty-state">No team games in this window.</div>';
    return (
      '<div class="table-wrap"><table class="leaderboard injury-games">' +
      "<thead><tr><th>Date</th><th>Opp</th><th>Status</th><th class=\"num\">MIN</th>" +
      '<th class="num">EFF</th><th class="num">+/-</th></tr></thead><tbody>' +
      games.map((game) =>
        "<tr" + (game.played ? "" : ' class="is-missed"') + ">" +
        "<td>" + escapeHtml(shortDate(game.date)) + "</td>" +
        "<td>" + escapeHtml(game.venue || "") + " " + escapeHtml(game.opponent || "") + "</td>" +
        "<td>" + (game.played
          ? '<span class="play-yes">played</span>'
          : '<span class="play-no">' + escapeHtml(game.injury_status || "missed") + "</span>") + "</td>" +
        '<td class="num">' + one(game.minutes) + "</td>" +
        '<td class="num">' + (game.played ? one(game.efficiency) : "—") + "</td>" +
        '<td class="num">' + (game.played ? signed(game.plus_minus) : "—") + "</td></tr>"
      ).join("") + "</tbody></table></div>"
    );
  }

  function renderDetail(player) {
    if (!player) {
      el.detail.innerHTML = '<div class="empty-state">Select a rookie to see their timeline.</div>';
      return;
    }
    const injury = player.injury || {};
    const availability = player.availability || {};
    const efficiency = player.efficiency || {};
    const detailParts = [injury.detail, injury.side].filter(Boolean).join(" · ");

    el.detail.innerHTML =
      '<header class="injury-detail-head">' +
      "<div><span class=\"rank-badge\">#" + escapeHtml(player.team || "") +
      (player.position ? " · " + escapeHtml(player.position) : "") + "</span>" +
      '<h3 class="player-name">' + escapeHtml(player.name) + "</h3>" +
      '<p class="player-team">' + escapeHtml(category(player)) +
      (detailParts ? " · " + escapeHtml(detailParts) : "") + "</p></div>" +
      '<div class="detail-status"><span class="status-badge ' + statusClass(player) + '">' +
      escapeHtml(statusOf(player)) + "</span>" +
      (injury.return_date ? '<span class="return-date">est. ' + escapeHtml(shortDate(injury.return_date)) + "</span>" : "") +
      "</div></header>" +
      (injury.comment ? '<p class="injury-comment-block">' + escapeHtml(injury.comment) + "</p>" : "") +
      '<div class="detail-section"><h4>Timeline</h4>' + timelineEvents(player) + "</div>" +
      '<div class="detail-section"><h4>Absence effect</h4>' +
      '<div class="eff-grid">' +
      '<div class="eff-metric"><span class="label">Player EFF</span><b>' + one(efficiency.player_eff) + "</b></div>" +
      '<div class="eff-metric"><span class="label">Team EFF with</span><b>' + one(efficiency.team_with) + "</b></div>" +
      '<div class="eff-metric"><span class="label">Team EFF without</span><b>' + one(efficiency.team_without) + "</b></div>" +
      '<div class="eff-metric"><span class="label">Delta</span><b class="' + tone(efficiency.delta) + '">' +
      signed(efficiency.delta) + "</b></div></div>" +
      '<p class="detail-hint">' + (availability.games_played || 0) + " played / " +
      (availability.games_missed || 0) + " missed · " + (availability.pct || 0).toFixed(1) +
      "% availability · team EFF absent minus active</p></div>" +
      '<div class="detail-section"><h4>Recent games played</h4>' + gameRows(player) + "</div>";
  }

  function selectedPlayer() {
    return state.players.find((player) => player.player_id === state.selected) || null;
  }

  function render() {
    renderSummary();
    renderFilters();
    const players = visiblePlayers();
    if (!players.some((player) => player.player_id === state.selected)) {
      const preferred = players.find((player) => player.injury) || players[0];
      state.selected = preferred ? preferred.player_id : null;
    }
    renderList();
    renderDetail(selectedPlayer());
  }

  /* ── Navigation + data ────────────────────────────────────────────────── */

  function writeUrl() {
    if (!window.history || !window.history.replaceState) return;
    const params = new URLSearchParams(window.location.search);
    if (state.selected) params.set("player", state.selected);
    else params.delete("player");
    window.history.replaceState({}, "", window.location.pathname + "?" + params.toString());
  }

  function selectPlayer(playerId) {
    state.selected = String(playerId);
    renderList();
    renderDetail(selectedPlayer());
    writeUrl();
  }

  function updateStatus() {
    const data = state.data;
    if (!data) return;
    const generated = data.generated_at ? new Date(data.generated_at) : null;
    const ago = generated ? Math.max(0, Math.round((Date.now() - generated.getTime()) / 1000)) : null;
    const age = ago == null ? "unknown" : ago < 60 ? "just now" : ago < 3600 ? Math.round(ago / 60) + " min ago" : Math.round(ago / 3600) + " h ago";
    el.statusText.textContent = "updated " + age;
    el.statusPill.classList.toggle("is-stale", ago != null && ago > 86400);
  }

  let toastTimer = null;
  function toast(message) {
    el.toast.textContent = message;
    el.toast.classList.add("is-visible");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove("is-visible"), 4200);
  }

  function applyData(data, announce) {
    if (!data) return;
    const changed = state.lastSeen !== (data.generated_at || null);
    state.data = data;
    state.players = data.players || [];
    state.lastSeen = data.generated_at || null;
    if (changed || !state.rendered) {
      render();
      state.rendered = true;
    }
    if (announce && changed) toast("Injury tracker updated — new data loaded");
  }

  async function loadData(announce) {
    try {
      const response = await fetch(DATA_URL + "?t=" + Date.now(), { cache: "no-store" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      applyData(await response.json(), announce);
      return true;
    } catch (error) {
      if (window.INJURY_DATA) {
        applyData(window.INJURY_DATA, announce);
        return true;
      }
      el.statusText.textContent = "data unavailable";
      el.statusPill.classList.add("is-error");
      return false;
    }
  }

  /* ── Events ───────────────────────────────────────────────────────────── */

  el.list.addEventListener("click", (event) => {
    const card = event.target.closest(".injury-card");
    if (card) selectPlayer(card.dataset.player);
  });

  el.filters.addEventListener("click", (event) => {
    const button = event.target.closest(".chip-btn[data-filter]");
    if (!button) return;
    state.filter = button.dataset.filter;
    render();
  });

  el.refresh.addEventListener("click", () => loadData(false));

  /* ── Boot ─────────────────────────────────────────────────────────────── */

  loadData(false).then((ok) => {
    if (!ok) return;
    const requested = new URLSearchParams(window.location.search).get("player");
    if (requested && state.players.some((player) => player.player_id === requested)) {
      state.selected = requested;
      render();
      renderDetail(selectedPlayer());
    }
    setInterval(() => loadData(true), POLL_MS);
    setInterval(updateStatus, 30000);
  });
})();
