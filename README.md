# nba-rook-trajectory

NBA rookie performance tracking, weekly shot charts, and an unofficial 2026-27 Rookie of the Year race.

## Rookie of the Year Race (Unofficial)

An unofficial, stats-based Rookie of the Year watchlist — not an award ballot
or prediction of actual votes. Candidates are ranked by the transparent
per-game impact score (`PTS + 1.2×REB + 1.5×AST + 2×STL + 2×BLK − TOV`).
Traditional box-score production, steals, blocks, shooting percentages, and
box-score efficiency (`PTS + REB + AST + STL + BLK − missed FG − missed FT −
TOV`) are shown to make the race easier to compare; efficiency is a separate
signal, not added to impact. The table uses regular-season and playoff games
as soon as they exist, falling back to preseason before opening night. Weekly
shot charts spotlight the same rookie class.
Auto-refreshed on every `python -m src.timeline` run — no manual editing.

<!-- TOP_PERFORMERS:START -->
_Updated 2027-01-01 · unofficial ROTY candidate ranking · 2026-27 regular season through 2026-12-31 · ranked by impact score · min 10 MPG_

| Rank | Rookie | Team | GP | MPG | PPG | RPG | APG | SPG | BPG | EFF | FG% | 3P% | Impact |
|------|--------|------|----|-----|-----|-----|-----|-----|-----|-----|-----|-----|--------|
| 1 | Darius Acuff Jr. | SAC | 31 | 36.4 | 25.1 | 3.5 | 7.1 | 0.7 | 0.3 | 19.1 | 40.8% | 33.8% | 38.5 |
| 2 | Yaxel Lendeborg | GS | 33 | 32.4 | 18.5 | 7.3 | 4.3 | 1.0 | 0.8 | 19.9 | 45.9% | 33.1% | 34.3 |
| 3 | Cameron Boozer | MEM | 21 | 28.8 | 14.9 | 8.0 | 4.9 | 0.6 | 0.6 | 18.5 | 40.3% | 29.8% | 31.4 |
| 4 | AJ Dybantsa | WSH | 29 | 34.4 | 17.2 | 7.1 | 3.2 | 1.0 | 0.5 | 16.9 | 42.1% | 26.9% | 30.9 |
| 5 | Darryn Peterson | UTAH | 27 | 30.6 | 15.6 | 4.0 | 3.9 | 1.2 | 0.9 | 15.0 | 41.0% | 30.6% | 28.4 |
| 6 | Caleb Wilson | CHI | 13 | 28.5 | 16.0 | 5.8 | 1.8 | 1.5 | 0.9 | 13.4 | 39.1% | 29.1% | 28.1 |
| 7 | Brayden Burries | MIL | 34 | 25.6 | 13.0 | 5.5 | 2.8 | 1.1 | 0.2 | 14.7 | 44.7% | 33.8% | 24.9 |
| 8 | Mikel Brown Jr. | BKN | 28 | 27.0 | 14.9 | 2.3 | 3.9 | 0.8 | 0.1 | 11.9 | 40.5% | 38.6% | 23.1 |
| 9 | Aday Mara | OKC | 33 | 20.8 | 9.6 | 6.6 | 1.8 | 0.3 | 1.4 | 14.6 | 60.8% | 50.0% | 22.2 |
| 10 | Keaton Wagler | LAC | 31 | 21.6 | 11.7 | 3.4 | 2.5 | 0.6 | 0.1 | 10.3 | 34.1% | 32.1% | 19.4 |
<!-- TOP_PERFORMERS:END -->

## Limited Sample

Rookies who haven't cleared the main ROTY race bar yet — **under 3 games or
under 10 minutes per game**. This catches small-sample heaters, cameos and
deep-bench minutes the main ranking can't judge yet. Players already shown
above are skipped, and the table refreshes with the same command.

<!-- LIMITED_SAMPLE:START -->
_Updated 2027-01-01 · 2026-27 regular season through 2026-12-31 · small sample · under 3 GP or under 10 MPG_

