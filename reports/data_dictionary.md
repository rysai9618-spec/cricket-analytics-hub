# Data Dictionary

Every table, file and column produced by the project, with its grain and the
meaning of the columns whose interpretation is not obvious.

**Source of record:** Cricsheet - <https://cricsheet.org/downloads/> - men's
Indian Premier League, `ipl_male_json.zip`. Raw JSON is downloaded untouched and
never modified in place.

**Derived-metric formulas:** see `reports/metric_definitions.md`. This document
covers *structure*; that one covers *arithmetic*.

---

## 1. Pipeline files

| Path | Grain | Tracked | Written by |
|---|---|---|---|
| `data/raw/ipl_male_json.zip` | archive | no (gitignored) | `scripts/download_data.py` |
| `data/raw/ipl_json/<match_id>.json` | one match | no | `scripts/download_data.py` |
| `data/interim/matches_raw.csv` | one match | no | `src/data_loader.py` |
| `data/interim/deliveries_raw.csv` | one delivery | no | `src/data_loader.py` |
| `data/interim/squads_raw.csv` | one player-match | no | `src/data_loader.py` |
| `data/processed/cleaned_matches.csv` | one match | yes | `src/data_cleaning.py` |
| `data/processed/cleaned_deliveries.csv` | one delivery | no (large) | `src/data_cleaning.py` |
| `data/processed/cleaned_squads.csv` | one player-match | yes | `src/data_cleaning.py` |
| `data/processed/players.csv` | one player | yes | `src/data_cleaning.py` |
| `data/processed/deliveries_enriched.csv` | one delivery | no (large) | `src/feature_engineering.py` |
| `data/output/*.csv` | aggregated metrics | yes | analysis modules |
| `data/output/sql/<file>/<query>.csv` | one query result | yes | `scripts/run_queries.py` |
| `data/output/powerbi/*.csv` | star-schema tables | mostly yes | `scripts/export_powerbi.py` |

---

## 2. Database schema - `cricket_analytics` (MySQL 8)

Created by `sql/schema.sql`, loaded by `scripts/build_database.py`.

### Dimensions

**`dim_teams`** - one row per franchise.
| Column | Type | Meaning |
|---|---|---|
| team_id | INT PK | surrogate key used by every fact |
| team_name | VARCHAR(80) UNIQUE | canonical franchise name (e.g. Delhi Capitals) |
| is_defunct | TINYINT(1) | 1 if the franchise no longer plays |

**`dim_team_names`** - audit map from on-record spelling to franchise.
| Column | Type | Meaning |
|---|---|---|
| name_id | INT PK | |
| team_id | INT FK | franchise |
| raw_name | VARCHAR(80) UNIQUE | e.g. "Delhi Daredevils" |

**`dim_venues`** - one row per physical ground.
| Column | Type | Meaning |
|---|---|---|
| venue_id | INT PK | |
| venue_name | VARCHAR(150) UNIQUE | canonical ground name |
| city | VARCHAR(60) | canonical city (nullable) |

**`dim_venue_names`** - audit map from on-record spelling to ground (`venue_id`, `raw_name`).

**`dim_players`** - one row per person.
| Column | Type | Meaning |
|---|---|---|
| player_id | INT PK | surrogate key |
| person_id | CHAR(8) UNIQUE | Cricsheet registry id (the only safe person key) |
| player_name | VARCHAR(80) UNIQUE | display name |
| name_variants | VARCHAR(250) | other spellings seen for the same person |

### Facts

**`fact_matches`** - one row per match.
| Column | Type | Meaning |
|---|---|---|
| match_id | VARCHAR(12) PK | Cricsheet match id |
| season | SMALLINT | calendar year of the match |
| match_date | DATE | from `info.dates[0]` |
| venue_id | INT FK | ground |
| team1_id / team2_id | INT FK | the two sides (order as recorded) |
| toss_winner_id | INT FK | toss winner |
| toss_decision | VARCHAR(10) | `bat` or `field` |
| winner_id | INT FK NULL | NULL for a no-result |
| result_type | VARCHAR(12) | `win`, `tie`, `no_result` |
| margin_runs / margin_wickets | SMALLINT NULL | win margin by either unit |
| method | VARCHAR(10) NULL | e.g. D/L |
| is_tie | TINYINT(1) | match tied (super over decided it) |
| is_no_result | TINYINT(1) | abandoned / no result |
| has_super_over | TINYINT(1) | a super over was played |
| overs_limit | TINYINT | overs per side (usually 20) |

