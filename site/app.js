/* Rookie Shot Timeline — weekly featured players with court shot charts.
 *
 * Data comes from site/data/timeline.json (written by `python -m src.timeline`).
 * The page polls that file so the timeline stays current without a reload, and
 * falls back to data/timeline.js when opened straight from disk (file://).
 */

(function () {
  "use strict";

  const DATA_URL = "data/timeline.json";
  const POLL_MS = 60000;
  const PLAY_MS = 3200;
  const TRAJECTORY_METRICS = {
    points: { label: "PPG", field: "points", baselineZero: true },
    rebounds: { label: "RPG", field: "rebounds", baselineZero: true },
    assists: { label: "APG", field: "assists", baselineZero: true },
    minutes: { label: "MPG", field: "minutes", baselineZero: true },
    efficiency: { label: "EFF", field: "efficiency" },
    impact: { label: "Impact", field: "impact" },
  };

  const state = {
    data: null,
    weeks: [],
    index: 0,
    phase: "competitive",
    playing: false,
    playTimer: null,
    lastSeen: null,
    trajectoryMetric: "points",
    hiddenTrajectoryPlayers: new Set(),
  };
  let trajectoryResizeTimer = null;

  const el = {
    seasonTitle: document.getElementById("season-title"),
    rankingNote: document.getElementById("ranking-note"),
    statusPill: document.getElementById("status-pill"),
    statusText: document.getElementById("status-text"),
    weekLabel: document.getElementById("week-label"),
    weekMeta: document.getElementById("week-meta"),
    rail: document.getElementById("week-rail"),
    grid: document.getElementById("featured-grid"),
    leaderTable: document.querySelector("#leaderboard-table tbody"),
    leaderNote: document.getElementById("leaderboard-note"),
    limitedTable: document.querySelector("#limited-table tbody"),
    limitedNote: document.getElementById("limited-note"),
    games: document.getElementById("recent-games"),
    recentNote: document.getElementById("recent-note"),
    footerStats: document.getElementById("footer-stats"),
    tooltip: document.getElementById("tooltip"),
    toast: document.getElementById("toast"),
    prev: document.getElementById("prev-week"),
    next: document.getElementById("next-week"),
    play: document.getElementById("play-btn"),
    refresh: document.getElementById("refresh-btn"),
    trajectoryMetric: document.getElementById("trajectory-metric"),
    trajectoryChart: document.getElementById("trajectory-chart"),
    trajectoryLegend: document.getElementById("trajectory-legend"),
  };

  /* ── Court geometry ─────────────────────────────────────────────────────── */

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ── Formatting ────────────────────────────────────────────────────────── */

  const one = (value) => (value == null ? "—" : Number(value).toFixed(1));
  const pct = (value) => (value == null ? "—" : (Number(value) * 100).toFixed(1) + "%");
  const plusMinus = (value) => {
    if (value == null) return "—";
    const number = Number(value);
    return (number > 0 ? "+" : "") + number.toFixed(1);
  };
  const featuredColors = ["#53d3a6", "#7aa8ff", "#ffb86b", "#d69cff", "#ff7a90"];
  const colorFor = (playerId) => {
    const text = String(playerId == null ? "" : playerId);
    let hash = 0;
    for (let i = 0; i < text.length; i += 1) {
      hash = ((hash * 31) + text.charCodeAt(i)) >>> 0;
    }
    return featuredColors[hash % featuredColors.length];
  };

  /* ── Rendering ─────────────────────────────────────────────────────────── */

  function visibleWeeks() {
    const weeks = (state.data && state.data.weeks) || [];
    if (state.phase === "all") return weeks.slice();
    return weeks.filter((week) =>
      (week.season_types || []).some((type) => type === "regular" || type === "playoffs")
    );
  }

  function phaseLabel(week) {
    const types = week.season_types || [];
    if (types.indexOf("playoffs") !== -1) return "playoffs";
    if (types.indexOf("regular") !== -1) return "regular season";
    return "preseason";
  }

  function renderRail() {
    el.rail.innerHTML = state.weeks
      .map((week, index) => {
        const active = index === state.index ? " is-active" : "";
        const phase = phaseLabel(week);
        const phaseClass = phase === "regular season" ? "is-regular" : phase === "playoffs" ? "is-playoffs" : "";
        return (
          '<button type="button" class="week-chip' + active + '" role="tab" data-index="' + index + '">' +
          '<span class="wk">Week ' + week.index + "</span>" +
          '<span class="wk-dates">' + escapeHtml(week.label) + "</span>" +
          '<span class="wk-names">' + escapeHtml((week.headline || []).join(" · ")) + "</span>" +
          '<span class="wk-phase ' + phaseClass + '">' + escapeHtml(phase) + "</span>" +
          "</button>"
        );
      })
      .join("");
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

  function renderTrajectoryLegend(series) {
    el.trajectoryLegend.innerHTML = series.map((item, index) => {
      const visible = !state.hiddenTrajectoryPlayers.has(item.player.player_id);
      return '<button type="button" class="trajectory-player" data-player="' +
        escapeHtml(item.player.player_id) + '" aria-pressed="' + String(visible) +
        '" aria-label="' + (visible ? "Hide " : "Show ") +
        escapeHtml(item.player.name) + '" style="--series-color:' + item.color + '">' +
        '<i class="trajectory-swatch" aria-hidden="true"></i><span>' +
        (index + 1) + ". " + escapeHtml(item.player.name) + "</span></button>";
    }).join("");
  }

  function renderTrajectory() {
    const data = state.data || {};
    const players = data.trajectory_players || [];
    const weeks = state.weeks;
    const metric = TRAJECTORY_METRICS[state.trajectoryMetric] || TRAJECTORY_METRICS.points;
    if (!players.length || !weeks.length) {
      el.trajectoryChart.innerHTML =
        '<div class="chart-empty">Weekly performance data is not available yet.</div>';
      el.trajectoryLegend.innerHTML = "";
      return;
    }

    const series = players.map((player, index) => ({
      player,
      color: "hsl(" + ((index * 137.508) % 360).toFixed(1) + " 76% 66%)",
      values: weeks.map((week) => {
        const rows = week.weekly_stats || [];
        const row = rows.find((item) => item.player_id === player.player_id);
        const value = row && Number(row[metric.field]);
        return Number.isFinite(value) ? value : null;
      }),
    }));
    const values = series
      .filter((item) => !state.hiddenTrajectoryPlayers.has(item.player.player_id))
      .reduce((all, item) => all.concat(item.values.filter((value) => value != null)), []);

    if (!values.length) {
      el.trajectoryChart.innerHTML =
        '<div class="chart-empty">All player lines are hidden. Select a player below to show a line.</div>';
      renderTrajectoryLegend(series);
      return;
    }

    const width = Math.max(360, Math.min(960, el.trajectoryChart.clientWidth || 960));
    const compact = width < 620;
    const height = compact ? 270 : 320;
    const margin = compact
      ? { top: 12, right: 10, bottom: 34, left: 42 }
      : { top: 14, right: 18, bottom: 40, left: 56 };
    const plotWidth = width - margin.left - margin.right;
    const plotHeight = height - margin.top - margin.bottom;
    let min = Math.min.apply(null, values);
    let max = Math.max.apply(null, values);
    const span = max - min || Math.max(Math.abs(max) * 0.1, 1);
    min = metric.baselineZero ? Math.max(0, min - span * 0.08) : min - span * 0.08;
    max += span * 0.08;
    const x = (index) => weeks.length === 1
      ? margin.left + plotWidth / 2
      : margin.left + (index / (weeks.length - 1)) * plotWidth;
    const y = (value) => margin.top + ((max - value) / (max - min)) * plotHeight;
    const maxXLabels = Math.max(3, Math.floor(plotWidth / (compact ? 48 : 90)));
    const xLabelStep = Math.max(1, Math.ceil((weeks.length - 1) / maxXLabels));
    let svg = '<svg class="trajectory-svg" viewBox="0 0 ' + width + " " + height +
      '" role="group" aria-label="' + metric.label + ' per game for the top ' +
      players.length + ' rookies by current-season impact">';

    for (let tick = 0; tick <= 4; tick += 1) {
      const value = max - ((max - min) * tick) / 4;
      const yPos = y(value);
      svg += '<line class="trajectory-grid" x1="' + margin.left + '" y1="' + yPos.toFixed(1) +
        '" x2="' + (width - margin.right) + '" y2="' + yPos.toFixed(1) + '"></line>' +
        '<text class="trajectory-axis-label trajectory-y-label" x="' + (margin.left - 9) +
        '" y="' + yPos.toFixed(1) + '">' + value.toFixed(1) + "</text>";
    }

    if (state.index >= 0 && state.index < weeks.length) {
      svg += '<line class="trajectory-active-week" x1="' + x(state.index).toFixed(1) +
        '" y1="' + margin.top + '" x2="' + x(state.index).toFixed(1) +
        '" y2="' + (height - margin.bottom) + '"></line>';
    }

    series.forEach((item) => {
      if (state.hiddenTrajectoryPlayers.has(item.player.player_id)) return;
      let path = "";
      let hasPrevious = false;
      item.values.forEach((value, weekIndex) => {
        if (value == null) {
          hasPrevious = false;
          return;
        }
        const xPos = x(weekIndex).toFixed(1);
        const yPos = y(value).toFixed(1);
        path += (hasPrevious ? "L" : "M") + xPos + " " + yPos + " ";
        hasPrevious = true;
      });
      svg += '<path class="trajectory-line" d="' + path.trim() + '" stroke="' + item.color +
        '" aria-hidden="true"></path>';
      item.values.forEach((value, weekIndex) => {
        if (value == null) return;
        const week = weeks[weekIndex];
        const label = item.player.name + " · Week " + week.index + " · " +
          value.toFixed(1) + " " + metric.label;
        svg += '<circle class="trajectory-point" cx="' + x(weekIndex).toFixed(1) +
          '" cy="' + y(value).toFixed(1) + '" r="' + (weekIndex === state.index ? 5 : 3.5) +
          '" fill="' + item.color + '" data-player="' + escapeHtml(item.player.player_id) +
          '" data-value="' + value.toFixed(1) + '" data-week-index="' +
          weekIndex + '"><title>' + escapeHtml(label + " · " + week.label) +
          "</title></circle>";
      });
    });

    weeks.forEach((week, index) => {
      if (index % xLabelStep !== 0 && index !== weeks.length - 1) return;
      svg += '<text class="trajectory-axis-label trajectory-x-label" x="' +
        x(index).toFixed(1) + '" y="' + (height - 12) +
        '" tabindex="0" role="button" data-week-index="' + index +
        '" aria-label="Select Week ' + week.index + ': ' + escapeHtml(week.label) + '">' +
        "W" + week.index + "</text>";
    });
    svg += "</svg>";
    el.trajectoryChart.innerHTML = svg;
    renderTrajectoryLegend(series);
  }

  function statCell(label, value, tone) {
    return (
      '<div class="stat"><span class="label">' + label + "</span>" +
      '<span class="value' + (tone ? " " + tone : "") + '">' + value + "</span></div>"
    );
  }

  function zoneRow(label, zone) {
    const attempts = (zone && zone.attempts) || 0;
    const made = (zone && zone.made) || 0;
    const ratio = attempts ? (made / attempts) * 100 : 0;
    return (
      '<div class="zone" aria-label="' + label + ': ' + made + ' made of ' + attempts + ' attempts, ' + ratio.toFixed(1) + '%">' +
      '<span class="zone-label">' + label + "</span>" +
      '<span class="zone-track" aria-hidden="true"><span class="zone-fill" style="width:' + ratio.toFixed(0) + '%"></span></span>' +
      '<span class="zone-val"><strong>' + made + "/" + attempts + '</strong><span>' + ratio.toFixed(1) + '%</span></span></div>'
    );
  }

  function renderCard(player) {
    const week = player.week || {};
    const season = player.season || {};
    const shots = player.shots || [];
    const pmTone = Number(week.plus_minus) > 0 ? "pos" : Number(week.plus_minus) < 0 ? "neg" : "";

    const chart = shots.length
      ? '<div class="featured-court" data-player="' + escapeHtml(player.player_id) + '"></div>'
      : '<div class="chart-empty">' +
        (player.played === false
          ? "Did not play this week — ranked on season-to-date impact."
          : "No tracked shot attempts for this player this week.") +
        "</div>";

    return (
      '<article class="card">' +
      '<div class="card-head">' +
      '<div class="card-player">' +
      PlayerPhotos.html(player.player_id, player.name, 36) +
      "<div>" +
      '<span class="rank-badge">#' + player.rank + " · " + escapeHtml(player.team || "") + "</span>" +
      '<h3 class="player-name">' + escapeHtml(player.name) + "</h3>" +
      '<p class="player-team">' + escapeHtml(player.position || "") + " · week " + (week.games || 0) + " game(s)" +
      (player.is_rookie ? " · rookie" : "") +
      (player.overall_rank ? " · overall #" + player.overall_rank : "") + "</p>" +
      "</div>" +
      "</div>" +
      '<div class="stat-strip">' +
      statCell("PPG", one(week.points)) +
      statCell("RPG", one(week.rebounds)) +
      statCell("APG", one(week.assists)) +
      statCell("+/-", plusMinus(week.plus_minus), pmTone) +
      "</div>" +
      "</div>" +
      '<div class="court-wrap">' + chart + "</div>" +
      '<div class="zone-bar">' +
      '<div class="zone-heading"><span>Shot zones</span><span>FG% <span aria-hidden="true">·</span> made / attempts</span></div>' +
      zoneRow("At rim", player.zones && player.zones.rim) +
      zoneRow("Mid-range", player.zones && player.zones.mid) +
      zoneRow("3-point", player.zones && player.zones.three) +
      "</div>" +
      '<div class="card-foot">' +
      "<span>Season " + one(season.points) + " PPG · " + one(season.rebounds) + " RPG · " +
      one(season.assists) + " APG · " + plusMinus(season.plus_minus) + " +/- · " +
      one(season.efficiency) + " EFF · " + one(season.score) + " score</span>" +
      "<span>" + (player.shot_totals ? player.shot_totals.made : 0) + "/" +
      (player.shot_totals ? player.shot_totals.attempts : 0) + " FGA</span>" +
      "</div>" +
      "</article>"
    );
  }

  function bindFeaturedCharts() {
    el.grid.querySelectorAll(".featured-court").forEach((container) => {
      const playerId = container.getAttribute("data-player");
      const week = state.weeks[state.index] || {};
      const featured = (week.featured || []).find((p) => p.player_id === playerId);
      const shots = (featured && featured.shots || []).map((shot) => ({
        ...shot,
        x: shot.x + 25,
        y: shot.y,
        made: !!shot.made,
        player: playerId,
        color: colorFor(playerId),
      }));

      Court.create(container, {
        variant: "mini",
        onHover: (shot, info) => {
          el.tooltip.innerHTML = shotTipHtml(shot);
          el.tooltip.style.left = info.x + "px";
          el.tooltip.style.top = (info.y - 10) + "px";
          el.tooltip.classList.add("is-visible");
        },
        onLeave: () => el.tooltip.classList.remove("is-visible"),
      }).setShots(shots);
    });
  }

  function renderFeatured() {
    const week = state.weeks[state.index];
    if (!week) {
      el.grid.innerHTML = '<div class="empty-state">No weeks match this filter yet.</div>';
      renderTrajectory();
      return;
    }
    el.weekLabel.textContent = "Week " + week.index + " · " + week.label;
    const phases = (week.season_types || []).join(" + ");
    el.weekMeta.textContent =
      phaseLabel(week) + " · " + week.games + " game" + (week.games === 1 ? "" : "s") +
      " · " + phases + " · " + (week.featured || []).length + " featured";
    el.grid.innerHTML = (week.featured || []).map(renderCard).join("");
    renderTrajectory();
    bindFeaturedCharts();
  }

  function leaderRow(row, featuredIds) {
    return (
      "<tr" + (featuredIds.has(row.player_id) ? ' class="is-featured"' : "") + ">" +
      "<td>" + row.rank + "</td>" +
      '<td class="photo-cell">' + PlayerPhotos.html(row.player_id, row.name, 26) + "</td>" +
      '<td class="player-cell">' + escapeHtml(row.name) + "</td>" +
      '<td class="team-cell">' + escapeHtml(row.team) + "</td>" +
      '<td class="num">' + row.games + "</td>" +
      '<td class="num">' + one(row.minutes) + "</td>" +
      '<td class="num">' + one(row.points) + "</td>" +
      '<td class="num">' + one(row.rebounds) + "</td>" +
      '<td class="num">' + one(row.assists) + "</td>" +
      '<td class="num">' + one(row.steals) + "</td>" +
      '<td class="num">' + one(row.blocks) + "</td>" +
      '<td class="num">' + one(row.efficiency) + "</td>" +
      '<td class="num">' + pct(row.fg_pct) + "</td>" +
      '<td class="num">' + pct(row.three_pct) + "</td>" +
      '<td class="num">' + one(row.score) + "</td>" +
      "</tr>"
    );
  }

  function renderLeaderboard() {
    const rows = (state.data && state.data.leaderboard) || [];
    const limited = (state.data && state.data.limited_sample) || [];
    const featuredIds = new Set(
      ((state.weeks[state.index] || {}).featured || []).map((player) => player.player_id)
    );
    el.leaderNote.textContent = rows.length
      ? "unofficial · through " + ((state.data && state.data.data_through) || "latest game") +
        " · ranked by " + ((state.data && state.data.ranking_metric) || "impact score")
      : "no data yet";
    el.leaderTable.innerHTML = rows.map((row) => leaderRow(row, featuredIds)).join("");

    const limitedNote = (state.data && state.data.limited_note) || "under 3 GP or under 10 MPG";
    el.limitedNote.textContent = limited.length
      ? "small sample · " + limitedNote
      : "no limited-sample players yet";
    el.limitedTable.innerHTML = limited
      .map((row) => leaderRow(row, featuredIds))
      .join("");
  }

  function renderGames() {
    const games = (state.data && state.data.recent_games) || [];
    el.recentNote.textContent = games.length ? "latest " + games.length + " completed" : "no games yet";
    if (!games.length) {
      el.games.innerHTML = '<div class="empty-state">No completed games tracked yet.</div>';
      return;
    }
    el.games.innerHTML = games
      .map((game) => {
        const awayWin = game.away.score > game.home.score;
        const lines = (game.lines || [])
          .map((line) => {
            const pm = Number(line.plus_minus);
            const tone = pm > 0 ? "pm-pos" : pm < 0 ? "pm-neg" : "";
            return (
              '<span class="game-line">' + escapeHtml(line.name) + " (" + escapeHtml(line.team) + ") " +
              "<b>" + line.points + "</b> pts · <b>" + line.rebounds + "</b> reb · <b>" +
              line.assists + "</b> ast · <b>" + line.efficiency + "</b> EFF · <span class='" + tone + "'>" +
              (pm > 0 ? "+" : "") + pm + "</span></span>"
            );
          })
          .join("");
        return (
          '<button type="button" class="game game-btn" data-game="' + escapeHtml(game.game_id) +
            '" aria-pressed="false">' +
          '<span class="game-top"><span>' + escapeHtml(game.date) + "</span>" +
          "<span>" + escapeHtml(game.season_type) + "</span></span>" +
          '<span class="game-teams">' +
          '<span class="abbr away' + (awayWin ? " winner" : "") + '">' + escapeHtml(game.away.abbr) + "</span>" +
          '<span class="score' + (awayWin ? " winner" : "") + '">' + game.away.score + "</span>" +
          '<span class="vs">@</span>' +
          '<span class="score' + (!awayWin ? " winner" : "") + '">' + game.home.score + "</span>" +
          '<span class="abbr' + (!awayWin ? " winner" : "") + '">' + escapeHtml(game.home.abbr) + "</span>" +
          "</span>" +
          (lines ? '<span class="game-lines">' + lines + "</span>" : "") +
          "</button>"
        );
      })
      .join("");
  }

  function renderStatus() {
    const data = state.data;
    if (!data) return;
    const generated = data.generated_at ? new Date(data.generated_at) : null;
    const ago = generated ? Math.max(0, Math.round((Date.now() - generated.getTime()) / 1000)) : null;
    const age = ago == null ? "unknown" : ago < 60 ? "just now" : ago < 3600 ? Math.round(ago / 60) + " min ago" : Math.round(ago / 3600) + " h ago";
    const through = data.data_through || null;
    const throughTime = through ? new Date(through + "T23:59:59").getTime() : null;
    const stale = throughTime != null && Date.now() - throughTime > 3 * 86400000;
    el.statusText.textContent = through ? "data through " + through : "generated " + age;
    el.statusPill.classList.toggle("is-stale", stale);
  }

  function render() {
    state.weeks = visibleWeeks();
    if (state.index >= state.weeks.length) state.index = Math.max(0, state.weeks.length - 1);
    if (state.index < 0) state.index = 0;

    const data = state.data;
    if (data) {
      el.seasonTitle.textContent = "Rookie Shot Timeline · " + (data.season_label || "");
      const metric = data.ranking_metric || "impact score";
      el.rankingNote.textContent = data.scope === "rookies"
        ? (data.ranking_note || "unofficial candidate ranking · " + metric)
        : "ranked by " + metric + " (all players)";
      if (data.ranking_formula) {
        el.rankingNote.title =
          data.ranking_formula + " · EFF: " + (data.efficiency_formula || "box-score efficiency per game");
      }
      const totals = data.totals || {};
      el.footerStats.textContent =
        (totals.games || 0) + " games tracked · " + (totals.players || 0) + " players · " +
        (totals.shots || 0) + " shots · " + (totals.weeks || 0) + " weeks";
    }

    renderRail();
    renderFeatured();
    renderLeaderboard();
    renderGames();
    renderStatus();
  }

  /* ── Navigation ────────────────────────────────────────────────────────── */

  function readUrlState() {
    const params = new URLSearchParams(window.location.search);
    const phase = params.get("phase");
    if (phase === "all" || phase === "competitive") {
      state.phase = phase;
      document.querySelectorAll(".chip-btn[data-phase]").forEach((button) => {
        button.classList.toggle("is-active", button.dataset.phase === phase);
      });
    }
    const metric = params.get("trend");
    if (metric && TRAJECTORY_METRICS[metric]) {
      state.trajectoryMetric = metric;
      el.trajectoryMetric.value = metric;
    }
    const week = Number(params.get("week"));
    return Number.isFinite(week) && week > 0 ? week : null;
  }

  function writeUrlState() {
    const week = state.weeks[state.index];
    if (!week || !window.history || !window.history.replaceState) return;
    const params = new URLSearchParams(window.location.search);
    params.set("phase", state.phase);
    params.set("week", String(week.index));
    params.set("trend", state.trajectoryMetric);
    window.history.replaceState({}, "", window.location.pathname + "?" + params.toString());
  }

  function selectWeek(index, scroll) {
    if (!state.weeks.length) return;
    state.index = Math.min(Math.max(index, 0), state.weeks.length - 1);
    renderRail();
    renderFeatured();
    renderLeaderboard();
    writeUrlState();
    if (scroll !== false) {
      const chip = el.rail.querySelector(".week-chip.is-active");
      if (chip && chip.scrollIntoView) chip.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    }
  }

  function togglePlay(force) {
    const shouldPlay = force == null ? !state.playing : force;
    state.playing = shouldPlay;
    el.play.innerHTML = state.playing ? "&#10073;&#10073;" : "&#9654;";
    el.play.setAttribute("aria-label", state.playing ? "Pause timeline" : "Play timeline");
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    if (state.playing) {
      state.playTimer = setInterval(() => {
        const next = state.index + 1;
        if (next >= state.weeks.length) {
          selectWeek(0);
        } else {
          selectWeek(next);
        }
      }, PLAY_MS);
    }
  }

  /* ── Data loading ──────────────────────────────────────────────────────── */

  function applyData(data, announce) {
    if (!data) return;
    const changed = state.lastSeen !== (data.generated_at || null);
    state.data = data;
    state.lastSeen = data.generated_at || null;
    if (changed || !state.rendered) {
      render();
      state.rendered = true;
    }
    if (announce && changed) toast("Timeline updated — new data loaded");
  }

  async function loadData(announce) {
    try {
      const response = await fetch(DATA_URL + "?t=" + Date.now(), { cache: "no-store" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      applyData(data, announce);
      return true;
    } catch (error) {
      if (window.TIMELINE_DATA) {
        applyData(window.TIMELINE_DATA, announce);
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

  /* ── Events ────────────────────────────────────────────────────────────── */

  el.rail.addEventListener("click", (event) => {
    const chip = event.target.closest(".week-chip");
    if (!chip) return;
    togglePlay(false);
    selectWeek(Number(chip.dataset.index));
  });

  el.prev.addEventListener("click", () => { togglePlay(false); selectWeek(state.index - 1); });
  el.next.addEventListener("click", () => { togglePlay(false); selectWeek(state.index + 1); });
  el.play.addEventListener("click", () => togglePlay());
  el.refresh.addEventListener("click", () => loadData(false));
  window.addEventListener("resize", () => {
    if (trajectoryResizeTimer) clearTimeout(trajectoryResizeTimer);
    trajectoryResizeTimer = setTimeout(() => {
      if (state.data) renderTrajectory();
    }, 100);
  });

  el.trajectoryMetric.addEventListener("change", () => {
    if (!TRAJECTORY_METRICS[el.trajectoryMetric.value]) return;
    state.trajectoryMetric = el.trajectoryMetric.value;
    renderTrajectory();
    writeUrlState();
  });

  el.trajectoryChart.addEventListener("click", (event) => {
    const point = event.target.closest(".trajectory-point, .trajectory-x-label");
    if (!point) return;
    const weekIndex = Number(point.dataset.weekIndex);
    const week = state.weeks[weekIndex];
    if (point.classList.contains("trajectory-point") && week) {
      const player = (state.data.trajectory_players || [])
        .find((item) => item.player_id === point.dataset.player);
      if (player) {
        toast(player.name + " · Week " + week.index + " · " +
          point.dataset.value + " " + TRAJECTORY_METRICS[state.trajectoryMetric].label);
      }
    }
    selectWeek(weekIndex);
  });

  el.trajectoryChart.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const point = event.target.closest(".trajectory-x-label");
    if (!point) return;
    event.preventDefault();
    event.stopPropagation();
    selectWeek(Number(point.dataset.weekIndex));
  });

  el.trajectoryLegend.addEventListener("click", (event) => {
    const button = event.target.closest(".trajectory-player");
    if (!button) return;
    const playerId = button.dataset.player;
    if (state.hiddenTrajectoryPlayers.has(playerId)) {
      state.hiddenTrajectoryPlayers.delete(playerId);
    } else {
      state.hiddenTrajectoryPlayers.add(playerId);
    }
    renderTrajectory();
    const updatedButton = Array.from(el.trajectoryLegend.querySelectorAll(".trajectory-player"))
      .find((item) => item.dataset.player === playerId);
    if (updatedButton) updatedButton.focus();
  });

  el.games.addEventListener("click", (event) => {
    const btn = event.target.closest(".game-btn");
    if (!btn) return;
    const active = !btn.classList.contains("is-active");
    document.querySelectorAll(".game-btn").forEach((other) => {
      other.classList.toggle("is-active", active && other === btn);
      other.setAttribute("aria-pressed", String(active && other === btn));
    });
    const teams = Array.from(btn.querySelectorAll(".abbr"), (team) => team.textContent);
    toast(active ? "Selected " + teams.join(" vs ") : "Game selection cleared");
  });

  document.querySelectorAll(".chip-btn[data-phase]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".chip-btn[data-phase]").forEach((other) => {
        other.classList.toggle("is-active", other === button);
      });
      state.phase = button.dataset.phase;
      const previous = state.weeks[state.index];
      state.weeks = visibleWeeks();
      const same = previous ? state.weeks.findIndex((week) => week.start === previous.start) : -1;
      state.index = same >= 0 ? same : Math.max(0, state.weeks.length - 1);
      render();
      writeUrlState();
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") { togglePlay(false); selectWeek(state.index - 1); }
    if (event.key === "ArrowRight") { togglePlay(false); selectWeek(state.index + 1); }
    if (event.key === " ") { event.preventDefault(); togglePlay(); }
  });

  document.addEventListener("mouseover", (event) => {
    if (event.target.closest(".nbc")) return;
    const shot = event.target.closest(".shot");
    if (!shot) return;
    const made = shot.dataset.made === "1";
    const far = shot.classList.contains("shot-far");
    el.tooltip.innerHTML =
      '<div class="tt-title">' + escapeHtml(shot.dataset.type || "shot") + " · " +
      escapeHtml(shot.dataset.distance || "0") + " ft</div>" +
      '<div class="tt-meta">' + escapeHtml(shot.dataset.date || "") +
      (far ? " · beyond half court" : "") + "</div>" +
      '<div class="' + (made ? "tt-made" : "tt-missed") + '">' +
      (made ? "✓ made" : "✕ missed") + "</div>";
    el.tooltip.classList.add("is-visible");
  });

  document.addEventListener("mousemove", (event) => {
    if (!el.tooltip.classList.contains("is-visible")) return;
    el.tooltip.style.left = event.clientX + "px";
    el.tooltip.style.top = event.clientY - 10 + "px";
  });

  document.addEventListener("mouseout", (event) => {
    if (event.target.closest(".nbc")) return;
    if (event.target.closest(".shot")) el.tooltip.classList.remove("is-visible");
  });

  /* ── Boot ──────────────────────────────────────────────────────────────── */

  loadData(false).then((ok) => {
    if (!ok) return;
    const requestedWeek = readUrlState();
    const weeks = visibleWeeks();
    state.weeks = weeks;
    if (requestedWeek) {
      const found = weeks.findIndex((week) => week.index === requestedWeek);
      selectWeek(found >= 0 ? found : weeks.length - 1, false);
    } else {
      selectWeek(weeks.length - 1, false);
    }
    setInterval(() => loadData(true), POLL_MS);
    setInterval(renderStatus, 30000);
  });
})();
