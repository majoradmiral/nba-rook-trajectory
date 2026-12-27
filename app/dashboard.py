"""Streamlit dashboard — NBA Rookie Trajectory Explorer.

Run with:
    streamlit run app/dashboard.py
"""

import json
import logging
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import PROCESSED_DIR, RAW_DIR, ROOT
from src.features.draft_2026 import load_draft_2026
from src.analysis.over_under import classify_over_under, get_overlooked_players, get_overvalued_players
from src.analysis.play_style import compute_play_style, get_style_summary
from src.analysis.efficiency import classify_defensive_impact, defensive_rating
from src.analysis.team_comparison import team_comparison
from src.analysis.year_comparison import build_class_summary, build_delta_comparison

# Player photos (NBA headshot CDN for real players, SVG initials avatar otherwise)
from player_photos import AVATAR_CSS, player_photo_url, player_avatar_tag  # noqa: E402

logger = logging.getLogger(__name__)

st.set_page_config(page_title="NBA Rookie Trajectory", layout="wide")
st.markdown(AVATAR_CSS, unsafe_allow_html=True)

# ── Helpers ──────────────────────────────────────────────────────────────────

@st.cache_data
def load_inference() -> pd.DataFrame:
    path = PROCESSED_DIR / "inference_2025_rookies.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return pd.DataFrame()


@st.cache_data
def load_inference_2026() -> pd.DataFrame:
    path = PROCESSED_DIR / "inference_2026_draft.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return pd.DataFrame()


@st.cache_data
def load_training() -> pd.DataFrame:
    path = PROCESSED_DIR / "training_data.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return pd.DataFrame()


@st.cache_data
def load_metrics() -> dict:
    path = ROOT / "results" / "metrics.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return {}


def load_model(name: str):
    try:
        import joblib
        return joblib.load(ROOT / "models" / f"{name}.pkl")
    except Exception:
        return None


# ── Pages ─────────────────────────────────────────────────────────────────────

def page_overview():
    st.header("Project Overview")
    st.markdown("""
    **Goal:** Predict second-year NBA rookie trajectory (efficiency jump, minutes jump, tier classification)
    using rookie-year stats combined with Summer League performance.

    **Tasks:**
    - Regression: `delta_mpg`, `delta_ppg`, `delta_per`
    - Classification: `tier` ∈ {breakout, bust, neutral}
    """)

    train_df = load_training()
    if not train_df.empty:
        c1, c2, c3 = st.columns(3)
        c1.metric("Training rows", len(train_df))
        seasons = train_df.get("rookie_season", pd.Series(dtype=int))
        c2.metric("Seasons", int(seasons.nunique()) if not seasons.empty else 0)
        tiers = train_df.get("tier", pd.Series())
        breakout_rate = float((tiers == "breakout").mean()) if not tiers.empty else 0.0
        c3.metric("Breakout rate", f"{breakout_rate:.1%}")


def page_predictions():
    st.header("2025 Rookie Predictions")
    infer = load_inference()
    if infer.empty:
        st.warning("No inference data found. Run `python -m src.update_sl` first.")
        return

    clf = load_model("clf_tier")
    reg_mpg = load_model("reg_delta_mpg")
    reg_ppg = load_model("reg_delta_ppg")

    feature_cols = [
        "rookie_gp", "rookie_mpg", "rookie_fg_pct", "rookie_3p_pct",
        "rookie_ft_pct", "rookie_rpg", "rookie_apg", "rookie_spg",
        "rookie_bpg", "rookie_tpg", "rookie_ppg", "rookie_per",
        "rookie_age", "rookie_team_win_pct",
        "draft_round", "draft_pick", "is_first_round", "is_lottery",
    ]
    available = [c for c in feature_cols if c in infer.columns]
    X = infer[available].fillna(0)

    id_col = "player_id" if "player_id" in infer.columns else None
    name_col = "player_name" if "player_name" in infer.columns else "player"
    results = infer[[c for c in [id_col, name_col] if c]].copy()
    if id_col and name_col:
        results["photo"] = [
            player_photo_url(pid, name) for pid, name in zip(results[id_col], results[name_col])
        ]
        results = results.rename(columns={name_col: "player_name"})
        if id_col != "player_id":
            results = results.rename(columns={id_col: "player_id"})
    else:
        results["photo"] = None
        if name_col and name_col != "player_name":
            results = results.rename(columns={name_col: "player_name"})
    if clf:
        results["predicted_tier"] = clf.predict(X)
    if reg_mpg is not None:
        results["pred_delta_mpg"] = reg_mpg.predict(X)
    if reg_ppg is not None:
        results["pred_delta_ppg"] = reg_ppg.predict(X)

    display_cols = ["photo", "player_name", "predicted_tier", "pred_delta_mpg", "pred_delta_ppg"]
    display_cols = [c for c in display_cols if c in results.columns]
    st.dataframe(
        results[display_cols],
        use_container_width=True,
        column_config={
            "photo": st.column_config.ImageColumn("Photo", width="small"),
            "player_name": "Player",
        },
        hide_index=True,
    )
    st.download_button("Download predictions CSV", results.to_csv(index=False), "predictions_2025.csv")