| Rank | Rookie | Team | GP | MPG | PPG | RPG | APG | SPG | BPG | EFF | FG% | 3P% | Impact |
|------|--------|------|----|-----|-----|-----|-----|-----|-----|-----|-----|-----|--------|
| 1 | Jaylin Sellers | CHI | 12 | 9.7 | 4.9 | 0.7 | 1.5 | 0.9 | 0.1 | 5.2 | 42.6% | 41.9% | 9.6 |
| 2 | Ebuka Okorie | DET | 21 | 8.5 | 5.0 | 0.5 | 1.0 | 0.4 | 0.0 | 4.0 | 44.2% | 21.4% | 7.7 |
| 3 | Tyler Bilodeau | BKN | 13 | 9.9 | 4.2 | 1.9 | 0.4 | 0.2 | 0.2 | 4.8 | 45.9% | 48.1% | 7.5 |
| 4 | Norchad Omier | CLE | 17 | 7.9 | 2.2 | 3.1 | 0.7 | 0.3 | 0.1 | 5.2 | 50.0% | 25.0% | 7.4 |
| 5 | Graham Ike | GS | 23 | 7.0 | 2.9 | 1.7 | 0.9 | 0.3 | 0.3 | 4.3 | 43.4% | 41.7% | 7.1 |
| 6 | Jaron Pierre Jr. | NO | 10 | 9.9 | 4.3 | 1.7 | 0.1 | 0.3 | 0.1 | 2.7 | 34.0% | 34.6% | 6.8 |
| 7 | Nate Bittle | TOR | 12 | 7.3 | 3.1 | 1.3 | 0.2 | 0.2 | 0.7 | 3.7 | 48.4% | 36.8% | 6.2 |
| 8 | Ja'Kobi Gillespie | SA | 18 | 8.8 | 2.6 | 0.7 | 1.1 | 0.4 | 0.1 | 3.4 | 40.0% | 35.5% | 6.0 |
| 9 | Hannes Steinbach | CHA | 22 | 6.7 | 2.2 | 2.5 | 0.4 | 0.0 | 0.2 | 4.1 | 52.8% | — | 5.9 |
| 10 | Bryce Hopkins | DEN | 19 | 9.2 | 2.7 | 2.0 | 0.2 | 0.3 | 0.0 | 3.4 | 48.7% | 33.3% | 5.5 |
<!-- LIMITED_SAMPLE:END -->

## Quick Start

```bash
pip install -r requirements.txt
python -m src.update_sl
python -m src.season_tracker   # pull every completed game so far
python -m src.timeline          # rebuild shot charts + README leaderboard
python -m src.injury_tracker    # rebuild the injury tab (ESPN feed + absences)
```

`src.season_tracker` refreshes `data/processed/nba_season.db` from ESPN's
completed preseason, regular-season and playoff games. It identifies first-year
players from the season's team rosters (`experience.years == 0`) and stores every
player box score plus every located shot. Only new days are fetched, so reruns are
quick. `src.timeline` then rebuilds the weekly shot charts and rewrites the
**ROTY Race** table above (`python -m src.readme_leaderboard` updates just
the README).

Before the regular season starts, the same commands fall back to preseason data:

```bash
python -m src.preseason_db
python -m src.readme_leaderboard --preseason
```

## Live Site

The pages are generated locally — no GitHub Pages deployment.

To view locally:
```bash
python -m http.server 8777 --directory site   # then open http://localhost:8777
```

GitHub Pages automation removed. Re-enable after playoffs if desired.

## Shot Timeline

`site/index.html` is a vanilla-JS page (no build step) that shows a weekly
timeline of the **best-performing** rookies with their shot attempts plotted on
a court fixture.

- One row per week of the season, newest week selected on open.
- **Three featured players per week** — the highest-ranked rookies who actually
  suited up that week, using the same performance score as the README table
  (cumulative regular season + playoffs once the season starts).
- Every card carries the player's shot chart (made = green, missed = red X),
  rim / mid-range / three splits, and their week and season lines.
- Recent games panel with the latest completed NBA matches and box-score lines
  for every rookie who logged minutes (veterans and DNPs stay out).
- The page polls `site/data/timeline.json` every minute, so it updates itself
  without a reload; arrow keys step through the weeks and the play button
  auto-advances week by week.
- Links are shareable — `?phase=all&week=3` opens a specific week of any phase.

```bash
python -m src.season_tracker     # pull games, box scores and shot charts
python -m src.timeline           # rebuild site/data/timeline.json
python -m http.server 8777 --directory site   # then open http://localhost:8777
```

`src.season_tracker` ingests every completed game — preseason, regular season and
playoffs — into `data/processed/nba_season.db`: one row per game, one row per
player per game, and one row per shot with court coordinates (ESPN reports x
across the 50 ft width of the floor and y from the baseline; the rim sits 1.575 ft
inside the baseline). Only new games are re-fetched, so daily runs are quick.

`src.timeline` buckets the games into weeks, ranks the rookies as of each week,
and writes `site/data/timeline.json` (plus a `timeline.js` wrapper so the page
also works when opened straight from disk). The **Daily NBA Timeline Refresh** workflow
runs the ingestion and both page builders every day, caches the season database
between runs so only new days are fetched, and commits the refreshed page data.

