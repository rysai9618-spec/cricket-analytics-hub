# Cricket Analytics Hub

An end-to-end data-analyst project on **ball-by-ball Indian Premier League data**
(men's, 2008-2026): acquisition, cleaning, SQL modelling, exploratory and metric
analysis, visualisation, and a Power BI build - with every derived metric
documented and every decision logged.

> **Scope note.** This is a *descriptive analytics* project. There is no machine
> learning, no forecasting, and no fabricated data. Every number is reproducible
> from the raw Cricsheet feed.

---

## What it answers

- How has scoring evolved across 19 IPL seasons, and how do the three phases
  (powerplay, middle, death) differ?
- Is it better to bat first or chase, and does winning the toss matter?
- Who are the elite batters and bowlers once you separate *volume* from *speed*
  and *wickets* from *economy*?
- Which grounds favour batters, and which favour chasing?
- How dependent is each franchise on a single player?

## Headline findings

- **Chasing beats defending**: 54.46% vs 45.54% - and 825 of 1,243 toss winners
  chose to field.
- **Scoring has risen steeply**: average first-innings score 150.26 (2009) ->
  193.03 (2026); sixes 623 -> 1,426.
- **The death overs decide games**: 10.06 runs per over and a wicket every 13.51
  balls, against 7.95 and 24.57 in the middle overs.
- **V Kohli** leads all run scorers (9,336 at 40.42); **YS Chahal** leads wickets
  (233); **SP Narine** is the only bowler in both the wickets and economy elite.
- **Gujarat Titans** have the best win rate (61.04%) but lean on Shubman Gill for
  **24.36%** of their runs - the most dependent side in the data.

Full write-up: [`reports/insights.md`](reports/insights.md).

---

## Dataset

| | |
|---|---|
| Source | [Cricsheet](https://cricsheet.org/downloads/) - `ipl_male_json.zip` |
| Scope | Men's IPL, 1,243 matches, 2008-2026 |
| Volume | 295,732 deliveries (175 in super overs), 401,738 runs |
| Entities | 15 franchises (from 19 raw names), 36 grounds (from 60 raw spellings), 809 players |

Cricsheet data is openly redistributable under its own licence; see the site for
the exact terms. The raw archive and extracted JSON are gitignored - run
`scripts/download_data.py` to fetch them.

---

## Architecture

```
data/raw/ipl_json/*.json          (Cricsheet, untouched)
      │  scripts/download_data.py
      ▼
data/interim/*.csv                (flat match / delivery / squad tables)
      │  src/data_loader.py
      ▼
data/processed/cleaned_*.csv      (cleaning + validation + decision log)
      │  src/data_cleaning.py
      ▼
data/processed/deliveries_enriched.csv   (phases, legal-ball flags, running totals)
      │  src/feature_engineering.py
      ├─────────────────────────────┬──────────────────────────────┐
      ▼                             ▼                              ▼
MySQL cricket_analytics       data/output/*.csv              visualizations/*.png
(sql/schema.sql,              (batting, bowling, team,        (16 analytical charts)
 scripts/build_database.py)    venue, phase, advanced)
      │                             │
      ▼                             ▼
sql/*_queries.sql (40)        dashboard/powerbi/*.csv
      │                       (star schema + DAX + build guide)
      ▼
data/output/sql/**
```

## Folder structure

```
cricket-analytics-hub/
├── data/{raw,interim,processed,output}/     # output/ includes sql/ and powerbi/
├── notebooks/                               # 01 explore .. 04 analysis
├── src/                                     # all analytics logic
│   ├── config.py  utils.py                  # paths (no hardcoded absolutes), logging, style
│   ├── data_loader.py  data_cleaning.py  feature_engineering.py
│   ├── mappings.py  metric_definitions.py
│   ├── analysis_base.py  batting_analysis.py  bowling_analysis.py
│   ├── team_analysis.py  venue_analysis.py  phase_analysis.py
│   ├── player_analysis.py  advanced_metrics.py
│   ├── eda.py  visualizations.py
├── scripts/                                 # download, pipeline, database, queries, exports, checks
├── sql/                                     # schema + 5 query files (40 queries)
├── dashboard/powerbi/                       # build guide, DAX measures, theme
├── reports/                                 # insights, metric definitions, data dictionary, logs
├── visualizations/  requirements.txt  .env.example  .gitignore
```

## Tech stack

Python 3.14 (pandas, NumPy, matplotlib, seaborn) · MySQL 8.0 (SQLAlchemy + PyMySQL)
· Jupyter · Power BI Desktop.

---

## Setup

```powershell
# 1. Virtual environment and dependencies
C:\Python314\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Database credentials (only needed for the SQL / Power BI steps)
Copy-Item .env.example .env      # then edit DB_HOST / DB_PORT / DB_USER / DB_PASSWORD
```

## How to run

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py     # fetch the raw Cricsheet feed
.\.venv\Scripts\python.exe scripts\validate_dataset.py  # raw-data validation report
.\.venv\Scripts\python.exe scripts\run_pipeline.py      # clean -> analyse -> charts
.\.venv\Scripts\python.exe scripts\verify_data.py       # integrity checks (all must pass)

# SQL layer (needs MySQL running)
.\.venv\Scripts\python.exe scripts\build_database.py    # create schema + load tables
.\.venv\Scripts\python.exe scripts\run_queries.py       # 40 queries -> data/output/sql/

# Power BI tables
.\.venv\Scripts\python.exe scripts\export_powerbi.py
```

Then assemble the report in Power BI Desktop using
[`dashboard/powerbi/BUILD_GUIDE.md`](dashboard/powerbi/BUILD_GUIDE.md).

---

## Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`tests/test_integrity.py` asserts the cleaning invariants (runs arithmetic, the
legal-ball rule, wicket rules, phase boundaries). `tests/test_consistency.py`
reconciles the analysis CSVs with the processed deliveries and, when MySQL is
running, with the database aggregates. The database checks skip cleanly when no
server is available.

---

## Reports

| Report | Contents |
|---|---|
| [`insights.md`](reports/insights.md) | Business findings, observed vs possible explanations |
| [`metric_definitions.md`](reports/metric_definitions.md) | Formula, rationale and example for all 23 metrics |
| [`data_dictionary.md`](reports/data_dictionary.md) | Every table, file and column |
| [`cleaning_log.md`](reports/cleaning_log.md) | Every cleaning decision and the count behind it |
| [`eda_summary.md`](reports/eda_summary.md) | Dataset shape, distributions, quality checks |
| `phase1_environment.md`, `phase1_dataset_validation.md` | Reproducible environment and raw-data validation |

---

## Design decisions and conventions

- **Win percentage** = `wins / decided`, where decided = matches - no-results. A
  stricter `win_pct_excl_ties` is reported alongside because a super-over result
  is close to a coin toss. No-results are never treated as losses.
- **Super overs** are excluded from all distributions (they distort run rates and
  averages) and kept separately with an `is_super_over` flag.
- **Ball-by-ball correctness**: wides and no-balls are not legal deliveries; a
  no-ball *is* a ball faced but a wide is not; bowler runs exclude byes and
  leg-byes; run outs are never credited to the bowler. Each rule is proved by a
  check in `scripts/verify_data.py`.
- **Raw vs canonical names**: raw team/venue spellings are preserved in audit
  tables; facts join on canonical keys. Franchise renames (e.g. Delhi Daredevils
  -> Delhi Capitals) collapse to one franchise for franchise-level views.
- **Data-driven classification** (venues): a 0.6/0.4 score-and-run-rate index,
  split into terciles - no reputation-based labels and no fixed cut-offs.
- **No invented scores**: composite "impact" metrics are deliberately avoided;
  specialist numbers are shown side by side so the reader judges the trade-off.
- **Reproducibility**: paths derive from the project root; there are no hardcoded
  absolute paths; the environment and package versions are pinned.

## Limitations

- The data is descriptive, so insights state *what happened*; causes are labelled
  as hypotheses and the missing variable is named (e.g. pitches, dew, the Impact
  Player rule are not in this dataset).
- 6 matches were curtailed to a single innings; 8 matches carry Cricsheet's
  `miscounted_overs` flag upstream. Both are isolated and reported rather than
  hidden.
- Venue classification is relative to this dataset; a borderline ground can shift
  label between the Python and SQL implementations even when the index agrees.