**`fact_deliveries`** - one row per delivery (295,732 rows).
| Column | Type | Meaning |
|---|---|---|
| delivery_id | INT PK | surrogate key |
| match_id | VARCHAR(12) FK | match |
| innings_no | TINYINT | 1, 2, or a super-over innings |
| over_no | TINYINT | 1-indexed over (Cricsheet `over` + 1) |
| ball_in_over | TINYINT | legal-ball sequence within the over |
| delivery_seq | SMALLINT | position within the innings (the true key) |
| batting_team_id / bowling_team_id | INT FK | sides |
| batter_id / bowler_id | INT FK | striker and bowler |
| non_striker_id | INT FK NULL | non-striker |
| runs_off_bat | TINYINT | runs credited to the batter |
| runs_extras | TINYINT | extras on the delivery |
| runs_total | TINYINT | `runs_off_bat + runs_extras` (validated) |
| bowler_runs | TINYINT | `runs_off_bat + wides + noballs` (byes/leg-byes excluded) |
| wides, noballs, byes, legbyes, penalty | TINYINT | extras split by kind |
| is_legal_delivery | TINYINT(1) | not a wide and not a no-ball |
| is_ball_faced | TINYINT(1) | counts toward balls faced (no-ball yes, wide no) |
| is_dot_ball | TINYINT(1) | no run off the bat |
| is_boundary_4 / is_boundary_6 | TINYINT(1) | four / six off the bat |
| is_wicket | TINYINT(1) | any wicket fell |
| is_bowler_wicket | TINYINT(1) | wicket credited to the bowler |
| is_batter_dismissal | TINYINT(1) | counts against the batter's average |
| wicket_kind | VARCHAR(30) NULL | e.g. `caught`, `run out` |
| player_out_id | INT FK NULL | dismissed player |
| fielder_1 | VARCHAR(80) NULL | primary fielder on the dismissal |
| phase | VARCHAR(12) | `Powerplay` (1-6), `Middle` (7-15), `Death` (16-20) |
| phase_order | TINYINT | 1, 2, 3 |
| is_super_over | TINYINT(1) | delivery is in a super over |

**`fact_squads`** - one row per player per match (playing XI), the correct source
for "matches played". Columns: `match_id`, `team_id`, `player_id`.

### Aggregates

**`agg_batting_summary`** - one row per batter: `player_id`, `player_name`,
`matches`, `innings`, `not_outs`, `runs`, `balls_faced`, `dismissals`, `average`,
`strike_rate`, `fours`, `sixes`, `fifties`, `hundreds`, `highest_score`.

**`agg_bowling_summary`** - one row per bowler: `player_id`, `player_name`,
`matches`, `innings`, `balls`, `runs_conceded`, `wickets`, `economy`, `average`,
`strike_rate`, `dot_balls`, `four_wicket_hauls`, `five_wicket_hauls`,
`best_bowling_wickets`, `best_bowling_runs`.

---

## 3. Column conventions

- **`is_*` columns are 0/1**, set from the cricket rules documented in
  `reports/cleaning_log.md` and `reports/metric_definitions.md`.
- **Keys:** `*_id` are integer surrogate keys. `person_id` is Cricsheet's id and
  is the only safe person identifier (one display name can belong to two people).
- **Raw vs canonical:** dimension audit tables keep the raw spelling; facts join
  on canonical ids, so a rename is a one-row change.
- **Units:** `run_rate` = runs per over; `strike_rate` (batting) = runs per 100
  balls; `economy` = runs per over; `average` (bowling) = runs per wicket;
  `boundary_pct` and `dot_pct` are percentages.
- **Missing values are NULL**, never fabricated. A no-result has `winner_id =
  NULL`; an unresolved city is `NULL`.

---

## 4. Analysis outputs (`data/output/`)

| File | Grain | Contents |
|---|---|---|
| `batting_summary.csv` | player | career batting line |
| `batting_by_phase.csv` / `_season.csv` / `_opponent.csv` / `_venue.csv` / `_innings_no.csv` | player x split | batting splits |
| `bowling_summary.csv` | player | career bowling line |
| `bowling_by_phase.csv` / `_season.csv` / `_opponent.csv` | player x split | bowling splits |
| `team_summary.csv` | team | record, scoring, win % |
| `team_batting_first_vs_chasing.csv` | team x role | win % by innings role |
| `team_by_season.csv` | team x season | season record |
| `team_phase_performance.csv` | team x phase | batting/bowling per phase |
| `venue_summary.csv` / `venue_classification.csv` | venue | scoring + index + label |
| `phase_summary.csv` / `phase_by_season.csv` | phase (x season) | scoring, wickets, dot % |
| `advanced_batting_metrics.csv` | player | consistency, contribution, trends |
| `advanced_bowling_metrics.csv` | player | economy trend |
| `team_dependency.csv` | team | top-scorer share |
| `phase_contribution.csv` | player | runs by phase |
| `player_comparison_*` (as `comparison_*.csv`) | player/split | A-vs-B comparison |
| `eda_*.csv` | various | dataset overview, quality checks, distributions |
| `sql/<file>/<query>.csv` | query | 40 saved query result sets |

---

## 5. Power BI exports (`data/output/powerbi/`)

`dim_date`, `dim_teams`, `dim_players`, `dim_venues`, `fact_matches`,
`fact_deliveries` (large, gitignored), `fact_team_innings`,
`agg_batting_summary`, `agg_bowling_summary`, plus `_manifest.csv` (table, rows,
columns, grain, primary key, size). Model and relationships are documented in
`dashboard/powerbi/BUILD_GUIDE.md`.

---

## 6. Regenerating everything

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py        # fetch raw JSON
.\.venv\Scripts\python.exe scripts\run_pipeline.py         # load -> clean -> analyse -> charts
.\.venv\Scripts\python.exe scripts\build_database.py       # MySQL star schema
.\.venv\Scripts\python.exe scripts\run_queries.py          # 40 SQL queries -> CSV
.\.venv\Scripts\python.exe scripts\export_powerbi.py       # Power BI tables
.\.venv\Scripts\python.exe scripts\verify_data.py          # integrity checks
```
