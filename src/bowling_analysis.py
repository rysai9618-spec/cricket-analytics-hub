"""Bowling metrics.

Outputs (data/output/):
    bowling_summary.csv      career record per bowler
    bowling_by_season.csv    wickets/economy per season
    bowling_by_opponent.csv  performance against each opponent
    bowling_by_phase.csv     Powerplay / Middle / Death splits

Formulas
--------
    economy        = runs conceded / legal balls * 6
    bowling average = runs conceded / wickets
    bowling strike rate = legal balls / wickets
    dot ball %     = legal deliveries conceding no run / legal deliveries * 100

Runs conceded exclude byes and leg-byes, which are not the bowler's fault.
Wides and no-balls are charged to the bowler and are excluded from the legal
ball count used for economy, overs and strike rate.

Super overs are excluded, as in the batting module.

Usage
-----
    python -m src.bowling_analysis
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

logger = get_logger("bowling")

CAREER_COLUMNS = [
    "player_id", "bowler", "matches", "innings", "balls", "overs", "runs_conceded",
    "wickets", "economy", "average", "strike_rate", "dot_balls", "dot_pct",
    "maidens", "four_wicket_hauls", "five_wicket_hauls", "best_bowling",
    "best_bowling_wickets", "best_bowling_runs",
]


def regular_innings(innings: pd.DataFrame) -> pd.DataFrame:
    """Drop super-over innings."""
    return innings[~innings["is_super_over"].fillna(False).astype(bool)].copy()


def _rate_columns(grouped: pd.DataFrame) -> pd.DataFrame:
    """Attach economy, average, strike rate and dot % to an aggregate."""
    grouped["economy"] = base.safe_divide(grouped["runs_conceded"], grouped["balls"], 6.0)
    grouped["average"] = base.safe_divide(grouped["runs_conceded"], grouped["wickets"])
    grouped["strike_rate"] = base.safe_divide(grouped["balls"], grouped["wickets"])
    grouped["dot_pct"] = base.safe_divide(grouped["dot_balls"], grouped["balls"], 100.0)
    return grouped


def _aggregate(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Standard bowling aggregation used by every breakdown."""
    return _rate_columns(
        frame.groupby(keys, as_index=False).agg(
            innings=("balls", "size"),
            balls=("balls", "sum"),
            runs_conceded=("runs_conceded", "sum"),
            wickets=("wickets", "sum"),
            dot_balls=("dot_balls", "sum"),
            maidens=("maidens", "sum"),
            wides=("wides", "sum"),
            noballs=("noballs", "sum"),
        )
    )


def career_bowling(innings: pd.DataFrame, squads: pd.DataFrame) -> pd.DataFrame:
    """Career bowling record per player."""
    summary = _aggregate(innings, ["player_id", "bowler"])
    summary["overs"] = base.balls_to_overs(summary["balls"])

    counted = innings.assign(
        is_four=innings["wickets"].eq(4), is_five=innings["wickets"].ge(5)
    )
    hauls = counted.groupby("player_id", as_index=False).agg(
        four_wicket_hauls=("is_four", "sum"), five_wicket_hauls=("is_five", "sum")
    )
    summary = summary.merge(hauls, on="player_id", how="left")

    # Best innings figures: most wickets, then fewest runs.
    best = (
        innings.sort_values(["wickets", "runs_conceded"], ascending=[False, True])
        .drop_duplicates("player_id")
        .set_index("player_id")
    )
    summary["best_bowling_wickets"] = summary["player_id"].map(best["wickets"])
    summary["best_bowling_runs"] = summary["player_id"].map(best["runs_conceded"])
    summary["best_bowling"] = (
        summary["best_bowling_wickets"].astype(str) + "/" + summary["best_bowling_runs"].astype(str)
    )

    matches = squads.groupby("person_id")["match_id"].nunique().rename("matches")
    summary["matches"] = summary["player_id"].map(matches)

    summary = summary[CAREER_COLUMNS].sort_values(
        ["wickets", "economy"], ascending=[False, True]
    ).reset_index(drop=True)
    for column in ("economy", "average", "strike_rate", "dot_pct"):
        summary[column] = summary[column].round(2)
    return summary


def bowling_by_season(innings: pd.DataFrame) -> pd.DataFrame:
    """Wickets, economy and average per season."""
    result = _aggregate(innings, ["player_id", "bowler", "season"])
    result["overs"] = base.balls_to_overs(result["balls"])
    for column in ("economy", "average", "strike_rate", "dot_pct"):
        result[column] = result[column].round(2)
    return result.sort_values(["season", "wickets"], ascending=[True, False]).reset_index(drop=True)


def bowling_by_opponent(innings: pd.DataFrame) -> pd.DataFrame:
    """Performance against each opponent."""
    result = _aggregate(innings, ["player_id", "bowler", "batting_team"])
    result = result.rename(columns={"batting_team": "opponent"})
    result["overs"] = base.balls_to_overs(result["balls"])
    for column in ("economy", "average", "strike_rate", "dot_pct"):
        result[column] = result[column].round(2)
    return result.sort_values("wickets", ascending=False).reset_index(drop=True)


def bowling_by_phase(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Powerplay / Middle / Death bowling splits, from the ball-by-ball data."""
    df = deliveries[~deliveries["is_super_over_innings"].fillna(False).astype(bool)]
    result = (
        df.groupby(["bowler_id", "bowler", "phase", "phase_order"], as_index=False)
        .agg(
            balls=("is_legal_delivery", "sum"),
            runs_conceded=("bowler_runs", "sum"),
            wickets=("is_bowler_wicket", "sum"),
            dot_balls=("is_dot_ball", "sum"),
            fours_conceded=("is_boundary_4", "sum"),
            sixes_conceded=("is_boundary_6", "sum"),
            wides=("wides", "sum"),
            noballs=("noballs", "sum"),
        )
        .rename(columns={"bowler_id": "player_id"})
    )
    result["economy"] = base.safe_divide(result["runs_conceded"], result["balls"], 6.0).round(2)
    result["average"] = base.safe_divide(result["runs_conceded"], result["wickets"]).round(2)
    result["strike_rate"] = base.safe_divide(result["balls"], result["wickets"]).round(2)
    result["dot_pct"] = base.safe_divide(result["dot_balls"], result["balls"], 100.0).round(2)
    result["boundary_pct"] = base.safe_divide(
        result["fours_conceded"] * 4 + result["sixes_conceded"] * 6,
        result["runs_conceded"], 100.0,
    ).round(2)
    return result.sort_values("wickets", ascending=False).reset_index(drop=True)


def run_bowling_analysis() -> dict[str, pd.DataFrame]:
    """Build and persist every bowling table."""
    config.ensure_directories()
    deliveries = base.load_enriched()
    squads = base.load_squads()

    innings = regular_innings(base.bowling_innings_table(deliveries))

    tables = {
        "bowling_summary.csv": career_bowling(innings, squads),
        "bowling_by_season.csv": bowling_by_season(innings),
        "bowling_by_opponent.csv": bowling_by_opponent(innings),
        "bowling_by_phase.csv": bowling_by_phase(deliveries),
    }
    for filename, table in tables.items():
        write_csv(table, config.OUTPUT_DIR / filename)
        logger.info("%-28s : %s rows", filename, f"{len(table):,}")

    top = tables["bowling_summary.csv"].head(3)
    for row in top.itertuples():
        logger.info("  top wicket taker: %s - %s wickets, econ %.2f, best %s",
                    row.bowler, row.wickets, row.economy, row.best_bowling)
    return tables


if __name__ == "__main__":
    run_bowling_analysis()
