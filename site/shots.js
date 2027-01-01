/* All Rookie Shots — every shot attempt by every rookie on one half court.
 *
 * Data comes from site/data/shots.json (written by `python -m src.shot_map`).
 * The page polls that file so the view stays current without a reload, and
 * falls back to data/shots.js when opened straight from disk (file://).
 *
 * The court carries every shot in the current scope; each rookie owns a
 * colour, hovering a shot names the shooter and clicking a rookie isolates
 * their attempts.
 */

(function () {
  "use strict";

  const DATA_URL = "data/shots.json";
  const POLL_MS = 60000;
  const GOLDEN_ANGLE = 137.508;

  const state = {
    data: null,
    scope: { kind: "season" },
    view: "court",          // court | players | focus
    splitMisses: true,      // give makes and misses their own lane by default
    player: null,
    search: "",
    pinned: null,
    lastSeen: null,
    rendered: false,
    comparing: false,
    comparedPlayers: [],
  };

  let courtChart = null;
  let courtSplit = null;

  const el = {
    seasonTitle: document.getElementById("season-title"),
    scopeNote: document.getElementById("scope-note"),
    statusPill: document.getElementById("status-pill"),
    statusText: document.getElementById("status-text"),
    scopeTitle: document.getElementById("scope-title"),
    scopeMeta: document.getElementById("scope-meta"),
    courtWrap: document.getElementById("court-wrap"),
    splitMisses: document.getElementById("split-misses-btn"),
    playersList: document.getElementById("players-list"),
    search: document.getElementById("player-search"),
    clearPlayer: document.getElementById("clear-player"),
    compareMode: document.getElementById("compare-mode-btn"),
    scopeStats: document.getElementById("scope-stats"),
    rail: document.getElementById("week-rail"),
    weekNote: document.getElementById("week-note"),
    games: document.getElementById("games-list"),
    detailBody: document.getElementById("detail-body"),
    detailNote: document.getElementById("detail-note"),
    footerStats: document.getElementById("footer-stats"),
    tooltip: document.getElementById("tooltip"),
    toast: document.getElementById("toast"),
    refresh: document.getElementById("refresh-btn"),
    copyShot: document.getElementById("copy-shot-btn"),
    pinShot: document.getElementById("pin-shot-btn"),
    profile: document.getElementById("player-profile"),
    profileTitle: document.getElementById("profile-title"),
    profileNote: document.getElementById("profile-note"),
    viewButtons: document.querySelectorAll('[data-view]'),
  };

  const playersById = new Map();
  const colorByPlayer = new Map();

  /* ── Formatting ────────────────────────────────────────────────────────── */

  const one = (value) => (value == null ? "—" : Number(value).toFixed(1));
  const pct = (value) => (value == null ? "—" : (Number(value) * 100).toFixed(1) + "%");
  const ordinal = (value) => {
    const rank = Math.round(Number(value));
    const suffix = rank % 100 >= 11 && rank % 100 <= 13
      ? "th"
      : rank % 10 === 1 ? "st" : rank % 10 === 2 ? "nd" : rank % 10 === 3 ? "rd" : "th";
    return rank + suffix;
  };
  const plusMinus = (value) => {
    if (value == null) return "—";
    const number = Number(value);
    return (number > 0 ? "+" : "") + number.toFixed(1);
  };

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ── Data helpers ──────────────────────────────────────────────────────── */

  function weeks() {
    return (state.data && state.data.weeks) || [];
  }

  function games() {
    return (state.data && state.data.games) || [];
  }

  function players() {
    return (state.data && state.data.players) || [];
  }

  function shots() {
    return (state.data && state.data.shots) || [];
  }

  function playerName(playerId) {
    const player = playersById.get(playerId);
    return player ? player.name : playerId;
  }

  function colorFor(playerId) {
    return colorByPlayer.get(playerId) || "hsl(210 80% 62%)";
  }

  function assignColors(list) {
    colorByPlayer.clear();
    const ordered = list.slice().sort((a, b) =>
      b.shots - a.shots || a.name.localeCompare(b.name)
    );
    ordered.forEach((player, index) => {
      const hue = (index * GOLDEN_ANGLE) % 360;
      colorByPlayer.set(player.player_id, "hsl(" + hue.toFixed(1) + " 78% 62%)");
    });
  }

  function scopeShots() {
    const all = shots();
    if (state.scope.kind === "game") {
      return all.filter((shot) => shot.game_id === state.scope.gameId);
    }
    if (state.scope.kind === "week") {
      const week = weeks().find((item) => item.index === state.scope.index);
      if (!week) return all;
      return all.filter((shot) => shot.date >= week.start && shot.date <= week.end);
    }
    return all;
  }

  function scopeLabel() {
    if (state.scope.kind === "game") {
      const game = games().find((item) => item.game_id === state.scope.gameId);
      if (!game) return { title: "Game", meta: "" };
      return {
        title: game.away.abbr + " @ " + game.home.abbr,
        meta: game.date + " · " + game.season_type + " · " +
          game.away.score + "-" + game.home.score + " · " + game.shots + " rookie shot" +
          (game.shots === 1 ? "" : "s") + " · " + game.players + " rookie" +
          (game.players === 1 ? "" : "s"),
      };
    }
    if (state.scope.kind === "week") {
      const week = weeks().find((item) => item.index === state.scope.index);
      if (!week) return { title: "Week", meta: "" };
      return {
        title: "Week " + week.index + " · " + week.label,
        meta: week.season_types.join(" + ") + " · " + week.games + " game" +
          (week.games === 1 ? "" : "s") + " · " + week.shots + " rookie shot" +
          (week.shots === 1 ? "" : "s") + " · " + week.players + " rookie" +
          (week.players === 1 ? "" : "s"),
      };
    }
    const totals = (state.data && state.data.totals) || {};
    return {
      title: "Season " + ((state.data && state.data.season_label) || ""),
      meta: totals.shots + " rookie shot" + (totals.shots === 1 ? "" : "s") + " · " +
        totals.players_with_shots + " rookies · " + totals.games_with_shots + " games",
    };
  }

  /* ── Rendering ─────────────────────────────────────────────────────────── */

  function statCell(label, value, tone) {
    return (
      '<div class="stat"><span class="label">' + label + "</span>" +
      '<span class="value' + (tone ? " " + tone : "") + '">' + value + "</span></div>"
    );
  }

  function zoneCounts(list) {
    const zones = { rim: 0, mid: 0, three: 0 };
    let made = 0;
    list.forEach((shot) => {
      const distance = Number(shot.distance);
      if (shot.three) zones.three += 1;
      else if (distance <= 8) zones.rim += 1;
      else zones.mid += 1;
      if (shot.made) made += 1;
    });
    return { zones, made };
  }

    function renderCourt(list) {
    el.tooltip.classList.remove("is-visible");

    // Only dim the others when the selected rookie actually shot in this
    // scope; otherwise the court would go fully faint and look broken.
    const isolate = state.player && list.some((shot) => shot.player_id === state.player)
      ? state.player
      : null;

    if (state.pinned && !list.some((shot) => shot.id === state.pinned.id)) state.pinned = null;

    if (!list.length) {
      if (courtChart) {
        courtChart.destroy();
        courtChart = null;
        courtSplit = null;
      }
      el.courtWrap.innerHTML = '<div class="chart-empty">No rookie shot attempts in this scope.</div>';
      return;
    }

    // The lane layout is decided when the renderer is created, so rebuild it
    // when the toggle flips rather than trying to reshape a live court.
    if (courtChart && courtSplit !== state.splitMisses) {
      courtChart.destroy();
      courtChart = null;
    }

    if (!courtChart) {
      courtChart = Court.create(el.courtWrap, {
        variant: "full",
        splitMisses: state.splitMisses,
        dotScale: state.splitMisses ? 1.35 : 1,
        onHover: (shot, info) => {
          el.tooltip.innerHTML = shotTipHtml(shot);
          el.tooltip.style.left = info.x + "px";
          el.tooltip.style.top = (info.y - 10) + "px";
          el.tooltip.classList.add("is-visible");
        },
        onLeave: () => el.tooltip.classList.remove("is-visible"),
        onSelect: (shot) => {
          state.pinned = shot;
          courtChart.pinShot(shot);
          renderDetail();
        },
      });
      courtSplit = state.splitMisses;
    }

    const mapped = list.map((shot) => ({
      ...shot,
      x: shot.x + 25,
      y: shot.y,
      made: !!shot.made,
      player: shot.player_id,
      color: colorFor(shot.player_id),
    }));

    courtChart
      .setShots(mapped)
      .focusPlayer(isolate)
      .pinShot(state.pinned);

    el.courtWrap.classList.remove("is-updating");
    void el.courtWrap.offsetWidth;
    el.courtWrap.classList.add("is-updating");
    window.setTimeout(() => el.courtWrap.classList.remove("is-updating"), 380);
  }
  function renderPlayers() {
    const needle = state.search.trim().toLowerCase();
    const list = players()
      .filter((player) => {
        if (!needle) return true;
        return (
          player.name.toLowerCase().indexOf(needle) !== -1 ||
          String(player.team || "").toLowerCase().indexOf(needle) !== -1
        );
      })
      .sort((a, b) => b.shots - a.shots || a.name.localeCompare(b.name));

    if (!list.length) {
      el.playersList.innerHTML = '<div class="empty-state">No rookie matches that search.</div>';
      return;
    }

    el.playersList.innerHTML = list
      .map((player) => {
        const selected = state.comparedPlayers.indexOf(player.player_id) !== -1 ||
          state.player === player.player_id;
        const made = player.made;
        const ratio = player.shots ? (made / player.shots) * 100 : 0;
        return (
          '<button type="button" class="player-row' + (selected ? " is-selected" : "") + '"' +
          ' aria-pressed="' + String(selected) + '"' +
          ' data-player="' + escapeHtml(player.player_id) + '">' +
          PlayerPhotos.html(player.player_id, player.name, 28) +
          '<span class="pr-name">' + escapeHtml(player.name) + "</span>" +
          '<span class="pr-team">' + escapeHtml(player.team || "") + "</span>" +
          '<span class="pr-shots">' + player.shots + "</span>" +
          '<span class="pr-pct">' + (player.shots ? ratio.toFixed(0) + "%" : "—") + "</span>" +
          "</button>"
        );
      })
      .join("");

    const selected = el.playersList.querySelector(".player-row.is-selected");
    if (selected && selected.scrollIntoView) selected.scrollIntoView({ block: "nearest" });
  }

  function formatMetric(metric) {
    if (metric.value == null) return "—";
    return metric.format === "percent" ? pct(metric.value) : one(metric.value);
  }

  function metricStatus(metric) {
    if (metric.status === "limited_sample") {
      return "Limited sample · " + metric.sample_count + "/" + metric.minimum_sample + " " + metric.sample_unit;
    }
    if (metric.status === "insufficient_peers") {
      return "Insufficient position peers · " + metric.peer_count + "/" + metric.minimum_peers;
    }
    return metric.status.replace("_", " ") + " · " + ordinal(metric.percentile) + " percentile" +
      (metric.higher_is_better ? "" : " · lower is better");
  }

  function metricClass(metric) {
    return metric.status === "strength" || metric.status === "weakness" || metric.status === "typical"
      ? " " + metric.status
      : " is-unrated";
  }

  function renderMetric(metric, includeLabel) {
    const score = Number.isFinite(Number(metric.percentile))
      ? Math.max(0, Math.min(100, Number(metric.percentile)))
      : 0;
    return (
      '<div class="profile-metric' + metricClass(metric) + '">' +
      (includeLabel ? '<div class="profile-metric-head"><span>' + escapeHtml(metric.label) + "</span>" : "") +
      (includeLabel ? '<strong>' + formatMetric(metric) + "</strong></div>" : '<strong>' + formatMetric(metric) + "</strong>") +
      '<div class="profile-track" aria-hidden="true"><span style="width:' + score.toFixed(1) + '%"></span></div>' +
      '<div class="profile-metric-foot"><span>' + escapeHtml(metricStatus(metric)) + "</span></div>" +
      "</div>"
    );
  }

  function groupMetrics(metrics) {
    const groups = new Map();
    metrics.forEach((metric) => {
      if (!groups.has(metric.category)) groups.set(metric.category, []);
      groups.get(metric.category).push(metric);
    });
    return groups;
  }

  function renderPlayerProfile(player, compareHint) {
    const metrics = player.metric_ratings || [];
    const strengths = metrics
      .filter((metric) => metric.status === "strength")
      .sort((a, b) => b.percentile - a.percentile)
      .slice(0, 3);
    const weaknesses = metrics
      .filter((metric) => metric.status === "weakness")
      .sort((a, b) => a.percentile - b.percentile)
      .slice(0, 3);
    const categories = Array.from(groupMetrics(metrics).entries())
      .map(([category, group]) =>
        '<section class="profile-category"><h4>' + escapeHtml(category) + "</h4>" +
        group.map((metric) => renderMetric(metric, true)).join("") + "</section>"
      )
      .join("");

    el.profileTitle.textContent = "Player profile";
    el.profileNote.textContent =
      player.position + " · position peers · " + player.games + " games" +
      (compareHint ? " · select more players to compare (up to 3)" : "");
    el.profile.innerHTML =
      '<div class="profile-layout">' +
      '<div class="profile-overview">' +
      '<div class="profile-player-head">' +
      PlayerPhotos.html(player.player_id, player.name, 48) +
      "<div><h3>" + escapeHtml(player.name) + "</h3><p>" +
      escapeHtml(player.team || "") + " · " + escapeHtml(player.position || "Position unknown") + "</p></div>" +
      "</div>" +
      '<div class="profile-summary">' +
      statCell("GP", player.games) +
      statCell("MPG", one(player.minutes)) +
      statCell("PPG", one(player.points)) +
      statCell("RPG", one(player.rebounds)) +
      "</div>" +
      '<div class="profile-highlights">' +
      '<section><h4>Strengths</h4>' +
      (strengths.length
        ? strengths.map((metric) => '<span class="profile-tag strength">' + escapeHtml(metric.label) + " · " + ordinal(metric.percentile) + "</span>").join("")
        : '<p class="profile-empty">No qualified strengths yet.</p>') +
      "</section>" +
      '<section><h4>Weaknesses</h4>' +
      (weaknesses.length
        ? weaknesses.map((metric) => '<span class="profile-tag weakness">' + escapeHtml(metric.label) + " · " + ordinal(metric.percentile) + "</span>").join("")
        : '<p class="profile-empty">No qualified weaknesses yet.</p>') +
      "</section>" +
      "</div>" +
      '<p class="profile-method">Percentiles compare with same-position rookies; strength ≥75th and weakness ≤25th. Per-game ratings require 10 games; shooting requires 50 attempts and 4 qualified position peers. Turnovers are reverse-scored. Box-score EFF = PTS + REB + AST + STL + BLK − missed FG − missed FT − TO; defense here is steals and blocks, not tracking data. Development* assignment is unavailable in the current NBA-only feed.</p>' +
      "</div>" +
      '<div class="profile-breakdown">' + categories + "</div>" +
      "</div>";
  }

  function renderPlayerComparison(selectedPlayers) {
    const metricsByPlayer = selectedPlayers.map((player) => ({
      player,
      metrics: new Map((player.metric_ratings || []).map((metric) => [metric.key, metric])),
    }));
    const categories = Array.from(groupMetrics(selectedPlayers[0].metric_ratings || []).entries());
    el.profileTitle.textContent = "Player comparison";
    el.profileNote.textContent =
      selectedPlayers.length + " players · each percentile uses that player's position peers";
    el.profile.innerHTML =
      '<div class="comparison-grid" style="--comparison-count:' + selectedPlayers.length + '">' +
      '<div class="comparison-head"><span>Metric</span>' +
      metricsByPlayer.map(({ player }) =>
        '<div class="comparison-player">' +
        PlayerPhotos.html(player.player_id, player.name, 34) +
        "<span>" + escapeHtml(player.name) + "<small>" + escapeHtml(player.position || "Position unknown") + " · " +
        player.games + " GP</small></span></div>"
      ).join("") +
      "</div>" +
      categories.map(([category, metrics]) =>
        '<section class="comparison-category"><h4>' + escapeHtml(category) + "</h4>" +
        metrics.map((metric) =>
          '<div class="comparison-row"><strong>' + escapeHtml(metric.label) + "</strong>" +
          metricsByPlayer.map(({ metrics: playerMetrics }) => {
            const playerMetric = playerMetrics.get(metric.key);
            return '<div>' + (playerMetric ? renderMetric(playerMetric, false) : "—") + "</div>";
          }).join("") +
          "</div>"
        ).join("") +
        "</section>"
      ).join("") +
      '<p class="profile-method">Percentiles are position-relative, not directly comparable across different positions. Per-game ratings require 10 games; shooting requires 50 attempts and 4 qualified position peers. Turnovers are reverse-scored; defense here is steals and blocks, not tracking data. Development* assignment is unavailable in the current NBA-only feed.</p>' +
      "</div>";
  }

  function renderProfile() {
    el.profile.classList.remove("is-updating");
    void el.profile.offsetWidth;
    el.profile.classList.add("is-updating");
    window.setTimeout(() => el.profile.classList.remove("is-updating"), 320);

    const compared = state.comparedPlayers
      .map((playerId) => playersById.get(playerId))
      .filter(Boolean);
    if (compared.length >= 2) {
      renderPlayerComparison(compared);
      return;
    }
    const player = playersById.get(state.player || (compared[0] && compared[0].player_id));
    if (!player) {
      el.profileTitle.textContent = "Player profile";
      el.profileNote.textContent = state.comparing ? "Select 2–3 players to compare" : "Select a player or compare up to three";
      el.profile.innerHTML = '<div class="empty-state">Select a player to inspect strengths, weaknesses, and sample sizes.</div>';
      return;
    }
    renderPlayerProfile(player, state.comparing);
  }

  function renderStats(list) {
    const { zones, made } = zoneCounts(list);
    const playersInScope = new Set(list.map((shot) => shot.player_id));
    const tone = made > list.length / 2 ? "pos" : made < list.length / 2 ? "neg" : "";
    el.scopeStats.innerHTML =
      statCell("FGA", list.length) +
      statCell("Made", made, tone) +
      statCell("FG%", list.length ? pct(made / list.length) : "—") +
      statCell("Rim", zones.rim) +
      statCell("Mid", zones.mid) +
      statCell("Three", zones.three) +
      statCell("Rookies", playersInScope.size);
  }

  function renderRail() {
    const chips = [];
    chips.push(
      '<button type="button" class="week-chip' +
      (state.scope.kind === "season" ? " is-active" : "") +
      '" role="tab" data-week="all">' +
      '<span class="wk">Full season</span>' +
      '<span class="wk-dates">' + escapeHtml((state.data && state.data.season_label) || "") + "</span>" +
      '<span class="wk-names">' + ((state.data && state.data.totals) || {}).shots + " rookie shots</span>" +
      '<span class="wk-phase">all weeks</span>' +
      "</button>"
    );
    weeks().forEach((week) => {
      const active = state.scope.kind === "week" && state.scope.index === week.index;
      const phase = week.season_types.indexOf("playoffs") !== -1
        ? "playoffs"
        : week.season_types.indexOf("regular") !== -1 ? "regular season" : "preseason";
      const phaseClass = phase === "regular season" ? "is-regular" : phase === "playoffs" ? "is-playoffs" : "";
      chips.push(
        '<button type="button" class="week-chip' + (active ? " is-active" : "") +
        '" role="tab" data-week="' + week.index + '">' +
        '<span class="wk">Week ' + week.index + "</span>" +
        '<span class="wk-dates">' + escapeHtml(week.label) + "</span>" +
        '<span class="wk-names">' + week.shots + " shots · " + week.players + " rookies</span>" +
        '<span class="wk-phase ' + phaseClass + '">' + escapeHtml(phase) + "</span>" +
        "</button>"
      );
    });
    el.rail.innerHTML = chips.join("");
    const active = el.rail.querySelector(".week-chip.is-active");
    if (active) {
      const activeBounds = active.getBoundingClientRect();
      const railBounds = el.rail.getBoundingClientRect();
      if (activeBounds.left < railBounds.left + 8) {
        el.rail.scrollLeft -= railBounds.left + 8 - activeBounds.left;
      } else if (activeBounds.right > railBounds.right - 8) {
        el.rail.scrollLeft += activeBounds.right - (railBounds.right - 8);
      }
    }
  }

  function renderGames() {
    let list = games();
    if (state.scope.kind === "week") {
      const week = weeks().find((item) => item.index === state.scope.index);
      if (week) {
        list = list.filter((game) => game.date >= week.start && game.date <= week.end);
      }
    } else if (state.scope.kind === "game") {
      list = list.filter((game) => game.game_id === state.scope.gameId);
    }
    const withShots = list.filter((game) => game.shots > 0);
    el.weekNote.textContent = withShots.length
      ? withShots.length + " game" + (withShots.length === 1 ? "" : "s") + " with rookie shots"
      : "no games yet";
    if (!withShots.length) {
      el.games.innerHTML = '<div class="empty-state">No completed games with rookie shots in this scope.</div>';
      return;
    }
    el.games.innerHTML = withShots
      .slice()
      .reverse()
      .map((game) => {
        const active = state.scope.kind === "game" && state.scope.gameId === game.game_id;
        const awayWin = game.away.score > game.home.score;
        return (
          '<button type="button" class="game game-btn' + (active ? " is-active" : "") +
          '" data-game="' + escapeHtml(game.game_id) + '">' +
          '<span class="game-top"><span>' + escapeHtml(game.date) + "</span>" +
          "<span>" + escapeHtml(game.season_type) + "</span></span>" +
          '<span class="game-teams">' +
          '<span class="abbr away' + (awayWin ? " winner" : "") + '">' + escapeHtml(game.away.abbr) + "</span>" +
          '<span class="score' + (awayWin ? " winner" : "") + '">' + game.away.score + "</span>" +
          '<span class="vs">@</span>' +
          '<span class="score' + (!awayWin ? " winner" : "") + '">' + game.home.score + "</span>" +
          '<span class="abbr' + (!awayWin ? " winner" : "") + '">' + escapeHtml(game.home.abbr) + "</span>" +
          "</span>" +
          '<span class="game-shotcount">' + game.shots + " shots · " + game.players + " rookies</span>" +
          "</button>"
        );
      })
      .join("");
  }

  function renderDetail() {
    const shot = state.pinned;
    el.copyShot.disabled = !shot;
    el.pinShot.disabled = !shot;
    el.pinShot.setAttribute("aria-pressed", String(Boolean(shot)));
    el.pinShot.setAttribute("aria-label", shot ? "Unpin selected shot" : "Pin selected shot");
    el.pinShot.title = shot ? "Unpin selected shot" : "Pin selected shot";
    if (!shot) {
      el.detailNote.textContent = "hover or click a shot";
      el.detailBody.innerHTML = '<div class="empty-state">Pick a shot to see who took it.</div>';
      return;
    }
    const player = playersById.get(shot.player_id);
    const scopeList = scopeShots().filter((item) => item.player_id === shot.player_id);
    const { zones, made } = zoneCounts(scopeList);

    el.detailNote.textContent = shot.date + (shot.period ? " · Q" + shot.period : "") +
      (shot.clock ? " · " + shot.clock : "");
    el.detailBody.innerHTML =
      '<div class="detail-card">' +
      '<div class="detail-head">' +
      PlayerPhotos.html(
        shot.player_id,
        player ? player.name : shot.player_id,
        44
      ) +
      "<div>" +
      '<h3 class="player-name">' + escapeHtml(player ? player.name : shot.player_id) + "</h3>" +
      '<p class="player-team">' + escapeHtml(player ? player.team + " · " + player.position : "") + "</p>" +
      "</div>" +
      '<span class="detail-result ' + (shot.made ? "is-made" : "is-missed") + '">' +
      (shot.made ? "MADE" : "MISSED") + "</span>" +
      "</div>" +
      '<p class="detail-desc">' + escapeHtml(shot.description || (shot.type + " · " + shot.distance + " ft")) + "</p>" +
      '<div class="stat-strip">' +
      statCell("Type", escapeHtml(shot.type)) +
      statCell("Distance", one(shot.distance) + " ft") +
      statCell("FGA", scopeList.length) +
      statCell("FG%", scopeList.length ? pct(made / scopeList.length) : "—") +
      "</div>" +
      '<div class="zone-bar">' +
      zoneRow("Rim", zones.rim, scopeList.length) +
      zoneRow("Mid-range", zones.mid, scopeList.length) +
      zoneRow("Three", zones.three, scopeList.length) +
      "</div>" +
      (player
        ? '<div class="card-foot">' +
          "<span>Season " + one(player.points) + " PPG · " + one(player.rebounds) + " RPG · " +
          one(player.assists) + " APG · " + plusMinus(player.plus_minus) + " +/-</span>" +
          "<span>" + player.games + " game(s)</span>" +
          "</div>"
        : "") +
      "</div>";
  }

  function zoneRow(label, count, total) {
    const denominator = total || 1;
    const ratio = Math.min(100, (count / denominator) * 100);
    return (
      '<div class="zone"><span>' + label + "</span>" +
      '<span class="zone-track"><span class="zone-fill" style="width:' + ratio.toFixed(0) + '%"></span></span>' +
      '<span class="zone-val">' + count + "</span></div>"
    );
  }

  function renderStatus() {
    const data = state.data;
    if (!data) return;
    const generated = data.generated_at ? new Date(data.generated_at) : null;
    const ago = generated ? Math.max(0, Math.round((Date.now() - generated.getTime()) / 1000)) : null;
    const age = ago == null
      ? "unknown"
      : ago < 60
        ? "just now"
        : ago < 3600
          ? Math.round(ago / 60) + " min ago"
          : Math.round(ago / 3600) + " h ago";
    const through = data.data_through || null;
    const throughTime = through ? new Date(through + "T23:59:59").getTime() : null;
    const stale = throughTime != null && Date.now() - throughTime > 3 * 86400000;
    el.statusText.textContent = through ? "data through " + through : "generated " + age;
    el.statusPill.classList.toggle("is-stale", stale);
  }

  function render() {
    const data = state.data;
    if (data) {
      el.seasonTitle.textContent = "All Rookie Shots · " + (data.season_label || "");
      el.scopeNote.textContent = data.scope === "rookies"
        ? "rookies only · colour-coded by shooter"
        : "all players · colour-coded by shooter";
      const totals = data.totals || {};
      el.footerStats.textContent =
        (totals.shots || 0) + " shots · " + (totals.players_with_shots || 0) + " rookies · " +
        (totals.games_with_shots || 0) + " games · " + (totals.weeks || 0) + " weeks";
    }

    playersById.clear();
    players().forEach((player) => playersById.set(player.player_id, player));
    assignColors(players());

    const list = scopeShots();
    const label = scopeLabel();
    el.scopeTitle.textContent = label.title;
    let meta = label.meta;
    if (state.player && !list.some((shot) => shot.player_id === state.player)) {
      meta += " · " + playerName(state.player) + " has no shots in this scope";
    }
    el.scopeMeta.textContent = meta;

    renderViewMode();
    renderSplitToggle();
    renderCompareMode();
    renderRail();
    renderCourt(list);
    renderPlayers();
    renderStats(list);
    renderGames();
    renderDetail();
    renderProfile();
    renderStatus();
  }

  function renderViewMode() {
    ["court", "players", "focus"].forEach((view) => {
      document.body.classList.toggle("view-mode-" + view, state.view === view);
    });
    el.viewButtons.forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.view === state.view);
      btn.setAttribute("aria-pressed", String(btn.dataset.view === state.view));
    });
  }

  function renderSplitToggle() {
    if (!el.splitMisses) return;
    el.splitMisses.setAttribute("aria-pressed", String(state.splitMisses));
    el.splitMisses.textContent = "Separate misses: " + (state.splitMisses ? "on" : "off");
  }

  function renderCompareMode() {
    el.compareMode.setAttribute("aria-pressed", String(state.comparing));
    el.compareMode.textContent = state.comparing
      ? "Choose players (" + state.comparedPlayers.length + "/3) · done"
      : state.comparedPlayers.length
        ? "Edit comparison (" + state.comparedPlayers.length + "/3)"
        : "Compare players";
  }

  /* ── State changes ─────────────────────────────────────────────────────── */

  function setScope(kind, value) {
    state.scope = kind === "week" ? { kind: "week", index: value } : kind === "game"
      ? { kind: "game", gameId: value }
      : { kind: "season" };
    state.pinned = null;
    render();
    writeUrlState();
  }

  function selectPlayer(playerId) {
    state.comparedPlayers = [];
    state.player = state.player === playerId ? null : playerId;
    render();
    writeUrlState();
  }

  function toggleComparedPlayer(playerId) {
    const index = state.comparedPlayers.indexOf(playerId);
    if (index !== -1) {
      state.comparedPlayers.splice(index, 1);
    } else if (state.comparedPlayers.length < 3) {
      state.comparedPlayers.push(playerId);
    } else {
      toast("Compare up to three players at a time");
      return;
    }
    state.player = null;
    render();
    writeUrlState();
  }

  /* ── Navigation ────────────────────────────────────────────────────────── */

  function readUrlState() {
    const params = new URLSearchParams(window.location.search);
    const week = Number(params.get("week"));
    const game = params.get("game");
    const player = params.get("player");
    const compare = params.get("compare");
    return {
      week: Number.isFinite(week) && week > 0 ? week : null,
      game: game || null,
      player: player || null,
      compare: compare ? compare.split(",") : [],
      split: params.get("split") !== "0",
    };
  }

  function writeUrlState() {
    if (!window.history || !window.history.replaceState) return;
    const params = new URLSearchParams();
    if (state.scope.kind === "week") params.set("week", String(state.scope.index));
    if (state.scope.kind === "game") params.set("game", state.scope.gameId);
    if (state.player) params.set("player", state.player);
    if (state.comparedPlayers.length) {
      params.set("compare", state.comparedPlayers.join(","));
    }
    params.set("split", state.splitMisses ? "1" : "0");
    const query = params.toString();
    window.history.replaceState(
      {},
      "",
      window.location.pathname + (query ? "?" + query : "")
    );
  }

  /* ── Tooltip ───────────────────────────────────────────────────────────── */

  function shotTipHtml(shot) {
    const player = playersById.get(shot.player_id);
    const owner = player ? player.name + (player.team ? " · " + player.team : "") : shot.player_id;
    return (
      '<div class="tt-title" style="color:' + colorFor(shot.player_id) + '">' + escapeHtml(owner) + "</div>" +
      '<div class="tt-meta">' + escapeHtml(shot.type) + " · " + escapeHtml(shot.distance) + " ft · " +
      escapeHtml(shot.date) + (shot.period ? " · Q" + shot.period : "") +
      (shot.clock ? " " + escapeHtml(shot.clock) : "") + "</div>" +
      '<div class="' + (shot.made ? "tt-made" : "tt-missed") + '">' +
      (shot.made ? "✓ made" : "✕ missed") + "</div>"
    );
  }

  /* ── Events ────────────────────────────────────────────────────────────── */

  el.rail.addEventListener("click", (event) => {
    const chip = event.target.closest(".week-chip");
    if (!chip) return;
    if (chip.dataset.week === "all") {
      setScope("season");
      return;
    }
    setScope("week", Number(chip.dataset.week));
  });

  el.games.addEventListener("click", (event) => {
    const row = event.target.closest("[data-game]");
    if (!row) return;
    if (state.scope.kind === "game" && state.scope.gameId === row.dataset.game) {
      setScope("season");
      return;
    }
    setScope("game", row.dataset.game);
  });

  el.playersList.addEventListener("click", (event) => {
    const row = event.target.closest("[data-player]");
    if (!row) return;
    if (state.comparing) {
      toggleComparedPlayer(row.dataset.player);
      return;
    }
    selectPlayer(row.dataset.player);
  });

  el.search.addEventListener("input", () => {
    state.search = el.search.value;
    renderPlayers();
  });

  el.clearPlayer.addEventListener("click", () => {
    state.player = null;
    state.comparedPlayers = [];
    state.comparing = false;
    state.pinned = null;
    render();
    writeUrlState();
  });

  el.compareMode.addEventListener("click", () => {
    state.comparing = !state.comparing;
    if (state.comparing) state.player = null;
    render();
    writeUrlState();
  });

  el.refresh.addEventListener("click", () => loadData(false));

  if (el.splitMisses) {
    el.splitMisses.addEventListener("click", () => {
      state.splitMisses = !state.splitMisses;
      renderSplitToggle();
      renderCourt(scopeShots());
      writeUrlState();
    });
  }

  el.copyShot.addEventListener("click", () => {
    const shot = state.pinned;
    if (!shot) return;
    if (!navigator.clipboard || !navigator.clipboard.writeText) {
      toast("Clipboard access is unavailable in this browser");
      return;
    }
    const player = playersById.get(shot.player_id);
    const text =
      shot.date + " · " + (player ? player.name : shot.player_id) + " · " +
      shot.type + " · " + shot.distance + " ft · " + (shot.made ? "made" : "missed");
    navigator.clipboard.writeText(text).then(() => {
      toast("Copied shot details");
    }).catch(() => {
      toast("Could not copy shot details");
    });
  });

  el.pinShot.addEventListener("click", () => {
    if (!state.pinned) return;
    state.pinned = null;
    render();
    toast("Shot unpinned");
  });

  el.viewButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.view = btn.dataset.view;
      render();
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      state.player = null;
      state.comparedPlayers = [];
      state.comparing = false;
      state.pinned = null;
      state.view = "court";
      render();
      writeUrlState();
      return;
    }
    if (event.key === "/" && document.activeElement !== el.search) {
      event.preventDefault();
      el.search.focus();
      return;
    }
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const list = weeks();
    const current = state.scope.kind === "week"
      ? list.findIndex((week) => week.index === state.scope.index)
      : -1;
    const step = event.key === "ArrowRight" ? 1 : -1;
    const next = current + step;
    if (next < 0) {
      setScope("season");
      return;
    }
    if (next >= list.length) return;
    setScope("week", list[next].index);
  });

  /* ── Data loading ──────────────────────────────────────────────────────── */

  function applyData(data, announce) {
    if (!data) return;
    const changed = state.lastSeen !== (data.generated_at || null);
    state.data = data;
    state.lastSeen = data.generated_at || null;
    if (changed) {
      state.pinned = null;
      (data.shots || []).forEach((shot, index) => {
        if (!shot.id) shot.id = "s" + index;
      });
    }
    if (changed || !state.rendered) {
      render();
      state.rendered = true;
    }
    if (announce && changed) toast("Shot map updated — new data loaded");
  }

  async function loadData(announce) {
    try {
      const response = await fetch(DATA_URL + "?t=" + Date.now(), { cache: "no-store" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      applyData(data, announce);
      return true;
    } catch (error) {
      if (window.SHOTS_DATA) {
        applyData(window.SHOTS_DATA, announce);
        return true;
      }
      el.statusText.textContent = "data unavailable";
      el.statusPill.classList.add("is-error");
      return false;
    }
  }

  let toastTimer = null;
  function toast(message) {
    el.toast.textContent = message;
    el.toast.classList.add("is-visible");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.remove("is-visible"), 4200);
  }

  /* ── Boot ──────────────────────────────────────────────────────────────── */

  loadData(false).then((ok) => {
    if (!ok) return;
    const requested = readUrlState();
    state.splitMisses = requested.split;
    if (requested.game && games().some((game) => game.game_id === requested.game)) {
      state.scope = { kind: "game", gameId: requested.game };
    } else if (requested.week && weeks().some((week) => week.index === requested.week)) {
      state.scope = { kind: "week", index: requested.week };
    }
    if (requested.player && playersById.has(requested.player)) {
      state.player = requested.player;
    }
    state.comparedPlayers = requested.compare
      .filter((playerId) => playersById.has(playerId))
      .slice(0, 3);
    state.comparing = false;
    render();
    writeUrlState();
    setInterval(() => loadData(true), POLL_MS);
    setInterval(renderStatus, 30000);
  });
})();
