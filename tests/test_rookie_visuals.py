"""Tests for rookie visualization calculations."""

from __future__ import annotations

import pandas as pd

from scripts.rookie_visuals import bump_chart, radar_chart, zone_efficiency_chart


def test_bump_chart_uses_full_weekly_rankings_not_only_featured_players():
    final_names = ["Alpha", "Beta", "Gamma", "Delta"]
    payload = {
        "weeks": [
            {
                "label": "Week 1",
                "featured": [{"name": name, "rank": rank} for rank, name in enumerate(final_names[:3], 1)],
                "rankings": [{"name": name, "rank": rank} for rank, name in enumerate(final_names, 1)],
            },
        ],
        "leaderboard": [{"name": name} for name in final_names],
    }

    figure = bump_chart(payload, top_n=4)

    assert list(figure.data[3].y) == [4]


def test_radar_chart_uses_rookie_percentiles_without_clipping_raw_rates():
    stats = pd.DataFrame([
        {"player_name": "Alpha", "is_rookie": 1, "points_per_game": 20, "rebounds_per_game": 5, "assists_per_game": 4, "steals_per_game": 1, "blocks_per_game": 1},
        {"player_name": "Beta", "is_rookie": 1, "points_per_game": 10, "rebounds_per_game": 3, "assists_per_game": 2, "steals_per_game": 0.5, "blocks_per_game": 0.5},
        {"player_name": "Veteran", "is_rookie": 0, "points_per_game": 40, "rebounds_per_game": 12, "assists_per_game": 10, "steals_per_game": 3, "blocks_per_game": 3},
    ])

    figure = radar_chart(stats, ["Alpha"])

    assert list(figure.data[0].r[:-1]) == [100, 100, 100, 100, 100]
    assert list(figure.data[0].customdata) == [20, 5, 4, 1, 1, 20]
    assert figure.layout.polar.radialaxis.range == (0, 100)


def test_zone_efficiency_respects_shot_type_for_long_two_pointers():
    shots = pd.DataFrame([
        {"player_name": "Alpha", "court_x": 0.0, "court_y": 24.0, "made": 1, "is_three": 0},
        {"player_name": "Alpha", "court_x": 0.0, "court_y": 26.0, "made": 0, "is_three": 1},
    ])

    figure = zone_efficiency_chart(pd.DataFrame(), shots, ["Alpha"])

    mid, three = figure.data[1], figure.data[2]
    assert list(mid.text) == ["100.0% (1)"]
    assert list(three.text) == ["0.0% (1)"]