## All Rookie Shots

`site/shots.html` is the companion view: instead of spotlighting three players a
week, it plots **every shot every rookie has taken** and lets you work out whose
shot is whose. By default the court is split into two lanes — **Scored** and
**Missed** — so made-shot locations stay readable instead of being buried under
X marks. The `Separate misses` toggle restores the single overlaid court.

- Each rookie owns a colour (assigned in the sidebar) — made = filled dot,
  missed = hollow X in the shooter's colour. Locations are preserved in both
  lanes, and the toggle state is stored in the URL (`?split=0` for the overlay).
- Hover a shot for the shooter, shot type, distance, result, date and clock;
  click it to pin a detail card with the player's season line and zone splits.
- Click a rookie in the rail to isolate their attempts (everything else dims);
  the search box narrows the list by name or team.
- Scope the court to the full season, one week or a single game from the week
  rail and game list — arrow keys step through the weeks, `Esc` clears the
  selection and `/` jumps to the search box.
- Links are shareable — `?week=2&player=4432737` reopens the same view.

```bash
python -m src.shot_map     # rebuild site/data/shots.json from nba_season.db
python -m http.server 8777 --directory site   # then open http://localhost:8777/shots.html
```

`src.shot_map` reuses the season database written by `src.season_tracker`,
filters the shots down to rookies (`is_rookie = 1`), and ships a player index,
a game index and one row per attempt.

## Injury Tracker

`site/injuries.html` is the mini tab in the site nav for injury type, absence
timelines and the efficiency swing when a tracked rookie sits out.

- ESPN's public NBA injuries feed supplies status (`Out`, `Day-To-Day`), body
  part, side, report date and estimated return. Reports are grouped into
  readable types — lower body, upper body, core/hip, head, illness, rest — with
  ESPN's own body part shown on every card.
- The recent-game window defaults to 21 days ending at the last completed game.
  Every team game in that window is compared with local box scores: zero minutes
  or a missing row counts as an absence. Consecutive absences become dated
  streaks, attributed to an injury only when an ESPN report was active then;
  otherwise they are labelled an unreported absence.
- The effect column is **team EFF without the player minus team EFF with them**
  (EFF = `PTS + REB + AST + STL + BLK − missed FG − missed FT − TOV`). Negative
  means the team was worse in their absences; positive means it was better.
  Player EFF, minutes and plus/minus come from the games they actually played.
- Cards carry a recent-games strip (played = green, missed = hollow red), and
  selecting a rookie opens their report timeline, EFF comparison and a game log
  with opponent, availability, minutes and plus/minus.
- Type filters, shareable `?player=<id>` links and a one-minute poll mirror the
  other pages. The page falls back to `site/data/injuries.js` when opened from
  disk.

```bash
python -m src.injury_tracker        # fetch ESPN reports + build the payload
python -m src.injury_tracker --days 30 --limit 20
python -m src.injury_tracker --no-fetch  # rebuild from box scores only
python -m http.server 8777 --directory site   # then open /injuries.html
```

If ESPN is unavailable, the tab still builds from the local season database and
shows absences without an injury label; the panel note says the feed was
unavailable.

## Project Structure

```
.github/
└── workflows/
    └── weekly_timeline.yml   # Daily refresh, cache, commit
src/
├── config.py                 # Paths, SL schedule constants
├── pipeline.py               # Rookie stats + inference builder
├── espn_client.py            # ESPN scoreboard API
├── preseason_db.py           # Preseason rookie box-score SQLite tables
├── season_tracker.py         # Full-season games, box scores and shot charts
├── timeline.py               # Weekly top-3 timeline builder for the site
├── shot_map.py               # All-rookie shot map builder for the site
├── injury_tracker.py         # ESPN injuries + absences / EFF-swing payload
├── readme_leaderboard.py     # Auto-injects the unofficial ROTY race into README
├── summer_league_scraper.py  # Multi-source SL scraper
└── update_sl.py              # Automated daily updater
site/
├── index.html                # Weekly shot timeline page
├── shots.html                # All-rookie shot map page
├── injuries.html             # Injury tracker mini tab
├── app.js                    # Timeline, court renderer, auto-refresh
├── shots.js                  # Shot map: colours, isolation, scopes
├── injuries.js               # Injury tracker: types, streaks, game log
├── court.js                  # Shared half-court fixture + shot renderer
├── styles.css
└── data/                     # Generated payloads the pages read
    ├── timeline.json
    ├── shots.json
    └── injuries.json
data/
├── raw/                      # Raw parquet + HTML
└── processed/                # Training + inference frames, season database
```
