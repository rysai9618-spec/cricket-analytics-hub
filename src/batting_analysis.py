"""Batting metrics.

Outputs (data/output/):
    batting_summary.csv        career record per batter
    batting_by_season.csv      runs/average/strike rate per season
    batting_by_opponent.csv    performance against each opponent
    batting_by_venue.csv       performance at each venue
    batting_by_innings_no.csv  batting first vs chasing
    batting_by_phase.csv       Powerplay / Middle / Death splits

Formulas
--------
    average        = runs / dismissals
    strike rate    = runs / balls faced * 100
    boundary %     = (4s x 4 + 6s x 6) / runs * 100
    dot ball %     = balls faced with no run off the bat / balls faced * 100

Super overs are excluded: a 1-over innings would distort averages and strike
rates, and IPL career records are kept separately from super-over events.

Usage
-----
    python -m src.batting_analysis
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import analysis_base as base
from src import config
from src.utils import get_logger, write_csv

logger = get_logger("batting")

CAREER_COLUMNS = [
    "player_id", "batter", "matches", "innings", "not_outs", "runs", "balls_faced",
    "dismissals", "average", "strike_rate", "fours", "sixes", "fifties", "hundreds",
    "ducks", "highest_score", "highest_not_out", "boundary_pct", "dot_pct",
]


def add_innings_flags(innings: pd.DataFrame) -> pd.DataFrame:
    """Add per-innings milestone flags."""
    innings = innings.copy()
    innings["is_fifty"] = innings["runs"].between(50, 99)
    innings["is_hundred"] = innings["runs"].ge(100)
    innings["is_duck"] = innings["runs"].eq(0) & innings["is_out"]
    innings["not_out"] = ~innings["is_out"]
    return innings


def regular_innings(innings: pd.DataFrame) -> pd.DataFrame:
    """Drop super-over innings."""
    return innings[~innings["is_super_over"].fillna(False).astype(bool)].copy()


def _rate_columns(grouped: pd.DataFrame) -> pd.DataFrame:
    """Attach average, strike rate, boundary % and dot % to an aggregate."""
    grouped["average"] = base.safe_divide(grouped["runs"], grouped["dismissals"])
    grouped["strike_rate"] = base.safe_divide(grouped["runs"], grouped["balls_faced"], 100.0)
    grouped["boundary_pct"] = base.safe_divide(
        grouped["fours"] * 4 + grouped["sixes"] * 6, grouped["runs"], 100.0
    )
    grouped["dot_pct"] = base.safe_divide(grouped["dot_balls"], grouped["balls_faced"], 100.0)
    return grouped


def _aggregate(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Standard batting aggregation used by every breakdown."""
    return _rate_columns(
        frame.groupby(keys, as_index=False).agg(
            innings=("runs", "size"),
            runs=("runs", "sum"),
            balls_faced=("balls_faced", "sum"),
            dismissals=("dismissals", "sum"),
            fours=("fours", "sum"),
            sixes=("sixes", "sum"),
            dot_balls=("dot_balls", "sum"),
            fifties=("is_fifty", "sum"),
            hundreds=("is_hundred", "sum"),
            ducks=("is_duck", "sum"),
            highest_score=("runs", "max"),
        )
    )


def career_batting(innings: pd.DataFrame, squads: pd.DataFrame) -> pd.DataFrame:
    """Career batting record per player."""
    summary = _aggregate(innings, ["player_id", "batter"])
    summary["not_outs"] = summary["innings"] - summary["dismissals"]

    # Was the highest score an unbeaten innings?
    best = innings.sort_values("runs", ascending=False).drop_duplicates("player_id")
    summary["highest_not_out"] = summary["player_id"].map(best.set_index("player_id")["not_out"])

    matches = squads.groupby("person_id")["match_id"].nunique().rename("matches")
    summary["matches"] = summary["player_id"].map(matches)

    summary = summary[CAREER_COLUMNS].sort_values("runs", ascending=False).reset_index(drop=True)
    for column in ("average", "strike_rate", "boundary_pct", "dot_pct"):
        summary[column] = summary[column].round(2)
    return summary