def page_metrics():
    st.header("Model Performance")
    metrics = load_metrics()
    if not metrics:
        st.warning("No metrics found. Run `python train_eval.py` first.")
        return

    reg = metrics.get("regression", {})
    if reg:
        st.subheader("Regression")
        reg_df = pd.DataFrame(reg).T
        st.dataframe(reg_df, use_container_width=True)

    clf_metrics = metrics.get("classification", {})
    if clf_metrics:
        st.subheader("Classification (tier)")
        acc = clf_metrics.get("accuracy")
        f1 = clf_metrics.get("f1_weighted")
        c1, c2 = st.columns(2)
        c1.metric("Accuracy", f"{acc:.4f}" if acc is not None else "N/A")
        c2.metric("F1 (weighted)", f"{f1:.4f}" if f1 is not None else "N/A")


def page_explorer():
    st.header("Training Data Explorer")
    df = load_training()
    if df.empty:
        st.warning("No training data found.")
        return

    numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()
    col_x = st.selectbox("X axis", numeric_cols, index=numeric_cols.index("rookie_ppg") if "rookie_ppg" in numeric_cols else 0)
    col_y = st.selectbox("Y axis", numeric_cols, index=numeric_cols.index("delta_ppg") if "delta_ppg" in numeric_cols else 1)
    color_col = st.selectbox("Color by", ["tier", "rookie_season", "dataset"], index=0)

    fig = px.scatter(df, x=col_x, y=col_y, color=color_col, hover_data=["player_name"])
    st.plotly_chart(fig, use_container_width=True)

    # Compact photo roster of the top players in the training set
    st.subheader("Player photos — top of the training set")
    name_col = "player_name_y" if "player_name_y" in df.columns else ("player_name" if "player_name" in df.columns else None)
    if "player_id" in df.columns and name_col:
        roster = df.dropna(subset=[name_col]).copy()
        roster[name_col] = roster[name_col].astype(str)
        roster = roster.drop_duplicates(name_col).head(12)
        roster["photo"] = [
            player_photo_url(pid, name) for pid, name in zip(roster["player_id"], roster[name_col])
        ]
        show_cols = ["photo", name_col] + [c for c in ["rookie_ppg", "rookie_rpg", "rookie_apg", "tier"] if c in roster.columns]
        roster = roster.rename(columns={name_col: "player_name"})
        show_cols = ["photo", "player_name"] + [c for c in show_cols[2:]]
        st.dataframe(
            roster[show_cols],
            use_container_width=True,
            column_config={"photo": st.column_config.ImageColumn("Photo", width="small")},
            hide_index=True,
        )


