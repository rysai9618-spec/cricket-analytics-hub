"""Feature engineering: derive the analysis features used by every metric module.

Input : data/processed/cleaned_deliveries.csv
Output: data/processed/deliveries_enriched.csv

Adds:
* ``phase`` - Powerplay (overs 1-6), Middle (7-15), Death (16-20)
* ``batting_position`` - the order in which each batter came to the crease
* running totals inside an innings (runs, wickets, legal balls)
* ``is_boundary`` and the batter-centric ``is_batter_dot``

The distinction between a *bowler's* dot ball and a *batter's* dot ball matters:
``is_dot_ball`` (from cleaning) is a legal delivery conceding no runs to anyone,
which is the bowler's view. ``is_batter_dot`` is a ball the batter faced and
scored nothing off, which is the batting view - a delivery that went for byes
counts for the bowler but not against the batter.

Usage
-----
    python -m src.feature_engineering
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger, read_csv, write_csv

logger = get_logger("features")

PHASE_ORDER = {"Powerplay": 1, "Middle": 2, "Death": 3}


def add_phase(df: pd.DataFrame) -> pd.DataFrame:
    """Assign the standard T20 phase from the over number."""
    conditions = [
        df["over_no"].between(low, high)
        for low, high in config.PHASE_BOUNDARIES.values()
    ]
    df["phase"] = np.select(conditions, list(config.PHASE_BOUNDARIES.keys()), default="Unknown")
    df["phase_order"] = df["phase"].map(PHASE_ORDER).astype("Int64")
    return df


def add_batting_position(df: pd.DataFrame) -> pd.DataFrame:
    """Attach each batter's position in the order to every delivery they faced.

    The ranking logic lives in ``analysis_base.batting_position_map`` so the
    delivery-level and innings-level views can never disagree.
    """
    from src.analysis_base import batting_position_map

    return df.merge(
        batting_position_map(df),
        left_on=["match_id", "innings_no", "batter_id"],
        right_on=["match_id", "innings_no", "player_id"],
        how="left",
    ).drop(columns=["player_id"])


def add_running_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Cumulative runs, wickets and legal balls within each innings."""
    df = df.sort_values(["match_id", "innings_no", "delivery_seq"]).copy()
    grouped = df.groupby(["match_id", "innings_no"], sort=False)
    df["innings_runs_to_date"] = grouped["runs_total"].cumsum()
    df["innings_wickets_to_date"] = grouped["is_batter_dismissal"].cumsum()
    df["innings_legal_balls_to_date"] = grouped["is_legal_delivery"].cumsum()

    # Runs conceded in the current over, broadcast back to each delivery.
    over_group = df.groupby(["match_id", "innings_no", "over_no"], sort=False)
    df["over_runs"] = over_group["runs_total"].transform("sum")
    df["over_wickets"] = over_group["is_batter_dismissal"].transform("sum")
    return df


def build_enriched(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Apply every feature step and return the enriched delivery table."""
    df = deliveries.copy()
    df = add_phase(df)
    df = add_batting_position(df)
    df = add_running_totals(df)

    df["is_boundary"] = df["is_boundary_4"] | df["is_boundary_6"]
    # Batter's view of a dot ball: faced it and scored nothing off the bat.
    df["is_batter_dot"] = df["is_ball_faced"] & df["runs_off_bat"].eq(0)
    df["is_chase"] = df["innings_no"].eq(2)
    return df


def run_feature_engineering() -> pd.DataFrame:
    """Build and persist the enriched delivery table."""
    config.ensure_directories()
    deliveries = read_csv(config.CLEANED_DELIVERIES_PATH, dtype={"match_id": str})
    enriched = build_enriched(deliveries)
    write_csv(enriched, config.ENRICHED_DELIVERIES_PATH)

    phase_mix = enriched["phase"].value_counts()
    logger.info("deliveries_enriched.csv : %s rows x %s cols",
                f"{len(enriched):,}", enriched.shape[1])
    for phase in config.PHASE_BOUNDARIES:
        logger.info("  %-10s : %s deliveries", phase, f"{int(phase_mix.get(phase, 0)):,}")
    logger.info("batting positions assigned : %s",
                f"{int(enriched['batting_position'].notna().sum()):,}")
    return enriched


if __name__ == "__main__":
    run_feature_engineering()
