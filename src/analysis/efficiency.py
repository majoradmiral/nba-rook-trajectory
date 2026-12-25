"""Canonical per-game impact and box-score efficiency calculations."""

from __future__ import annotations

from typing import Any


IMPACT_SCORE_FORMULA = "PTS + 1.2×REB + 1.5×AST + 2×STL + 2×BLK − TOV"
BOX_EFFICIENCY_FORMULA = "PTS + REB + AST + STL + BLK − missed FG − missed FT − TOV"

DEFENSIVE_RATING_FORMULA = "2×STL + 2×BLK + 0.5×DREB − 0.5×PF + 0.1×+/-"

DEFENSIVE_ASSET_THRESHOLD = 2.0
DEFENSIVE_LIABILITY_THRESHOLD = 0.0
DEFENSIVE_ACTIVITY_LIABILITY_CAP = 0.8


def impact_score(
    points: Any,
    rebounds: Any,
    assists: Any,
    steals: Any,
    blocks: Any,
    turnovers: Any,
) -> Any:
    """Calculate the weighted per-game score used for ROTY ranking."""
    return (
        points
        + 1.2 * rebounds
        + 1.5 * assists
        + 2.0 * steals
        + 2.0 * blocks
        - turnovers
    )


def box_efficiency(
    points: Any,
    rebounds: Any,
    assists: Any,
    steals: Any,
    blocks: Any,
    field_goals_made: Any,
    field_goals_attempted: Any,
    free_throws_made: Any,
    free_throws_attempted: Any,
    turnovers: Any,
) -> Any:
    """Calculate box-score EFF, including missed field goals and free throws."""
    return (
        points
        + rebounds
        + assists
        + steals
        + blocks
        - (field_goals_attempted - field_goals_made)
        - (free_throws_attempted - free_throws_made)
        - turnovers
    )


def defensive_rating(
    steals: Any,
    blocks: Any,
    defensive_rebounds: Any,
    personal_fouls: Any,
    plus_minus: Any,
) -> Any:
    """Calculate a per-game defensive rating.

    Positive: steals, blocks, defensive rebounds, plus/minus.
    Negative: personal fouls.
    """
    return (
        2.0 * steals
        + 2.0 * blocks
        + 0.5 * defensive_rebounds
        - 0.5 * personal_fouls
        + 0.1 * plus_minus
    )


def classify_defensive_impact(
    defensive_rating_value: Any,
    defensive_activity: Any,
) -> str:
    """Classify a player's defensive impact.

    Returns one of: "Defensive Asset", "Neutral", "Defensive Liability".
    """
    if (
        defensive_rating_value >= DEFENSIVE_ASSET_THRESHOLD
        or defensive_activity >= 2.5
    ):
        return "Defensive Asset"
    if (
        defensive_rating_value <= DEFENSIVE_LIABILITY_THRESHOLD
        and defensive_activity <= DEFENSIVE_ACTIVITY_LIABILITY_CAP
    ):
        return "Defensive Liability"
    return "Neutral"
