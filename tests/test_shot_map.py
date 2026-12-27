"""Tests for the all-rookie shot map builder."""

from __future__ import annotations

import json

import pandas as pd

from src import shot_map
from tests.test_timeline import sample_frames


def test_build_shot_map_keeps_only_rookies():
    games, stats, shots = sample_frames()
    payload = shot_map.build_shot_map(games, stats, shots, rookies_only=True)

    shooter_ids = {shot["player_id"] for shot in payload["shots"]}
    assert shooter_ids == {"p1"}

    player_ids = {player["player_id"] for player in payload["players"]}
    assert player_ids == {"p1", "p2"}


def test_build_shot_map_can_include_everyone():
    games, stats, shots = sample_frames()
    payload = shot_map.build_shot_map(games, stats, shots, rookies_only=False)

    player_ids = {player["player_id"] for player in payload["players"]}
    assert player_ids == {"p1", "p2", "p3"}
    assert payload["scope"] == "all"


def test_build_shot_map_totals_and_lines():
    games, stats, shots = sample_frames()
    payload = shot_map.build_shot_map(games, stats, shots)

    totals = payload["totals"]
    assert payload["season_year"] == 2027
    assert payload["season_label"] == "2026-27"
    assert payload["data_through"] == "2026-10-27"
    assert totals["games"] == 3
    assert totals["games_with_shots"] == 2
    assert totals["players"] == 2
    assert totals["players_with_shots"] == 1
    assert totals["shots"] == 3
    assert totals["made"] == 2

    alpha = next(player for player in payload["players"] if player["player_id"] == "p1")
    assert alpha["name"] == "Alpha Rookie"
    assert alpha["games"] == 2
    assert alpha["shots"] == 3
    assert alpha["made"] == 2
    assert alpha["points"] == 22.0
    assert alpha["zones"]["rim"]["attempts"] == 1
    assert alpha["zones"]["mid"]["attempts"] == 1
    assert alpha["zones"]["three"]["attempts"] == 1


def test_build_shot_map_shot_rows_carry_ownership():
    games, stats, shots = sample_frames()
    payload = shot_map.build_shot_map(games, stats, shots)

    shot = payload["shots"][0]
    assert set(shot) >= {
        "player_id", "game_id", "date", "x", "y", "made", "three",
        "distance", "type", "period", "clock",
    }
    assert shot["player_id"] == "p1"
    assert shot["game_id"] == "g1"
    assert shot["date"] == "2026-10-20"
    assert shot["made"] == 1
    assert shot["three"] == 0


def test_zone_counts_keeps_long_two_point_shots_out_of_three_point_zone():
    shots = pd.DataFrame([
        {
            "distance": 22.5,
            "is_three": 0,
            "made": 1,
        },
        {
            "distance": 24.0,
            "is_three": 1,
            "made": 0,
        },
    ])

    zones = shot_map._zone_counts(shots)

    assert zones["mid"]["attempts"] == 1
    assert zones["three"]["attempts"] == 1


def test_metric_ratings_use_position_peers_and_preserve_sample_warnings():
    players = []
    for index, (games, points, turnovers, fg_attempts) in enumerate([
        (12, 20.0, 1.0, 60),
        (12, 15.0, 2.0, 60),
        (12, 10.0, 3.0, 60),
        (12, 5.0, 4.0, 49),
        (9, 30.0, 0.5, 60),
    ]):
        players.append(
            {
                "player_id": f"p{index}",
                "position": "G",
                "is_rookie": 1,
                "games": games,
                "points": points,
                "turnovers": turnovers,
                "efficiency": points,
                "rebounds": 4.0,
                "assists": 3.0,
                "steals": 1.0,
                "blocks": 0.5,
                "field_goal_pct": points / 40,
                "three_point_pct": 0.35,
                "free_throw_pct": 0.8,
                "field_goal_attempts": fg_attempts,
                "three_point_attempts": 60,
                "free_throw_attempts": 60,
                "zones": {
                    "rim": {"attempts": 60, "pct": 0.6},
                    "mid": {"attempts": 60, "pct": 0.4},
                    "three": {"attempts": 60, "pct": 0.35},
                },
            }
        )

    shot_map._add_metric_ratings(players, rookies_only=True)
    ratings = {rating["key"]: rating for rating in players[0]["metric_ratings"]}
    limited_player_ratings = {
        rating["key"]: rating for rating in players[4]["metric_ratings"]
    }

    assert ratings["points"]["status"] == "strength"
    assert ratings["points"]["percentile"] == 87.5
    assert ratings["turnovers"]["status"] == "strength"
    assert ratings["field_goal_pct"]["peer_count"] == 4
    assert limited_player_ratings["points"]["status"] == "limited_sample"
    assert limited_player_ratings["points"]["percentile"] is None


def test_build_shot_map_weeks_and_game_index():
    games, stats, shots = sample_frames()
    payload = shot_map.build_shot_map(games, stats, shots)

    assert len(payload["weeks"]) == 2
    first_week = payload["weeks"][0]
    assert first_week["start"] == "2026-10-19"
    assert first_week["games"] == 2
    assert first_week["shots"] == 3

    second_week = payload["weeks"][1]
    assert second_week["start"] == "2026-10-26"
    assert second_week["games"] == 1
    assert second_week["shots"] == 0

    game_ids = [game["game_id"] for game in payload["games"]]
    assert game_ids == ["g1", "g2", "g3"]

    g1 = next(game for game in payload["games"] if game["game_id"] == "g1")
    assert g1["shots"] == 2
    assert g1["players"] == 1
    assert g1["home"]["abbr"] == "HOM"


def test_build_shot_map_handles_empty_input():
    payload = shot_map.build_shot_map(pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert payload["season_year"] is None
    assert payload["weeks"] == []
    assert payload["players"] == []
    assert payload["shots"] == []
    assert payload["totals"] == {}


def test_build_shot_map_keeps_player_profiles_when_shots_are_unavailable():
    games, stats, shots = sample_frames()

    payload = shot_map.build_shot_map(games, stats, shots.iloc[0:0])

    assert {player["player_id"] for player in payload["players"]} == {"p1", "p2"}
    assert payload["shots"] == []
    assert payload["totals"]["shots"] == 0
    assert payload["data_through"] == "2026-10-27"


def test_write_shot_map_writes_json_and_js(tmp_path):
    games, stats, shots = sample_frames()
    payload = shot_map.build_shot_map(games, stats, shots)

    json_path, js_path = shot_map.write_shot_map(payload, tmp_path)

    assert json.loads(json_path.read_text(encoding="utf-8"))["totals"]["shots"] == 3
    wrapper = js_path.read_text(encoding="utf-8")
    assert wrapper.startswith("window.SHOTS_DATA = ")
    assert json.loads(wrapper[len("window.SHOTS_DATA = "):].rstrip().rstrip(";"))["totals"]["shots"] == 3