def page_draft_2026():
    st.header("2026 Draft Class — Best Overall")
    try:
        draft_df = load_draft_2026()
    except Exception as exc:
        st.error(f"Could not load draft_2026.parquet: {exc}")
        return

    if draft_df.empty:
        st.warning("No 2026 draft data found.")
        return

    st.subheader("Full First Round")
    display_cols = [
        "overall_pick", "player", "team", "college", "position",
        "rookie_ppg", "rookie_rpg", "rookie_apg",
        "rookie_fg_pct", "rookie_3p_pct", "rookie_ft_pct",
    ]
    st.dataframe(draft_df[display_cols], use_container_width=True)

    st.subheader("Top Scoring Prospects")
    top_pts = draft_df.nlargest(10, "rookie_ppg")[
        ["overall_pick", "player", "team", "rookie_ppg", "rookie_rpg", "rookie_apg"]
    ]
    fig_pts = px.bar(top_pts, x="player", y="rookie_ppg", color="team", title="PPG (pre-draft)")
    st.plotly_chart(fig_pts, use_container_width=True)


def page_over_under():
    st.header("Over / Under Performers — 2026 Draft Class")
    try:
        draft_df = load_draft_2026()
    except Exception as exc:
        st.error(f"Could not load draft_2026.parquet: {exc}")
        return

    if draft_df.empty:
        st.warning("No 2026 draft data found.")
        return

    labeled = classify_over_under(draft_df)

    st.subheader("Value Map (pick vs performance score)")
    fig = px.scatter(
        labeled, x="overall_pick", y="performance_score",
        color="value_label", hover_data=["player", "team", "rookie_ppg"],
        color_discrete_map={"undervalued": "#2ecc71", "overvalued": "#e74c3c", "neutral": "#95a5a6"},
    )
    fig.add_hline(y=0, line_dash="dash")
    st.plotly_chart(fig, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Undervalued Gems")
        overlooked = get_overlooked_players(labeled)
        if not overlooked.empty:
            st.dataframe(overlooked[["overall_pick", "player", "team", "rookie_ppg", "performance_score"]], use_container_width=True)
        else:
            st.info("No undervalued players found.")

    with col2:
        st.subheader("Overvalued Busts")
        overvalued = get_overvalued_players(labeled)
        if not overvalued.empty:
            st.dataframe(overvalued[["overall_pick", "player", "team", "rookie_ppg", "performance_score"]], use_container_width=True)
        else:
            st.info("No overvalued players found.")


def page_play_style():
    st.header("Play Style Analysis — 2026 Draft Class")
    try:
        draft_df = load_draft_2026()
    except Exception as exc:
        st.error(f"Could not load draft_2026.parquet: {exc}")
        return

    if draft_df.empty:
        st.warning("No 2026 draft data found.")
        return

    styled = compute_play_style(draft_df)

    st.subheader("Play-style metrics (box-score proxies)")
    st.caption(
        "These are exploratory proxies, not tracking-based or standard advanced metrics. "
        "Usage estimate includes draft pick, PPG, and APG; 3P tendency is actually 3P%; "
        "the interior-scoring proxy is FG% minus 3P%; assist share is APG / (APG + TPG)."
    )
    style_cols = [
        "overall_pick", "player", "team", "position",
        "usage_rate", "three_point_tendency", "rim_rate_proxy",
        "assist_ratio", "defensive_activity", "efficiency_index",
    ]
    style_table = styled[style_cols].sort_values(
        "efficiency_index", ascending=False
    ).rename(
        columns={
            "usage_rate": "Usage estimate*",
            "three_point_tendency": "3P% (accuracy)",
            "rim_rate_proxy": "Interior scoring proxy*",
            "assist_ratio": "Assist share proxy*",
            "defensive_activity": "STL + BLK per game",
            "efficiency_index": "Weighted impact score*",
        }
    )
    st.dataframe(style_table, use_container_width=True)

    st.subheader("Usage estimate vs weighted impact")
    fig = px.scatter(
        styled, x="usage_rate", y="efficiency_index",
        size="rookie_ppg", color="position",
        hover_data=["player", "team", "rookie_ppg"],
        labels={
            "usage_rate": "Usage estimate (proxy)",
            "efficiency_index": "Weighted impact score (custom)",
        },
    )
    st.plotly_chart(fig, use_container_width=True)


def page_defensive():
    st.header("Defensive Box-Score Proxy — 2026 Draft Class")
    st.caption(
        "Exploratory heuristic based on steals, blocks, defensive rebounds, fouls, and plus/minus; "
        "it is not a calibrated defensive rating and does not measure positioning or matchup difficulty."
    )
    try:
        draft_df = load_draft_2026()
    except Exception as exc:
        st.error(f"Could not load draft_2026.parquet: {exc}")
        return

    if draft_df.empty:
        st.warning("No 2026 draft data found.")
        return

    styled = compute_play_style(draft_df)

    # Defensive rating distribution
    st.subheader("Custom defensive proxy by player")
    fig = px.bar(
        styled.sort_values("defensive_rating", ascending=False),
        x="player",
        y="defensive_rating",
        color="defensive_impact",
        color_discrete_map={
            "Defensive Asset": "#2ecc71",
            "Neutral": "#95a5a6",
            "Defensive Liability": "#e74c3c",
        },
        hover_data=["team", "position", "defensive_activity", "rookie_ppg"],
        title="Custom box-score proxy: 2×STL + 2×BLK + 0.5×DREB − 0.5×PF + 0.1×+/-",
    )
    fig.update_xaxes(tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)

    # Defensive activity vs foul rate scatter
    st.subheader("Defensive Activity vs. Foul Rate")
    styled["foul_rate"] = styled.get("rookie_pf", pd.Series(0.0, index=styled.index)).fillna(0)
    fig2 = px.scatter(
        styled,
        x="defensive_activity",
        y="foul_rate",
        color="defensive_impact",
        size="rookie_ppg",
        color_discrete_map={
            "Defensive Asset": "#2ecc71",
            "Neutral": "#95a5a6",
            "Defensive Liability": "#e74c3c",
        },
        hover_data=["player", "team", "position", "defensive_rating", "rookie_spg", "rookie_bpg"],
        title="Steals+Blocks per Game vs. Personal Fouls per Game",
        labels={
            "defensive_activity": "Defensive Activity (STL + BLK per game)",
            "foul_rate": "Personal Fouls per Game",
        },
    )
    fig2.add_hline(y=2.0, line_dash="dash", line_color="#e74c3c", annotation_text="High foul threshold")
    fig2.add_vline(x=1.5, line_dash="dash", line_color="#2ecc71", annotation_text="Strong defensive activity")
    st.plotly_chart(fig2, use_container_width=True)

    # Summary table
    st.subheader("Defensive Breakdown")
    display_cols = [
        "overall_pick", "player", "team", "position",
        "rookie_spg", "rookie_bpg", "defensive_activity",
        "defensive_rating", "defensive_impact",
    ]
    available = [c for c in display_cols if c in styled.columns]
    st.dataframe(
        styled[available].sort_values("defensive_rating", ascending=False),
        use_container_width=True,
    )

    # Classification counts
    col1, col2, col3 = st.columns(3)
    impact_counts = styled["defensive_impact"].value_counts()
    col1.metric(
        "Defensive Assets",
        int(impact_counts.get("Defensive Asset", 0)),
        delta=None,
    )
    col2.metric(
        "Neutral",
        int(impact_counts.get("Neutral", 0)),
        delta=None,
    )
    col3.metric(
        "Defensive Liabilities",
        int(impact_counts.get("Defensive Liability", 0)),
        delta=None,
    )


def page_teams():
    st.header("Team Comparison — 2026 Draft Capital")
    try:
        draft_df = load_draft_2026()
    except Exception as exc:
        st.error(f"Could not load draft_2026.parquet: {exc}")
        return

    if draft_df.empty:
        st.warning("No 2026 draft data found.")
        return

    teams = team_comparison(draft_df)
    st.dataframe(teams, use_container_width=True)

    st.subheader("Draft Capital by Team")
    fig = px.bar(teams, x="team", y="draft_capital", color="num_picks", title="Draft Capital (sum of 1/pick)")
    st.plotly_chart(fig, use_container_width=True)


# ── Team locations (city / arena approx.) for the rookie map ───────────────
TEAM_LOCATIONS = {
    "ATL": ("Atlanta", 33.7557, -84.3901),
    "BKN": ("Brooklyn", 40.6826, -73.9754),
    "BOS": ("Boston", 42.3661, -71.0623),
    "CHA": ("Charlotte", 35.2256, -80.8431),
    "CHI": ("Chicago", 41.8781, -87.6298),
    "CLE": ("Cleveland", 41.4995, -81.6944),
    "DAL": ("Dallas", 32.7767, -96.7970),
    "DEN": ("Denver", 39.7456, -104.9939),
    "DET": ("Detroit", 42.3314, -83.0458),
    "GS": ("San Francisco", 37.7749, -122.4194),
    "HOU": ("Houston", 29.7604, -95.3698),
    "IND": ("Indianapolis", 39.7684, -86.1581),
    "LAC": ("Los Angeles", 34.0522, -118.2437),
    "LAL": ("Los Angeles", 34.0522, -118.2437),
    "MEM": ("Memphis", 35.1495, -90.0490),
    "MIA": ("Miami", 25.7617, -80.1918),
    "MIL": ("Milwaukee", 43.0389, -87.9065),
    "MIN": ("Minneapolis", 44.9778, -93.2650),
    "NO": ("New Orleans", 29.9511, -90.0715),
    "NY": ("New York", 40.7128, -74.0060),
    "OKC": ("Oklahoma City", 35.4676, -97.5164),
    "ORL": ("Orlando", 28.5383, -81.3792),
    "PHI": ("Philadelphia", 39.9526, -75.1652),
    "PHX": ("Phoenix", 33.4484, -112.0740),
    "POR": ("Portland", 45.5152, -122.6784),
    "SA": ("San Antonio", 29.4241, -98.4936),
    "SAC": ("Sacramento", 38.5816, -121.4944),
    "TOR": ("Toronto", 43.6532, -79.3832),
    "UTAH": ("Salt Lake City", 40.7608, -111.8910),
    "WSH": ("Washington", 38.9072, -77.0369),
}


def _rookie_impact_expr() -> str:
    return "points + 1.2 * rebounds + 1.5 * assists + 2 * steals + 2 * blocks - turnovers"


def page_team_map():
    st.header("Rookie Impact — NBA Team Map")
    st.caption(
        "Where this season's rookies are producing, by team. Bubble size = rookie minutes played; "
        "colour = per-game impact (PTS + 1.2×REB + 1.5×AST + 2×STL + 2×BLK − TOV)."
    )
    db_path = PROCESSED_DIR / "nba_season.db"
    if not db_path.exists():
        st.warning("No season database found. Run `python -m src.season_tracker` first.")
        return
    con = sqlite3.connect(db_path)
    try:
        impact_expr = _rookie_impact_expr()
        team_df = pd.read_sql_query(
            f"""
            SELECT team_abbr,
                   SUM(minutes) AS minutes,
                   COUNT(*) AS games,
                   AVG({impact_expr}) AS impact_per_game,
                   SUM({impact_expr}) AS impact_total
            FROM season_player_stats
            WHERE is_rookie = 1
            GROUP BY team_abbr
            """,
            con,
        )
        top_df = pd.read_sql_query(
            f"""
            SELECT team_abbr, player_name AS top_rookie,
                   ({impact_expr}) AS impact
            FROM season_player_stats
            WHERE is_rookie = 1
            """,
            con,
        ).sort_values("impact", ascending=False).drop_duplicates("team_abbr")[["team_abbr", "top_rookie"]]
    finally:
        con.close()

    if team_df.empty:
        st.warning("No rookie data in the season database yet.")
        return

    mdf = team_df.merge(top_df, on="team_abbr", how="left")
    mdf = mdf[mdf["team_abbr"].isin(TEAM_LOCATIONS)].copy()
    mdf["city"] = mdf["team_abbr"].map(lambda a: TEAM_LOCATIONS[a][0])
    mdf["lat"] = mdf["team_abbr"].map(lambda a: TEAM_LOCATIONS[a][1])
    mdf["lon"] = mdf["team_abbr"].map(lambda a: TEAM_LOCATIONS[a][2])
    mdf["size"] = np.sqrt(mdf["minutes"].clip(lower=0))

    fig = go.Figure(go.Scattergeo(
        lon=mdf["lon"],
        lat=mdf["lat"],
        text=mdf["team_abbr"],
        customdata=np.stack(
            [
                mdf["top_rookie"].fillna("—"),
                mdf["games"].fillna(0),
                mdf["minutes"].fillna(0),
                mdf["impact_per_game"].fillna(0),
            ],
            axis=-1,
        ),
        marker=dict(
            size=mdf["size"],
            sizemode="area",
            sizeref=2.0 * mdf["size"].max() / (24 ** 2) if mdf["size"].max() > 0 else 1.0,
            sizemin=4,
            color=mdf["impact_per_game"],
            colorscale="Viridis",
            showscale=True,
            colorbar=dict(title="Impact / game"),
            line=dict(width=1, color="white"),
        ),
        hovertemplate=(
            "<b>%{text}</b><br>"
            "Top rookie: %{customdata[0]}<br>"
            "Rookie games: %{customdata[1]:.0f}<br>"
            "Rookie minutes: %{customdata[2]:.0f}<br>"
            "Impact / game: %{customdata[3]:.2f}<extra></extra>"
        ),
    ))
    fig.update_geos(
        scope="usa", projection_type="albers usa", showland=True, landcolor="#f4f6f8",
        showcountries=True, countrycolor="#dbe3ea", showlakes=True, lakecolor="#ffffff",
    )
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), hovermode="closest", height=560)
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Rookie production by team")
    show = mdf.sort_values("impact_total", ascending=False)[
        ["team_abbr", "city", "top_rookie", "games", "minutes", "impact_per_game", "impact_total"]
    ].rename(
        columns={
            "team_abbr": "Team", "city": "City", "top_rookie": "Top rookie",
            "games": "Rookie games", "minutes": "Rookie minutes",
            "impact_per_game": "Impact/game", "impact_total": "Total impact",
        }
    )
    st.dataframe(show, use_container_width=True, hide_index=True)


