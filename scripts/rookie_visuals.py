"""Rookie visualization suite for the 2026-27 season.

Builds plotly figures from the local season database:
  * Shot charts (made vs. missed on a court fixture)
  * Weekly ROTY rank bump chart
  * Skill-profile radar charts (PTS / REB / AST / STL / BLK per game)
  * Shot-zone efficiency comparison (rim / mid / three)

Outputs standalone HTML files under ``results/`` that can be opened in a
browser or embedded in the site.

Usage:
    python -m scripts.rookie_visuals
    python -m scripts.rookie_visuals --top 6 --out results/rookie_viz.html
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Optional

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.season_tracker import DB_PATH, load_games, load_player_stats, load_shots
from src.timeline import RIM_OFFSET, build_timeline, classify_shot_zone

logger = logging.getLogger(__name__)

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# ── Palette ──────────────────────────────────────────────────────────────────
ROOKIE_COLORS = {
    "Darius Acuff Jr.": "#ef4444",
    "Yaxel Lendeborg": "#3b82f6",
    "Cameron Boozer": "#10b981",
    "Caleb Wilson": "#f59e0b",
    "AJ Dybantsa": "#8b5cf6",
    "Darryn Peterson": "#ec4899",
    "Brayden Burries": "#06b6c4",
    "Mikel Brown Jr.": "#84cc16",
    "Aday Mara": "#f97316",
    "Meleek Thomas": "#6366f1",
}


def _color_for(name: str) -> str:
    return ROOKIE_COLORS.get(name, "#6b7280")


# ── Shot chart ───────────────────────────────────────────────────────────────

def shot_chart(
    shots,
    player_name: str,
    team_abbr: str | None = None,
) -> go.Figure:
    """Half-court shot chart: made = filled circle, missed = red X."""
    df = shots[shots["player_name"] == player_name].copy()
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(text=f"No shots found for {player_name}", x=0.5, y=0.5,
                           showarrow=False)
        return fig

    if team_abbr and "team_abbr" in df.columns:
        df = df[df["team_abbr"] == team_abbr]

    made = df[df["made"] == 1]
    missed = df[df["made"] == 0]

    fig = go.Figure()

    if not made.empty:
        fig.add_trace(go.Scatter(
            x=made["court_x"], y=made["court_y"],
            mode="markers",
            name="Made",
            marker=dict(symbol="circle", size=8, color="#22c55e",
                        line=dict(width=1, color="#166534")),
            hovertemplate=(
                "Made<br>%{text}<br>Distance: %{customdata:.1f} ft<br>"
                "Type: %{hovertext}<extra></extra>"
            ),
            text=made.get("description", ""),
            hovertext=made.get("shot_type", ""),
            customdata=made.get("distance", 0),
        ))

    if not missed.empty:
        fig.add_trace(go.Scatter(
            x=missed["court_x"], y=missed["court_y"],
            mode="markers",
            name="Missed",
            marker=dict(symbol="x", size=10, color="#ef4444",
                        line=dict(width=2, color="#b91c1c")),
            hovertemplate=(
                "Missed<br>%{text}<br>Distance: %{customdata:.1f} ft<br>"
                "Type: %{hovertext}<extra></extra>"
            ),
            text=missed.get("description", ""),
            hovertext=missed.get("shot_type", ""),
            customdata=missed.get("distance", 0),
        ))

    # Half-court outline (feet, rim-centred x, baseline-origin y)
    court_x = [-25, 25, 25, -25, -25]
    court_y = [0, 0, 47, 47, 0]
    fig.add_trace(go.Scatter(
        x=court_x, y=court_y, mode="lines",
        line=dict(color="#374151", width=2), showlegend=False,
        hoverinfo="none",
    ))

    # Rim
    fig.add_shape(type="circle", x0=-0.9, y0=3.675, x1=0.9, y1=5.625,
                  line=dict(color="#374151", width=2))

    fig.update_xaxes(range=[-28, 28], showgrid=False, zeroline=False,
                     showticklabels=False, title_text="")
    fig.update_yaxes(range=[-3, 50], showgrid=False, zeroline=False,
                     showticklabels=False, title_text="",
                     scaleanchor="x", scaleratio=1)

    fig.update_layout(
        title=f"{player_name} ({team_abbr or ''}) — Shot Chart",
        width=600, height=520,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1),
        margin=dict(l=20, r=20, t=60, b=20),
    )
    return fig



# ── Bump chart ───────────────────────────────────────────────────────────────

def bump_chart(
    timeline_payload: dict,
    top_n: int = 6,
) -> go.Figure:
    """Weekly rank trajectory for the top-N rookies by final impact score."""
    weeks = timeline_payload["weeks"]
    labels = [w["label"] for w in weeks]

    # Determine top-N by final leaderboard
    final_leaderboard = timeline_payload["leaderboard"]
    top_names = [r["name"] for r in final_leaderboard[:top_n]]

    # Collect per-week rank for each top rookie
    series: dict[str, list] = {name: [] for name in top_names}
    for week in weeks:
        weekly_rows = week.get("rankings", week.get("featured", []))
        featured = {p["name"]: p["rank"] for p in weekly_rows}
        for name in top_names:
            series[name].append(featured.get(name))

    fig = go.Figure()
    for name in top_names:
        ys = series[name]
        xs = labels[: len(ys)]
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines+markers",
            name=name,
            line=dict(color=_color_for(name), width=3),
            marker=dict(size=8, color=_color_for(name)),
            connectgaps=False,
        ))

    fig.update_yaxes(autorange="reversed", title_text="ROTY Rank",
                     tickmode="linear", tick0=1, dtick=1,
                     range=[top_n + 0.5, 0.5])
    fig.update_xaxes(title_text="Week", tickangle=-45)
    fig.update_layout(
        title="Weekly Rookie of the Year Rank Trajectory",
        width=900, height=500,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1),
        margin=dict(l=60, r=20, t=80, b=80),
    )
    return fig


# ── Radar / skill profile ────────────────────────────────────────────────────

def radar_chart(
    stats_agg,
    names: list[str],
) -> go.Figure:
    """Radar chart comparing per-game rates across rookies."""
    metrics = ["points_per_game", "rebounds_per_game", "assists_per_game",
               "steals_per_game", "blocks_per_game"]
    metric_labels = ["PPG", "RPG", "APG", "SPG", "BPG"]
    cohort = stats_agg
    if "is_rookie" in cohort.columns:
        rookies = cohort[cohort["is_rookie"] == 1]
        if not rookies.empty:
            cohort = rookies
    percentile_frame = cohort[metrics].rank(method="average", pct=True).mul(100).fillna(0)

    fig = go.Figure()
    for name in names:
        matching = cohort[cohort["player_name"] == name]
        if matching.empty:
            continue
        index = matching.index[0]
        row = matching.iloc[0]
        raw_values = [float(row[metric]) for metric in metrics]
        values = percentile_frame.loc[index].tolist()
        fig.add_trace(go.Scatterpolar(
            r=values + [values[0]],
            theta=metric_labels + [metric_labels[0]],
            customdata=raw_values + [raw_values[0]],
            name=name,
            line=dict(color=_color_for(name), width=3),
            fill="toself",
            opacity=0.25,
            hovertemplate=(
                "%{theta}: %{customdata:.1f} per game"
                "<br>Rookie percentile: %{r:.0f}<extra>%{fullData.name}</extra>"
            ),
        ))

    fig.update_layout(
        title="Rookie Skill-Profile Percentiles",
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 100], tickvals=[0, 25, 50, 75, 100]),
            angularaxis=dict(direction="clockwise", rotation=90),
        ),
        width=700, height=650,
        paper_bgcolor="#ffffff",
        legend=dict(orientation="h", yanchor="bottom", y=-0.15,
                    xanchor="center", x=0.5),
        margin=dict(l=60, r=60, t=80, b=120),
    )
    return fig


# ── Zone efficiency ──────────────────────────────────────────────────────────

def zone_efficiency_chart(
    stats_agg,
    shots,
    names: list[str],
) -> go.Figure:
    """Grouped bar chart: FG% by zone (rim / mid / three) per rookie."""
    zones = []
    for name in names:
        player_shots = shots[shots["player_name"] == name].copy()
        if player_shots.empty:
            continue
        player_shots["distance"] = (
            player_shots["court_x"].pow(2)
            + (player_shots["court_y"] - RIM_OFFSET).pow(2)
        ).pow(0.5).round(2)
        player_shots["zone"] = [
            classify_shot_zone(is_three, distance)
            for is_three, distance in zip(player_shots["is_three"], player_shots["distance"])
        ]

        for zone, key in {"Rim": "rim", "Mid": "mid", "Three": "three"}.items():
            z = player_shots[player_shots["zone"] == key]
            made = int(z["made"].sum()) if not z.empty else 0
            att = len(z)
            pct = made / att if att else 0.0
            zones.append({"rookie": name, "zone": zone, "pct": pct,
                          "attempts": att})

    fig = go.Figure()
    for zone in ["Rim", "Mid", "Three"]:
        zz = [z for z in zones if z["zone"] == zone]
        fig.add_trace(go.Bar(
            name=zone,
            x=[z["rookie"] for z in zz],
            y=[z["pct"] * 100 for z in zz],
            text=[f"{z['pct']*100:.1f}% ({z['attempts']})" for z in zz],
            textposition="outside",
            textfont=dict(size=10),
        ))

    fig.update_layout(
        barmode="group",
        title="Rookie Shooting Efficiency by Zone (FG%)",
        xaxis_title="Rookie",
        yaxis_title="FG%",
        yaxis=dict(ticksuffix="%", range=[0, 70]),
        width=900, height=500,
        plot_bgcolor="#ffffff",
        paper_bgcolor="#ffffff",
        legend=dict(orientation="h", yanchor="bottom", y=1.02,
                    xanchor="right", x=1),
        margin=dict(l=60, r=20, t=80, b=80),
    )
    return fig


# ── Main ─────────────────────────────────────────────────────────────────────


def build_all(
    top_n: int = 6,
    out_dir: str | Path = RESULTS_DIR,
) -> dict[str, Path]:
    """Build all figures and save as HTML. Returns {name: path}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    games = load_games(DB_PATH)
    stats = load_player_stats(DB_PATH)
    shots = load_shots(DB_PATH)

    # Timeline payload gives weekly ranks + final leaderboard
    payload = build_timeline(games, stats, shots)

    # Aggregated season stats for radar + zone charts
    from src.timeline import aggregate_stats, rank_players
    agg = aggregate_stats(stats)
    leaderboard = rank_players(agg, rookies_only=True, min_games=1)
    top_names = leaderboard["player_name"].head(top_n).tolist()

    logger.info("Building visualizations for top %d rookies: %s", top_n, top_names)

    results: dict[str, Path] = {}

    # 1. Shot charts for each top rookie
    for name in top_names:
        row = leaderboard[leaderboard["player_name"] == name].iloc[0]
        fig = shot_chart(shots, name, row["team_abbr"])
        path = out_dir / f"shot_chart_{name.replace(' ', '_')}.html"
        fig.write_html(path)
        results[f"shot_chart_{name}"] = path
        logger.info("Wrote %s", path)

    # 2. Bump chart
    fig = bump_chart(payload, top_n=top_n)
    path = out_dir / "rookie_bump_chart.html"
    fig.write_html(path)
    results["bump_chart"] = path
    logger.info("Wrote %s", path)

    # 3. Radar chart
    rookie_agg = agg[agg["is_rookie"] == 1]
    fig = radar_chart(rookie_agg, top_names)
    path = out_dir / "rookie_radar.html"
    fig.write_html(path)
    results["radar"] = path
    logger.info("Wrote %s", path)

    # 4. Zone efficiency
    fig = zone_efficiency_chart(agg, shots, top_names)
    path = out_dir / "rookie_zone_efficiency.html"
    fig.write_html(path)
    results["zone_efficiency"] = path
    logger.info("Wrote %s", path)

    return results


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Build rookie visualization HTML files.")
    parser.add_argument("--top", type=int, default=6, help="Number of top rookies to feature.")
    parser.add_argument("--out", default=str(RESULTS_DIR), help="Output directory for HTML files.")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    build_all(top_n=args.top, out_dir=args.out)
    print(f"\nVisualizations written to {args.out}")


if __name__ == "__main__":
    main()