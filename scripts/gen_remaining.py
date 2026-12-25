"""Generate remaining visualizations: radar chart and zone efficiency."""
from src.season_tracker import load_games, load_player_stats, load_shots
from src.timeline import aggregate_stats, rank_players
from scripts.rookie_visuals import radar_chart, zone_efficiency_chart
from pathlib import Path

games = load_games()
stats = load_player_stats()
shots = load_shots()
agg = aggregate_stats(stats)
lb = rank_players(agg, rookies_only=True, min_games=1)
top = lb["player_name"].head(6).tolist()

fig = radar_chart(agg, top)
fig.write_html("results/rookie_radar.html")
print("radar done")

fig2 = zone_efficiency_chart(agg, shots, top)
fig2.write_html("results/rookie_zone_efficiency.html")
print("zone done")