def page_shot_chart():
    st.header("Rookie Shot Chart")
    st.caption(
        "Every located rookie shot attempt this season on a half-court fixture. Green = made, red = missed. "
        "Hover a shot for details."
    )
    db_path = PROCESSED_DIR / "nba_season.db"
    if not db_path.exists():
        st.warning("No season database found. Run `python -m src.season_tracker` first.")
        return
    con = sqlite3.connect(db_path)
    try:
        shots = pd.read_sql_query(
            """
            SELECT s.player_name, s.team_abbr, s.court_x, s.court_y, s.made, s.distance,
                   s.shot_type, s.description, s.game_date, s.clock
            FROM season_shots s
            JOIN season_player_stats p ON s.player_id = p.player_id AND s.game_id = p.game_id
            WHERE p.is_rookie = 1
            """,
            con,
        )
    finally:
        con.close()
    if shots.empty:
        st.warning("No shot data in the season database yet.")
        return

    shots["result"] = shots["made"].map({1: "Made", 0: "Missed"})

    c1, c2, c3 = st.columns(3)
    teams = sorted(shots["team_abbr"].dropna().unique().tolist())
    team_sel = c1.multiselect("Team", teams, default=[])
    players = sorted(shots["player_name"].dropna().unique().tolist())
    top_players = shots.groupby("player_name").size().sort_values(ascending=False).head(6).index.tolist()
    player_sel = c2.multiselect("Player", players, default=top_players)
    result_sel = c3.radio("Result", ["All", "Made", "Missed"], horizontal=True, index=0)

    df = shots.copy()
    if team_sel:
        df = df[df["team_abbr"].isin(team_sel)]
    if player_sel:
        df = df[df["player_name"].isin(player_sel)]
    if result_sel != "All":
        df = df[df["result"] == result_sel]

    st.caption(f"{len(df):,} shot attempts")

    fig = go.Figure()
    color_map = {"Made": "#2ecc71", "Missed": "#e74c3c"}
    for result, grp in df.groupby("result"):
        fig.add_trace(go.Scatter(
            x=grp["court_x"], y=grp["court_y"], mode="markers", name=result,
            marker=dict(
                color=color_map[result], size=6, opacity=0.8,
                line=dict(width=0.4, color="white"),
            ),
            hovertemplate=(
                "<b>%{customdata[0]}</b> (%{customdata[1]}) · %{customdata[2]}<br>"
                "Distance: %{customdata[3]:.1f} ft · %{customdata[4]}<br>"
                "%{customdata[5]} %{customdata[6]}<extra></extra>"
            ),
            customdata=np.stack(
                [
                    grp["player_name"].fillna(""),
                    grp["team_abbr"].fillna(""),
                    grp["result"].fillna(""),
                    grp["distance"].fillna(0),
                    grp["shot_type"].fillna(""),
                    grp["game_date"].fillna(""),
                    grp["description"].fillna(""),
                ],
                axis=-1,
            ),
        ))

    # Half-court fixture (basket at bottom, y measured from baseline; rim 1.575 ft inside baseline)
    fig.add_shape(type="rect", x0=-25, y0=0, x1=25, y1=47, line=dict(color="#2b2b2b", width=2))
    fig.add_shape(type="circle", x0=-0.75, y0=0.825, x1=0.75, y1=2.325,
                  line=dict(color="#2b2b2b", width=2))  # hoop (rim at y = 1.575)
    fig.add_shape(type="line", x0=-3, y0=4, x1=3, y1=4, line=dict(color="#000000", width=4))  # backboard
    fig.add_shape(type="rect", x0=-8, y0=1.575, x1=8, y1=15.575, line=dict(color="#2b2b2b", width=1.5))  # paint
    fig.add_shape(type="line", x0=-6, y0=16.575, x1=6, y1=16.575, line=dict(color="#2b2b2b", width=1.5))  # FT line
    arc_side = np.sqrt(23.75 ** 2 - 22 ** 2)
    fig.add_shape(type="line", x0=-22, y0=1.575, x1=-22, y1=1.575 + arc_side,
                  line=dict(color="#2b2b2b", width=1.5))
    fig.add_shape(type="line", x0=22, y0=1.575, x1=22, y1=1.575 + arc_side,
                  line=dict(color="#2b2b2b", width=1.5))
    t = np.linspace(0, np.pi, 140)
    fig.add_trace(go.Scatter(
        x=23.75 * np.cos(t), y=1.575 + 23.75 * np.sin(t), mode="lines",
        line=dict(color="#2b2b2b", width=1.5), showlegend=False, hoverinfo="skip",
    ))

    fig.update_xaxes(range=[-28, 28], showgrid=False, zeroline=False, showticklabels=False, title=None)
    fig.update_yaxes(range=[-6, 50], showgrid=False, zeroline=False, showticklabels=False, title=None,
                     scaleanchor="x", scaleratio=1)
    fig.update_layout(
        showlegend=True,
        legend=dict(title="Result", orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=10, r=10, t=10, b=10), height=640, plot_bgcolor="#ffffff",
    )
    st.plotly_chart(fig, use_container_width=True)


