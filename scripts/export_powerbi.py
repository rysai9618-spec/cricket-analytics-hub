"""Export the cricket_analytics star schema for Power BI.

Pipeline position:  MySQL  ->  data/output/powerbi/*.csv

Power BI Desktop cannot be driven from a script, so this exports the model's
tables as CSV. Importing the CSVs (or pointing Power BI straight at the MySQL
database) produces the same star schema described in
``dashboard/powerbi/BUILD_GUIDE.md``.

Keys are the database's own surrogate ids, so the Power BI model and the SQL
layer agree on every join.

Grain
-----
    dim_date            one row per calendar day (2008-01-01 .. last match)
    dim_teams           one row per franchise
    dim_players         one row per player
    dim_venues          one row per ground
    fact_matches        one row per match
    fact_deliveries     one row per delivery  (large - gitignored)
    fact_team_innings   one row per team per innings (super overs excluded)
    agg_batting_summary one row per batter (career)
    agg_bowling_summary one row per bowler (career)

Usage
-----
    python scripts/export_powerbi.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger

logger = get_logger("powerbi")

EXPORT_DIR = config.OUTPUT_DIR / "powerbi"

# table name -> (SELECT that defines it, grain, primary key)
TABLES: dict[str, tuple[str, str, str]] = {
    "dim_teams": (
        "SELECT team_id, team_name, is_defunct FROM dim_teams ORDER BY team_id",
        "one row per franchise",
        "team_id",
    ),
    "dim_players": (
        "SELECT player_id, person_id, player_name, name_variants FROM dim_players ORDER BY player_id",
        "one row per player",
        "player_id",
    ),
    "dim_venues": (
        "SELECT venue_id, venue_name, city FROM dim_venues ORDER BY venue_id",
        "one row per ground",
        "venue_id",
    ),
    "fact_matches": (
        """
        SELECT match_id, season, match_date, venue_id, team1_id, team2_id,
               toss_winner_id, toss_decision, winner_id, result_type,
               margin_runs, margin_wickets, method, is_tie, is_no_result,
               has_super_over, overs_limit
        FROM fact_matches
        ORDER BY match_id
        """,
        "one row per match",
        "match_id",
    ),
    "fact_deliveries": (
        """
        SELECT delivery_id, match_id, innings_no, over_no, ball_in_over, delivery_seq,
               batting_team_id, bowling_team_id, batter_id, bowler_id, non_striker_id,
               runs_off_bat, runs_extras, runs_total, bowler_runs, wides, noballs,
               byes, legbyes, penalty, is_legal_delivery, is_ball_faced, is_dot_ball,
               is_boundary_4, is_boundary_6, is_wicket, is_bowler_wicket,
               is_batter_dismissal, wicket_kind, player_out_id, fielder_1,
               phase, phase_order, is_super_over
        FROM fact_deliveries
        ORDER BY delivery_id
        """,
        "one row per delivery",
        "delivery_id",
    ),
    "fact_team_innings": (
        """
        SELECT m.match_id,
               m.season,
               m.match_date,
               m.venue_id,
               d.innings_no,
               d.batting_team_id AS team_id,
               d.bowling_team_id AS opponent_id,
               m.winner_id,
               m.is_tie,
               m.is_no_result,
               SUM(d.runs_total)          AS runs,
               SUM(d.is_legal_delivery)   AS legal_balls,
               SUM(d.is_batter_dismissal) AS wickets_lost,
               SUM(d.is_boundary_4)       AS fours,
               SUM(d.is_boundary_6)       AS sixes,
               SUM(d.is_dot_ball)         AS dot_balls,
               MAX(CASE WHEN m.winner_id = d.batting_team_id THEN 1 ELSE 0 END) AS won,
               MAX(CASE WHEN d.innings_no = 2 THEN 1 ELSE 0 END)                AS is_chase
        FROM fact_deliveries d
        JOIN fact_matches m ON m.match_id = d.match_id
        WHERE d.is_super_over = 0
        GROUP BY m.match_id, m.season, m.match_date, m.venue_id, d.innings_no,
                 d.batting_team_id, d.bowling_team_id, m.winner_id, m.is_tie, m.is_no_result
        ORDER BY m.match_id, d.innings_no
        """,
        "one row per team per innings",
        "match_id + innings_no + team_id",
    ),
    "agg_batting_summary": (
        """
        SELECT player_id, player_name, matches, innings, not_outs, runs, balls_faced,
               dismissals, average, strike_rate, fours, sixes, fifties, hundreds,
               highest_score
        FROM agg_batting_summary ORDER BY player_id
        """,
        "one row per batter (career)",
        "player_id",
    ),
    "agg_bowling_summary": (
        """
        SELECT player_id, player_name, matches, innings, balls, runs_conceded, wickets,
               economy, average, strike_rate, dot_balls, four_wicket_hauls,
               five_wicket_hauls, best_bowling_wickets, best_bowling_runs
        FROM agg_bowling_summary ORDER BY player_id
        """,
        "one row per bowler (career)",
        "player_id",
    ),
}


def build_dim_date(engine) -> pd.DataFrame:
    """A daily calendar spanning the match dates, for time-based slicing."""
    with engine.connect() as connection:
        first, last = connection.execute(
            text("SELECT MIN(match_date), MAX(match_date) FROM fact_matches")
        ).one()

    dates = pd.date_range(first, last, freq="D")
    frame = pd.DataFrame({"date": dates})
    frame["date_key"] = frame["date"].dt.strftime("%Y%m%d").astype(int)
    frame["year"] = frame["date"].dt.year
    frame["quarter"] = "Q" + frame["date"].dt.quarter.astype(str)
    frame["month_no"] = frame["date"].dt.month
    frame["month_name"] = frame["date"].dt.strftime("%b")
    frame["day"] = frame["date"].dt.day
    frame["day_name"] = frame["date"].dt.strftime("%a")
    frame["day_of_week"] = frame["date"].dt.dayofweek + 1
    frame["is_weekend"] = frame["day_of_week"].isin([6, 7]).astype(int)
    return frame


def main() -> int:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(config.sqlalchemy_url(), pool_pre_ping=True)

    started = time.perf_counter()
    manifest: list[dict] = []

    def write(name: str, frame: pd.DataFrame, grain: str, key: str) -> None:
        target = EXPORT_DIR / f"{name}.csv"
        frame.to_csv(target, index=False)
        size_mb = target.stat().st_size / 1e6
        manifest.append({"table": name, "rows": len(frame), "columns": frame.shape[1],
                         "grain": grain, "primary_key": key, "size_mb": round(size_mb, 2)})
        logger.info("  %-20s %8s rows  %6.2f MB", name, f"{len(frame):,}", size_mb)

    try:
        calendar = build_dim_date(engine)
        write("dim_date", calendar, "one row per calendar day", "date")
        for name, (sql, grain, key) in TABLES.items():
            frame = pd.read_sql(text(sql), engine)
            write(name, frame, grain, key)
    except Exception as error:
        logger.error("Export failed: %s: %s", type(error).__name__, error)
        logger.error("  Is MySQL running and has scripts/build_database.py been run?")
        return 1

    manifest_frame = pd.DataFrame(manifest).sort_values("table").reset_index(drop=True)
    manifest_frame.to_csv(EXPORT_DIR / "_manifest.csv", index=False)

    logger.info("Power BI exports written to %s in %.1fs",
                EXPORT_DIR.relative_to(config.PROJECT_ROOT), time.perf_counter() - started)
    logger.info("  (fact_deliveries.csv is large and gitignored; regenerate with this script)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
