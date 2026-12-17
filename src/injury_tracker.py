"""Rookie injury tracker: ESPN injury reports joined to recent games played.

The page needs two things that live in different places:

* injury type, status and timeline — from ESPN's public NBA injuries feed,
* absences and their efficiency effect — from the box scores already stored in
  ``data/processed/nba_season.db`` by :mod:`src.season_tracker`.

For each tracked rookie the builder compares every team game in a recent window
with the player's box-score row. A game with no row (or zero minutes) counts as
an absence. Team EFF in those games is compared with team EFF when the player
was active, so the page can show the ``+/-`` swing their absence brought.

Output is ``site/data/injuries.json`` plus an ``injuries.js`` wrapper for
opening the page straight from disk.

Usage:
    python -m src.injury_tracker
    python -m src.injury_tracker --days 30
    python -m src.injury_tracker --no-fetch   # rebuild from the local database
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

import pandas as pd
import requests

from src.config import ROOT
from src.analysis.efficiency import BOX_EFFICIENCY_FORMULA, box_efficiency
from src.espn_client import BASE_URL
from src.season_tracker import DB_PATH, load_games, load_player_stats

logger = logging.getLogger(__name__)

SITE_DIR = ROOT / "site"
DATA_DIR = SITE_DIR / "data"
INJURY_URL = f"{BASE_URL}/nba/injuries"

DEFAULT_WINDOW_DAYS = 21
DEFAULT_LIMIT = 15
MIN_SEASON_GAMES = 2  # ignore cameos with no real run in the league
MIN_SEASON_MPG = 10.0  # unreported absences need a rotation-sized role

CATEGORY_LOWER = "Lower body"
CATEGORY_UPPER = "Upper body"
CATEGORY_CORE = "Core / hip"
CATEGORY_HEAD = "Head"
CATEGORY_ILLNESS = "Illness"
CATEGORY_REST = "Rest / personal"
CATEGORY_OTHER = "Other"
CATEGORY_UNREPORTED = "Unreported absence"

# Ordered so specific patterns win over broad ones (e.g. "heel" before "leg").
_CATEGORY_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (CATEGORY_HEAD, ("concussion", "head", "face", "eye", "forehead", "skull")),
    (CATEGORY_ILLNESS, ("illness", "flu", "covid", "virus", "sick", "nausea")),
    (CATEGORY_REST, ("rest", "load management", "personal", "dnp", "inactive")),
    (CATEGORY_CORE, ("oblique", "groin", "hip", "abdomen", "abdominal", "back")),
    (CATEGORY_LOWER, ("ankle", "foot", "knee", "leg", "heel", "toe", "calf", "hamstring", "achilles", "quad", "shin")),
    (CATEGORY_UPPER, ("hand", "wrist", "shoulder", "elbow", "arm", "thumb", "finger", "clavicle")),
)

_COMPETITIVE_TYPES = ("regular", "playoffs")
EFFICIENCY_FORMULA = BOX_EFFICIENCY_FORMULA
EFF_DELTA_NOTE = (
    "Team EFF while absent minus team EFF while active. Negative means the "
    "team was worse without the player; positive means it was better."
)


# ── Helpers ──────────────────────────────────────────────────────────────────

def _number(value: object) -> float:
    """Coerce an ESPN/SQLite value into a float without raising."""
    if value is None or value == "":
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _day(value: object) -> Optional[date]:
    text = str(value or "")[:10]
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _mean(values: list[float]) -> Optional[float]:
    return round(sum(values) / len(values), 2) if values else None


def efficiency(row: object) -> float:
    """Box-score efficiency for one player-game row."""
    return round(
        box_efficiency(
            _number(getattr(row, "points", 0)),
            _number(getattr(row, "rebounds", 0)),
            _number(getattr(row, "assists", 0)),
            _number(getattr(row, "steals", 0)),
            _number(getattr(row, "blocks", 0)),
            _number(getattr(row, "field_goals_made", 0)),
            _number(getattr(row, "field_goals_attempted", 0)),
            _number(getattr(row, "free_throws_made", 0)),
            _number(getattr(row, "free_throws_attempted", 0)),
            _number(getattr(row, "turnovers", 0)),
        ),
        2,
    )


def classify_injury(
    body_part: str = "",
    comment: str = "",
    detail: str = "",
) -> str:
    """Map ESPN's free-text injury fields onto a small set of readable types."""
    text = " ".join(str(value or "") for value in (body_part, detail, comment)).lower()
    if not text.strip():
        return CATEGORY_OTHER
    for category, patterns in _CATEGORY_PATTERNS:
        for pattern in patterns:
            if re.search(r"\b" + re.escape(pattern) + r"\b", text):
                return category
    return CATEGORY_OTHER


