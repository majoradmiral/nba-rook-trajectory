"""Tests for the ESPN injury + missed-game tracker payload."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from src import injury_tracker
from src.config import ROOT


INJURY_FEED = {
    "injuries": [
        {
            "displayName": "AAA",
            "injuries": [
                {
                    "id": "inj1",
                    "status": "Out",
                    "date": "2026-11-13T18:00Z",
                    "shortComment": "Rookie (ankle) is out two weeks.",
                    "athlete": {
                        "displayName": "Alpha Rookie",
                        "team": {"abbreviation": "AAA"},
                        "links": [{"href": "https://www.espn.com/nba/player/_/id/101/alpha"}],
                    },
                    "details": {
                        "type": "Ankle",
                        "detail": "Sprain",
                        "side": "Right",
                        "returnDate": "2026-11-30",
                        "fantasyStatus": {"abbreviation": "OUT"},
                    },
                }
            ],
        },
        {
            "displayName": "AAA",
            "injuries": [
                {
                    "id": "inj2",
                    "status": "Out",
                    "date": "2026-11-13T18:00Z",
                    "shortComment": "Veteran (knee) is out.",
                    "athlete": {
                        "id": "202",
                        "displayName": "Beta Vet",
                        "team": {"abbreviation": "AAA"},
                    },
                    "details": {"type": "Knee", "fantasyStatus": {"abbreviation": "OUT"}},
                }
            ],
        },
    ]
}


def _game(game_id: str, game_date: str) -> dict:
    return {
        "game_id": game_id,
        "season_year": 2027,
        "season_type": "regular",
        "game_date": game_date,
        "home_team": "A",
        "home_abbr": "AAA",
        "away_abbr": "BBB",
        "home_score": 110,
        "away_score": 100,
        "status": "post",
        "source": "espn_scoreboard",
    }


def _stats_row(game_id: str, game_date: str, player_id: str, name: str, **overrides) -> dict:
    row = {
        "game_id": game_id,
        "season_year": 2027,
        "season_type": "regular",
        "game_date": game_date,
        "player_id": player_id,
        "player_name": name,
        "team_abbr": "AAA",
        "position": "G",
        "minutes": 30.0,
        "points": 20,
        "field_goals_made": 8,
        "field_goals_attempted": 16,
        "three_pointers_made": 2,
        "three_pointers_attempted": 5,
        "free_throws_made": 2,
        "free_throws_attempted": 3,
        "rebounds": 5,
        "assists": 4,
        "turnovers": 2,
        "steals": 1,
        "blocks": 0,
        "plus_minus": 8,
        "is_rookie": 1,
    }
    row.update(overrides)
    return row


def sample_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    games = pd.DataFrame([
        _game("g1", "2026-11-10"),
        _game("g2", "2026-11-12"),
        _game("g3", "2026-11-14"),
        _game("g4", "2026-11-16"),
    ])
    stats = pd.DataFrame([
        _stats_row("g1", "2026-11-10", "101", "Alpha Rookie"),
        _stats_row("g2", "2026-11-12", "101", "Alpha Rookie"),
        _stats_row("g3", "2026-11-14", "101", "Alpha Rookie", minutes=0, points=0,
                   field_goals_made=0, field_goals_attempted=0, free_throws_made=0,
                   free_throws_attempted=0, rebounds=0, assists=0, steals=0,
                   turnovers=0, plus_minus=0),
        # No 101 row in g4 — a true absence from the box score.
        _stats_row("g1", "2026-11-10", "202", "Beta Vet", points=10, field_goals_made=5,
                   field_goals_attempted=10, free_throws_made=1, free_throws_attempted=2,
                   rebounds=2, assists=1, steals=0, turnovers=1, is_rookie=0),
        _stats_row("g2", "2026-11-12", "202", "Beta Vet", points=10, field_goals_made=5,
                   field_goals_attempted=10, free_throws_made=1, free_throws_attempted=2,
                   rebounds=2, assists=1, steals=0, turnovers=1, is_rookie=0),
        _stats_row("g3", "2026-11-14", "202", "Beta Vet", points=10, field_goals_made=5,
                   field_goals_attempted=10, free_throws_made=1, free_throws_attempted=2,
                   rebounds=2, assists=1, steals=0, turnovers=1, is_rookie=0),
        _stats_row("g4", "2026-11-16", "202", "Beta Vet", points=10, field_goals_made=5,
                   field_goals_attempted=10, free_throws_made=1, free_throws_attempted=2,
                   rebounds=2, assists=1, steals=0, turnovers=1, is_rookie=0),
    ])
    return games, stats


def test_classify_injury_groups_body_parts_and_non_injury_reports():
    assert injury_tracker.classify_injury("Ankle") == "Lower body"
    assert injury_tracker.classify_injury("", "torn ACL in right knee") == "Lower body"
    assert injury_tracker.classify_injury("Hand", "fractured wrist") == "Upper body"
    assert injury_tracker.classify_injury("Groin") == "Core / hip"
    assert injury_tracker.classify_injury("Head", "concussion protocol") == "Head"
    assert injury_tracker.classify_injury("", "out with the flu") == "Illness"
    assert injury_tracker.classify_injury("", "rest on second night of back-to-back") == "Rest / personal"
    assert injury_tracker.classify_injury("", "") == "Other"


def test_parse_injury_feed_extracts_ids_from_links():
    rows = injury_tracker.parse_injury_feed(INJURY_FEED)
    assert len(rows) == 2
    rookie = rows[0]
    assert rookie["player_id"] == "101"
    assert rookie["category"] == "Lower body"
    assert rookie["status"] == "Out"
    assert rookie["report_date"] == "2026-11-13"
    assert rookie["return_date"] == "2026-11-30"


def test_build_payload_flags_absences_and_efficiency_swing():
    games, stats = sample_frames()
    payload = injury_tracker.build_injury_payload(
        games,
        stats,
        injury_tracker.parse_injury_feed(INJURY_FEED),
        generated_at=datetime(2026, 11, 17, tzinfo=timezone.utc),
    )

    assert payload["season_label"] == "2026-27"
    assert payload["window_start"] == "2026-10-27"
    assert payload["window_end"] == "2026-11-16"
    assert payload["totals"] == {
        "players": 1,
        "reported_injuries": 1,
        "active_out": 1,
        "missed_games": 2,
    }

    player = payload["players"][0]
    assert player["player_id"] == "101"
    assert player["injury"]["body_part"] == "Ankle"
    assert player["injury"]["category"] == "Lower body"
    assert player["availability"] == {
        "team_games": 4,
        "games_played": 2,
        "games_missed": 2,
        "pct": 50.0,
    }
    assert player["efficiency"]["player_eff"] == 19.0
    assert player["efficiency"]["team_with"] == 25.0
    assert player["efficiency"]["team_without"] == 6.0
    assert player["efficiency"]["delta"] == -19.0

    assert [game["date"] for game in player["recent_games"]] == [
        "2026-11-16", "2026-11-14", "2026-11-12", "2026-11-10"
    ]
    assert [game["played"] for game in player["recent_games"]] == [False, False, True, True]
    assert player["recent_games"][0]["injury_status"] == "Out"
    assert player["streaks"] == [
        {
            "start": "2026-11-14",
            "end": "2026-11-16",
            "games": 2,
            "cause": "Ankle",
            "category": "Lower body",
            "status": "Out",
        }
    ]


def test_injured_veterans_are_not_tracked():
    games, stats = sample_frames()
    payload = injury_tracker.build_injury_payload(
        games, stats, injury_tracker.parse_injury_feed(INJURY_FEED)
    )
    assert [player["player_id"] for player in payload["players"]] == ["101"]


def test_write_payload_creates_json_and_file_fallback(tmp_path):
    payload = {"generated_at": "2026-11-17T00:00:00+00:00", "players": [], "totals": {}}
    json_path, js_path = injury_tracker.write_injury_payload(payload, tmp_path)
    assert json_path.read_text(encoding="utf-8").startswith("{")
    assert "window.INJURY_DATA = " in js_path.read_text(encoding="utf-8")


def test_all_site_pages_link_to_the_injury_tab():
    site = ROOT / "site"
    assert (site / "injuries.html").exists()
    for page in ("index.html", "shots.html", "injuries.html"):
        assert 'href="injuries.html"' in (site / page).read_text(encoding="utf-8")