page = st.sidebar.radio("Navigate", [
    "Overview",
    "Predictions 2025",
    "Metrics",
    "Explorer",
    "Draft 2026",
    "Over/Under Performers",
    "Play Style",
    "Defensive Ability",
    "Team Comparison",
    "Rookie Shot Chart",
    "Rookie Impact Map",
    "Rookie Trajectory",
])
if page == "Overview":
    page_overview()
elif page == "Predictions 2025":
    page_predictions()
elif page == "Metrics":
    page_metrics()
elif page == "Explorer":
    page_explorer()
elif page == "Draft 2026":
    page_draft_2026()
elif page == "Over/Under Performers":
    page_over_under()
elif page == "Play Style":
    page_play_style()
elif page == "Defensive Ability":
    page_defensive()
elif page == "Team Comparison":
    page_teams()
elif page == "Rookie Shot Chart":
    page_shot_chart()
elif page == "Rookie Impact Map":
    page_team_map()
elif page == "Rookie Trajectory":
    page_trajectory()


def page_trajectory():
    st.header("Rookie Trajectory — Year-over-Year Jump")
    st.caption(
        "Rookie-season PPG vs. the jump to year two (delta PPG), for draft classes with sophomore data. "
        "Upper-right = breakout; lower-right = bust."
    )
    try:
        rookie = pd.read_parquet(RAW_DIR / "rookie_stats.parquet")
        soph = pd.read_parquet(RAW_DIR / "sophomore_stats.parquet")
    except Exception as exc:
        st.error(f"Could not load class data: {exc}")
        return

    r = rookie[["PLAYER_ID", "PLAYER", "TEAM", "season", "GP", "MIN", "PTS", "REB", "AST"]].copy()
    r = r.rename(columns={"season": "rookie_season", "PLAYER": "player", "TEAM": "team",
                          "PTS": "pts", "REB": "reb", "AST": "ast", "MIN": "min_total"})
    s = soph[["PLAYER_ID", "GP", "MIN", "PTS"]].copy()
    s = s.rename(columns={"GP": "soph_gp", "MIN": "soph_min_total", "PTS": "soph_pts"})
    m = r.merge(s, on="PLAYER_ID", how="inner")
    m = m.copy()
    m["rookie_ppg"] = m["pts"] / m["GP"].replace(0, np.nan)
    m["soph_ppg"] = m["soph_pts"] / m["soph_gp"].replace(0, np.nan)
    m["delta_ppg"] = m["soph_ppg"] - m["rookie_ppg"]
    m["rookie_mpg"] = m["min_total"] / m["GP"].replace(0, np.nan)
    m["soph_mpg"] = m["soph_min_total"] / m["soph_gp"].replace(0, np.nan)
    m["delta_mpg"] = m["soph_mpg"] - m["rookie_mpg"]

    def _tier(d):
        return "Breakout" if d >= 3.0 else ("Bust" if d <= -3.0 else "Neutral")

    m["tier"] = m["delta_ppg"].map(_tier)
    if m.empty:
        st.warning("No matched rookie/sophomore seasons found.")
        return

    c1, c2 = st.columns([2, 1])
    with c1:
        fig = px.scatter(
            m, x="rookie_ppg", y="delta_ppg", color="tier", size="GP",
            hover_data=["player", "team", "rookie_season", "rookie_ppg", "soph_ppg", "delta_ppg"],
            color_discrete_map={"Breakout": "#2ecc71", "Neutral": "#95a5a6", "Bust": "#e74c3c"},
            title="Rookie PPG vs. Sophomore Jump (delta PPG)",
        )
        fig.add_hline(y=0, line_dash="dash", line_color="#6b7280")
        fig.add_vline(x=m["rookie_ppg"].median(), line_dash="dot", line_color="#6b7280",
                      annotation_text="median rookie PPG", annotation_position="top right")
        fig.update_xaxes(title="Rookie-season PPG")
        fig.update_yaxes(title="Sophomore delta PPG")
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        st.subheader("Biggest breakouts")
        bo = m.sort_values("delta_ppg", ascending=False).head(6)
        st.dataframe(
            bo[["player", "team", "rookie_season", "rookie_ppg", "soph_ppg", "delta_ppg"]]
            .rename(columns={"player": "Player", "team": "Team", "rookie_season": "Draft year",
                             "rookie_ppg": "Rookie PPG", "soph_ppg": "Sophomore PPG", "delta_ppg": "Δ PPG"}),
            use_container_width=True, hide_index=True,
        )
        st.subheader("Biggest declines")
        bu = m.sort_values("delta_ppg").head(6)
        st.dataframe(
            bu[["player", "team", "rookie_season", "rookie_ppg", "soph_ppg", "delta_ppg"]]
            .rename(columns={"player": "Player", "team": "Team", "rookie_season": "Draft year",
                             "rookie_ppg": "Rookie PPG", "soph_ppg": "Sophomore PPG", "delta_ppg": "Δ PPG"}),
            use_container_width=True, hide_index=True,
        )

    st.subheader("Rookie class average PPG over time")
    try:
        summary = build_class_summary()
        if not summary.empty:
            fig2 = px.line(
                summary.sort_values("season"), x="season", y="avg_ppg",
                markers=True, title="Average rookie PPG by draft class",
                hover_data=["class_size", "top_scorer", "top_ppg"],
            )
            fig2.update_xaxes(title="Draft class (season)")
            fig2.update_yaxes(title="Average rookie PPG")
            st.plotly_chart(fig2, use_container_width=True)
    except Exception as exc:
        st.warning(f"Could not build class trend: {exc}")