def parse_injury_feed(payload: dict) -> list[dict]:
    """Flatten ESPN's team-grouped injuries feed into one row per report."""
    injuries: list[dict] = []
    for group in payload.get("injuries", []) or []:
        for entry in group.get("injuries", []) or []:
            athlete = entry.get("athlete") or {}
            player_id = str(athlete.get("id") or "")
            if not player_id:
                for link in athlete.get("links") or []:
                    match = re.search(r"/id/(\d+)", str(link.get("href", "")))
                    if match:
                        player_id = match.group(1)
                        break
            if not player_id:
                continue

            details = entry.get("details") or {}
            body_part = str(details.get("type") or "")
            detail = str(details.get("detail") or "")
            comment = str(entry.get("shortComment") or entry.get("longComment") or "")
            status = str(entry.get("status") or "Unknown")
            injuries.append(
                {
                    "player_id": player_id,
                    "name": str(athlete.get("displayName") or ""),
                    "team": str((athlete.get("team") or {}).get("abbreviation") or ""),
                    "status": status,
                    "status_abbr": str((details.get("fantasyStatus") or {}).get("abbreviation") or ""),
                    "body_part": body_part,
                    "category": classify_injury(body_part, comment, detail),
                    "detail": detail,
                    "side": str(details.get("side") or ""),
                    "comment": comment,
                    "report_date": str(entry.get("date") or "")[:10],
                    "return_date": str(details.get("returnDate") or ""),
                }
            )
    return injuries


def fetch_injuries(timeout: int = 20) -> tuple[list[dict], Optional[str]]:
    """Fetch the ESPN injuries feed, degrading to an empty list on failure."""
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    try:
        response = session.get(INJURY_URL, timeout=timeout)
        response.raise_for_status()
        return parse_injury_feed(response.json()), None
    except Exception as exc:  # the page still works from cached box scores
        logger.warning("ESPN injuries fetch failed: %s", exc)
        return [], str(exc)


def _name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _injury_at(injuries: list[dict], day: date) -> Optional[dict]:
    """Most recent report that was active on ``day``."""
    active = []
    for injury in injuries:
        reported = _day(injury.get("report_date"))
        returned = _day(injury.get("return_date"))
        if reported is None or reported > day:
            continue
        if returned and returned < day and injury.get("status", "").lower() != "out":
            continue
        active.append(injury)
    if not active:
        return None
    return max(active, key=lambda item: item.get("report_date") or "")


def _injury_for_streak(injuries: list[dict], first: date, last: date) -> Optional[dict]:
    overlapping = []
    for injury in injuries:
        reported = _day(injury.get("report_date"))
        returned = _day(injury.get("return_date"))
        if reported is None or reported > last:
            continue
        if returned and returned < first:
            continue
        overlapping.append(injury)
    if not overlapping:
        return None
    return max(overlapping, key=lambda item: item.get("report_date") or "")


