"""Phase-wise analysis: Powerplay (1-6), Middle (7-15), Death (16-20).

Outputs (data/output/):
    phase_summary.csv      league-wide output per phase
    phase_by_season.csv    phase output per season

A phase covers the same deliveries whether it is viewed from the batting or the
bowling side, so one table serves both. The batting and bowling *perspectives*
are the same numbers, which matters because a run conceded by a bowler is a run
scored by a batter:

    runs        = runs off the bat (batting view) = same total in the innings
    run rate    = runs / legal balls * 6   (economy for a bowler)
    wickets     = bowler-credited wickets  (bowler view)

Per-player and per-team phase splits live in batting_by_phase.csv,
bowling_by_phase.csv and team_phase_performance.csv.

Usage
-----
    python -m src.phase_analysis
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import analysis_base as base
from src import config
from src.utils import get_logger, write_csv

logger = get_logger("phases")


def _phase_block(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Aggregate a phase block from the ball-by-ball data."""
    result = df.groupby(keys, as_index=False).agg(
        deliveries=("runs_total", "size"),
        legal_balls=("is_legal_delivery", "sum"),
        runs=("runs_total", "sum"),
        runs_off_bat=("runs_off_bat", "sum"),
        wickets=("is_bowler_wicket", "sum"),
        batter_dismissals=("is_batter_dismissal", "sum"),
        dot_balls=("is_dot_ball", "sum"),
        fours=("is_boundary_4", "sum"),
        sixes=("is_boundary_6", "sum"),
        wides=("wides", "sum"),
        noballs=("noballs", "sum"),
    )
    result["run_rate"] = base.safe_divide(result["runs"], result["legal_balls"], 6.0).round(2)
    result["dot_pct"] = base.safe_divide(result["dot_balls"], result["legal_balls"], 100.0).round(2)
    result["boundary_pct"] = base.safe_divide(
        result["fours"] * 4 + result["sixes"] * 6, result["runs"], 100.0
    ).round(2)
    result["balls_per_wicket"] = base.safe_divide(result["legal_balls"], result["wickets"]).round(2)
    return result


def regular_deliveries(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Drop super overs."""
    return deliveries[~deliveries["is_super_over_innings"].fillna(False).astype(bool)].copy()


def phase_summary(deliveries: pd.DataFrame) -> pd.DataFrame:
    """League-wide output per phase, with each phase's share of the innings."""
    df = regular_deliveries(deliveries)
    result = _phase_block(df, ["phase", "phase_order"]).sort_values("phase_order")

    result["share_of_runs_pct"] = (
        result["runs"] / result["runs"].sum() * 100
    ).round(2)
    result["share_of_balls_pct"] = (
        result["legal_balls"] / result["legal_balls"].sum() * 100
    ).round(2)
    result["share_of_wickets_pct"] = (
        result["wickets"] / result["wickets"].sum() * 100
    ).round(2)
    return result.reset_index(drop=True)


def phase_by_season(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Phase output per season, so trends within a phase are visible."""
    df = regular_deliveries(deliveries)
    return _phase_block(df, ["season", "phase", "phase_order"]).sort_values(
        ["season", "phase_order"]
    ).reset_index(drop=True)


def run_phase_analysis() -> dict[str, pd.DataFrame]:
    """Build and persist the phase tables."""
    config.ensure_directories()
    deliveries = base.load_enriched()

    league = phase_summary(deliveries)
    by_season = phase_by_season(deliveries)

    write_csv(league, config.OUTPUT_DIR / "phase_summary.csv")
    write_csv(by_season, config.OUTPUT_DIR / "phase_by_season.csv")

    logger.info("phase_summary.csv   : %s phases", f"{len(league):,}")
    logger.info("phase_by_season.csv : %s rows", f"{len(by_season):,}")
    for row in league.itertuples():
        logger.info("  %-10s : RR %.2f, %s wickets, %.1f%% of runs",
                    row.phase, row.run_rate, f"{row.wickets:,}", row.share_of_runs_pct)
    return {"phase_summary.csv": league, "phase_by_season.csv": by_season}


if __name__ == "__main__":
    run_phase_analysis()