def batting_by_season(innings: pd.DataFrame) -> pd.DataFrame:
    """Runs, average and strike rate per season."""
    result = _aggregate(innings, ["player_id", "batter", "season"])
    for column in ("average", "strike_rate", "boundary_pct", "dot_pct"):
        result[column] = result[column].round(2)
    return result.sort_values(["season", "runs"], ascending=[True, False]).reset_index(drop=True)


def batting_by_opponent(innings: pd.DataFrame) -> pd.DataFrame:
    """Performance against each opponent."""
    result = _aggregate(innings, ["player_id", "batter", "bowling_team"])
    result = result.rename(columns={"bowling_team": "opponent"})
    for column in ("average", "strike_rate", "boundary_pct", "dot_pct"):
        result[column] = result[column].round(2)
    return result.sort_values(["runs"], ascending=False).reset_index(drop=True)


def batting_by_venue(innings: pd.DataFrame) -> pd.DataFrame:
    """Performance at each venue."""
    result = _aggregate(innings, ["player_id", "batter", "venue"])
    for column in ("average", "strike_rate", "boundary_pct", "dot_pct"):
        result[column] = result[column].round(2)
    return result.sort_values(["runs"], ascending=False).reset_index(drop=True)


def batting_by_innings_number(innings: pd.DataFrame) -> pd.DataFrame:
    """Batting first (innings 1) against chasing (innings 2)."""
    frame = innings.copy()
    frame["situation"] = np.where(frame["is_chase"], "Chasing", "Batting first")
    result = _aggregate(frame, ["player_id", "batter", "situation"])
    for column in ("average", "strike_rate", "boundary_pct", "dot_pct"):
        result[column] = result[column].round(2)
    return result.sort_values(["batter", "situation"]).reset_index(drop=True)


def batting_by_phase(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Powerplay / Middle / Death batting splits, from the ball-by-ball data."""
    df = deliveries[~deliveries["is_super_over_innings"].fillna(False).astype(bool)]
    result = (
        df.groupby(["batter_id", "batter", "phase", "phase_order"], as_index=False)
        .agg(
            runs=("runs_off_bat", "sum"),
            balls_faced=("is_ball_faced", "sum"),
            fours=("is_boundary_4", "sum"),
            sixes=("is_boundary_6", "sum"),
            dot_balls=("is_batter_dot", "sum"),
            dismissals=("is_batter_dismissal", "sum"),
        )
        .rename(columns={"batter_id": "player_id"})
    )
    result["strike_rate"] = base.safe_divide(result["runs"], result["balls_faced"], 100.0).round(2)
    result["boundary_pct"] = base.safe_divide(
        result["fours"] * 4 + result["sixes"] * 6, result["runs"], 100.0
    ).round(2)
    result["dot_pct"] = base.safe_divide(
        result["dot_balls"], result["balls_faced"], 100.0
    ).round(2)
    return result.sort_values(["runs"], ascending=False).reset_index(drop=True)


def run_batting_analysis() -> dict[str, pd.DataFrame]:
    """Build and persist every batting table."""
    config.ensure_directories()
    deliveries = base.load_enriched()
    squads = base.load_squads()

    innings = add_innings_flags(regular_innings(base.batting_innings_table(deliveries)))

    tables = {
        "batting_summary.csv": career_batting(innings, squads),
        "batting_by_season.csv": batting_by_season(innings),
        "batting_by_opponent.csv": batting_by_opponent(innings),
        "batting_by_venue.csv": batting_by_venue(innings),
        "batting_by_innings_no.csv": batting_by_innings_number(innings),
        "batting_by_phase.csv": batting_by_phase(deliveries),
    }
    for filename, table in tables.items():
        write_csv(table, config.OUTPUT_DIR / filename)
        logger.info("%-28s : %s rows", filename, f"{len(table):,}")

    leaders = tables["batting_summary.csv"].head(3)
    for row in leaders.itertuples():
        logger.info("  top scorer: %s - %s runs @ %.2f (SR %.2f)",
                    row.batter, f"{row.runs:,}", row.average, row.strike_rate)
    return tables


if __name__ == "__main__":
    run_batting_analysis()