def _streaks(games: list[dict], injuries: list[dict]) -> list[dict]:
    """Collapse consecutive missed games into dated absence stretches."""
    runs: list[list[dict]] = []
    current: list[dict] = []
    for game in games:
        if game["played"]:
            if current:
                runs.append(current)
                current = []
        else:
            current.append(game)
    if current:
        runs.append(current)

    streaks = []
    for run in runs:
        first = _day(run[0]["date"])
        last = _day(run[-1]["date"])
        if first is None or last is None:
            continue
        cause = _injury_for_streak(injuries, first, last)
        streaks.append(
            {
                "start": first.isoformat(),
                "end": last.isoformat(),
                "games": len(run),
                "cause": (cause or {}).get("body_part") or CATEGORY_UNREPORTED,
                "category": (cause or {}).get("category") or CATEGORY_UNREPORTED,
                "status": (cause or {}).get("status") or "Unreported",
            }
        )
    return streaks


# ── Payload builder ──────────────────────────────────────────────────────────

def build_injury_payload(
    games: pd.DataFrame,
    stats: pd.DataFrame,
    injuries: Optional[list[dict]] = None,
    days: int = DEFAULT_WINDOW_DAYS,
    limit: int = DEFAULT_LIMIT,
    generated_at: Optional[datetime] = None,
    source_error: Optional[str] = None,
) -> dict:
    """Join injury reports to recent games and compute the EFF swing."""
    generated_at = generated_at or datetime.now(timezone.utc)
    injuries = injuries or []
    payload: dict = {
        "generated_at": generated_at.replace(microsecond=0).isoformat(),
        "season_year": None,
        "season_label": "",
        "window_days": days,
        "window_start": None,
        "window_end": None,
        "source": "ESPN injuries feed + ESPN box scores",
        "source_error": source_error,
        "efficiency_formula": EFFICIENCY_FORMULA,
        "eff_delta_note": EFF_DELTA_NOTE,
        "totals": {
            "players": 0,
            "reported_injuries": 0,
            "active_out": 0,
            "missed_games": 0,
        },
        "players": [],
    }
    if games.empty or stats.empty:
        return payload

    season_year = int(pd.to_numeric(games["season_year"], errors="coerce").max())
    payload["season_year"] = season_year
    payload["season_label"] = f"{season_year - 1}-{str(season_year)[-2:]}"
    games = games[games["season_year"] == season_year].copy()
    stats = stats[stats["season_year"] == season_year].copy()

    competitive = games[games["season_type"].isin(_COMPETITIVE_TYPES)]
    if not competitive.empty:
        games = competitive.copy()
    stats = stats[stats["season_type"].isin(set(games["season_type"]))].copy()

    games["game_date"] = pd.to_datetime(games["game_date"]).dt.date
    stats["game_date"] = pd.to_datetime(stats["game_date"]).dt.date
    if games.empty:
        return payload

    window_end = max(games["game_date"])
    window_start = window_end - timedelta(days=max(1, days) - 1)
    payload["window_start"] = window_start.isoformat()
    payload["window_end"] = window_end.isoformat()

    window_games = games[
        (games["game_date"] >= window_start) & (games["game_date"] <= window_end)
    ].copy()
    window_stats = stats[
        (stats["game_date"] >= window_start) & (stats["game_date"] <= window_end)
    ].copy()

    # Team EFF for every (game, team) pair comes from all box-score rows, not
    # just rookies, so it is a fair baseline for the absence comparison.
    team_eff: dict[tuple[str, str], float] = {}
    team_totals: dict[tuple[str, str], list[float]] = {}
    for row in window_stats.itertuples(index=False):
        key = (str(row.game_id), str(row.team_abbr))
        team_totals.setdefault(key, []).append(efficiency(row))
    team_eff = {key: round(sum(values), 2) for key, values in team_totals.items()}

    by_id: dict[str, list[dict]] = {}
    by_name: dict[str, list[dict]] = {}
    for injury in injuries:
        by_id.setdefault(injury["player_id"], []).append(injury)
        by_name.setdefault((_name_key(injury["name"]), injury["team"]), []).append(injury)

    # Only first-year players belong in the tracker. Injured veterans in the
    # league-wide ESPN feed are deliberately left out, even when their id is
    # present in the database.
    candidate_ids = set(stats.loc[stats["is_rookie"] == 1, "player_id"].astype(str))
    player_rows: list[dict] = []

    for player_id in sorted(candidate_ids):
        player_stats = stats[stats["player_id"].astype(str) == player_id]
        if player_stats.empty:
            continue
        player_stats = player_stats.sort_values("game_date")
        recent_rows = player_stats[
            (player_stats["game_date"] >= window_start)
            & (player_stats["game_date"] <= window_end)
        ]
        latest = player_stats.iloc[-1]
        name = str(latest.player_name)
        team = str(latest.team_abbr or "")
        position = str(getattr(latest, "position", "") or "")

        matched = list(by_id.get(player_id, []))
        if not matched:
            matched = list(by_name.get((_name_key(name), team), []))
        matched.sort(key=lambda item: item.get("report_date") or "", reverse=True)

        played_all = player_stats[player_stats["minutes"] > 0]
        if not matched and (
            len(played_all) < MIN_SEASON_GAMES
            or float(played_all["minutes"].mean()) < MIN_SEASON_MPG
        ):
            continue

        if team and team in set(player_stats["team_abbr"]):
            team_rows = player_stats[player_stats["team_abbr"] == team]
            played_rows = team_rows[team_rows["minutes"] > 0]
        else:
            team_rows = player_stats
            played_rows = team_rows[team_rows["minutes"] > 0]
        team = str((played_rows.iloc[-1].team_abbr if not played_rows.empty else latest.team_abbr) or "")
        team_first = (
            min(played_rows["game_date"]) if not played_rows.empty else None
        )

        team_games = [
            game for game in window_games.itertuples(index=False)
            if team in (str(game.home_abbr), str(game.away_abbr))
            and (team_first is None or game.game_date >= team_first)
        ]
        team_games.sort(key=lambda game: (game.game_date, str(game.game_id)))

        rows_by_game = {
            str(row.game_id): row for row in recent_rows.itertuples(index=False)
        }
        recent_games: list[dict] = []
        with_eff: list[float] = []
        without_eff: list[float] = []
        player_eff: list[float] = []
        plus_minus: list[float] = []

        for game in team_games:
            game_id = str(game.game_id)
            row = rows_by_game.get(game_id)
            played = bool(row is not None and _number(getattr(row, "minutes", 0)) > 0)
            day = game.game_date
            game_eff = team_eff.get((game_id, team), 0.0)
            if played:
                with_eff.append(game_eff)
                player_eff.append(efficiency(row))
                plus_minus.append(_number(getattr(row, "plus_minus", 0)))
            else:
                without_eff.append(game_eff)

            active_injury = _injury_at(matched, day)
            recent_games.append(
                {
                    "game_id": game_id,
                    "date": day.isoformat(),
                    "opponent": str(game.away_abbr if team == game.home_abbr else game.home_abbr),
                    "venue": "vs" if team == game.home_abbr else "@",
                    "played": played,
                    "minutes": round(_number(getattr(row, "minutes", 0)), 1) if row is not None else 0.0,
                    "efficiency": efficiency(row) if row is not None else 0.0,
                    "plus_minus": int(_number(getattr(row, "plus_minus", 0))) if row is not None else 0,
                    "injury_status": (active_injury or {}).get("status") or "",
                }
            )

        games_played = len(player_eff)
        games_missed = len(team_games) - games_played
        if not matched and games_missed == 0:
            continue

        eff_with = _mean(with_eff)
        eff_without = _mean(without_eff)
        delta = (
            round(eff_without - eff_with, 2)
            if eff_with is not None and eff_without is not None else None
        )
        current = matched[0] if matched else None

        player_rows.append(
            {
                "player_id": str(player_id),
                "name": name,
                "team": team,
                "position": position,
                "injury": current,
                "history": [
                    {
                        "status": item["status"],
                        "body_part": item["body_part"],
                        "category": item["category"],
                        "report_date": item["report_date"],
                        "return_date": item["return_date"],
                    }
                    for item in matched
                ],
                "availability": {
                    "team_games": len(team_games),
                    "games_played": games_played,
                    "games_missed": games_missed,
                    "pct": round(100 * games_played / len(team_games), 1) if team_games else 0.0,
                },
                "efficiency": {
                    "player_eff": _mean(player_eff),
                    "team_with": eff_with,
                    "team_without": eff_without,
                    "delta": delta,
                    "plus_minus": _mean(plus_minus),
                },
                "recent_games": list(reversed(recent_games)),
                "streaks": _streaks(recent_games, matched),
            }
        )

    def report_order(item: dict) -> int:
        reported = _day((item["injury"] or {}).get("report_date"))
        return -reported.toordinal() if reported else 0

    player_rows.sort(
        key=lambda item: (
            0 if (item["injury"] or {}).get("status", "").lower() == "out" else 1,
            -item["availability"]["games_missed"],
            report_order(item),
            item["name"],
        )
    )
    payload["players"] = player_rows[: max(1, limit)]
    payload["totals"] = {
        "players": len(payload["players"]),
        "reported_injuries": sum(1 for item in payload["players"] if item["injury"]),
        "active_out": sum(
            1 for item in payload["players"]
            if (item["injury"] or {}).get("status", "").lower() == "out"
        ),
        "missed_games": sum(item["availability"]["games_missed"] for item in payload["players"]),
    }
    return payload


def write_injury_payload(payload: dict, data_dir: str | Path = DATA_DIR) -> tuple[Path, Path]:
    """Write ``injuries.json`` and the ``injuries.js`` file:// fallback."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    json_path = data_dir / "injuries.json"
    js_path = data_dir / "injuries.js"

    json_text = json.dumps(payload, indent=2, default=str)
    json_path.write_text(json_text, encoding="utf-8")
    js_path.write_text(
        "window.INJURY_DATA = " + json.dumps(payload, separators=(",", ":"), default=str) + ";\n",
        encoding="utf-8",
    )
    logger.info("Wrote %s (%.1f KB)", json_path, len(json_text) / 1024)
    return json_path, js_path


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Build the rookie injury tracker payload.")
    parser.add_argument("--db", default=str(DB_PATH), help="Season database path.")
    parser.add_argument("--days", type=int, default=DEFAULT_WINDOW_DAYS, help="Recent-game window in days.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Maximum players in the payload.")
    parser.add_argument("--no-fetch", action="store_true", help="Skip ESPN and rebuild from the database.")
    parser.add_argument("--feed-file", default=None, help="Read a saved ESPN injuries JSON payload instead of fetching.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    source_error: Optional[str] = None
    injuries: list[dict] = []
    if args.feed_file:
        payload = json.loads(Path(args.feed_file).read_text(encoding="utf-8"))
        injuries = parse_injury_feed(payload)
    elif not args.no_fetch:
        injuries, source_error = fetch_injuries()

    games = load_games(args.db)
    stats = load_player_stats(args.db)
    result = build_injury_payload(
        games,
        stats,
        injuries,
        days=args.days,
        limit=args.limit,
        source_error=source_error,
    )
    write_injury_payload(result)

    totals = result["totals"]
    print(f"Season {result.get('season_label') or result.get('season_year') or '—'}")
    print(f"  window: {result['window_start']} to {result['window_end']}")
    print(f"  reported injuries: {totals['reported_injuries']} ({totals['active_out']} out)")
    print(f"  absences tracked: {totals['missed_games']} across {totals['players']} rookies")
    if source_error:
        print(f"  ESPN injuries unavailable: {source_error}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    main()
