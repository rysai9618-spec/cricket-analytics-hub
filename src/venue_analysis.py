"""Venue metrics and data-driven venue classification.

Outputs (data/output/):
    venue_summary.csv         scoring, wickets and chasing record per ground
    venue_classification.csv  batting-friendly / balanced / bowling-friendly

Classification methodology
--------------------------
No assumptions are made about any ground. Each venue is scored on what actually
happened there:

    relative_score    = venue average 1st-innings score / league median
    relative_run_rate = venue average run rate        / league median
    venue_index       = 0.6 * relative_score + 0.4 * relative_run_rate

The 0.6/0.4 split weights the score level above the scoring speed, because the
first-innings total is the more stable signal.

Venues with at least ``MIN_MATCHES`` matches are then split into **terciles of
their own index** - the top third is batting-friendly, the middle third
balanced, and the bottom third bowling-friendly. Using terciles rather than
fixed cut-offs means the labels are always relative to this dataset and cannot
drift as the data grows. Venues below the match threshold are labelled
"Insufficient sample" rather than guessed at.

Usage
-----
    python -m src.venue_analysis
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

logger = get_logger("venues")

MIN_MATCHES = 10
MIN_OVERS_FOR_LOWEST_SCORE = 10
SCORE_WEIGHT = 0.6
RUN_RATE_WEIGHT = 0.4


def venue_summary(innings: pd.DataFrame) -> pd.DataFrame:
    """Scoring, wickets and chasing record for each canonical venue."""
    first = innings[innings["innings_no"].eq(1)]
    second = innings[innings["innings_no"].eq(2)]
    full = innings[innings["legal_balls"] >= MIN_OVERS_FOR_LOWEST_SCORE * 6]

    summary = innings.groupby(["venue", "city"], as_index=False).agg(
        matches=("match_id", "nunique"),
        innings=("runs", "size"),
        avg_score=("runs", "mean"),
        avg_wickets=("wickets", "mean"),
        avg_run_rate=("run_rate", "mean"),
        highest_score=("runs", "max"),
    )
    summary = summary.merge(
        first.groupby("venue", as_index=False).agg(avg_first_innings=("runs", "mean")),
        on="venue", how="left",
    ).merge(
        second.groupby("venue", as_index=False).agg(avg_second_innings=("runs", "mean")),
        on="venue", how="left",
    ).merge(
        full.groupby("venue", as_index=False).agg(lowest_score=("runs", "min")),
        on="venue", how="left",
    )

    # Chasing win percentage: only decided matches count.
    chase_innings = second[~second["is_no_result"].astype(bool)]
    chasing = chase_innings.groupby("venue", as_index=False).agg(
        chasing_innings=("runs", "size"), chasing_wins=("won", "sum")
    )
    summary = summary.merge(chasing, on="venue", how="left")
    summary["chasing_win_pct"] = base.safe_divide(
        summary["chasing_wins"], summary["chasing_innings"], 100.0
    )

    for column in ("avg_score", "avg_first_innings", "avg_second_innings",
                   "avg_wickets", "avg_run_rate", "chasing_win_pct"):
        summary[column] = summary[column].round(2)
    return summary.sort_values("matches", ascending=False).reset_index(drop=True)


def classify_venues(summary: pd.DataFrame) -> pd.DataFrame:
    """Label venues from their own scoring index, using terciles."""
    league_first = summary["avg_first_innings"].median()
    league_run_rate = summary["avg_run_rate"].median()

    result = summary.copy()
    result["relative_score"] = (result["avg_first_innings"] / league_first).round(4)
    result["relative_run_rate"] = (result["avg_run_rate"] / league_run_rate).round(4)
    result["venue_index"] = (
        SCORE_WEIGHT * result["relative_score"]
        + RUN_RATE_WEIGHT * result["relative_run_rate"]
    ).round(4)

    eligible = result["matches"] >= MIN_MATCHES
    low_cut = result.loc[eligible, "venue_index"].quantile(1 / 3)
    high_cut = result.loc[eligible, "venue_index"].quantile(2 / 3)

    conditions = [
        ~eligible,
        result["venue_index"] >= high_cut,
        result["venue_index"] <= low_cut,
    ]
    result["classification"] = np.select(
        conditions, ["Insufficient sample", "Batting-friendly", "Bowling-friendly"],
        default="Balanced",
    )
    result.attrs["cutoffs"] = {
        "league_median_first_innings": round(float(league_first), 2),
        "league_median_run_rate": round(float(league_run_rate), 3),
        "low_cutoff": round(float(low_cut), 4),
        "high_cutoff": round(float(high_cut), 4),
        "min_matches": MIN_MATCHES,
    }
    return result.sort_values("venue_index", ascending=False).reset_index(drop=True)


def run_venue_analysis() -> dict[str, pd.DataFrame]:
    """Build and persist the venue tables."""
    config.ensure_directories()
    deliveries = base.load_enriched()
    matches = base.load_matches()
    innings = base.team_innings_table(deliveries, matches)

    summary = venue_summary(innings)
    classified = classify_venues(summary)

    write_csv(summary, config.OUTPUT_DIR / "venue_summary.csv")
    write_csv(classified, config.OUTPUT_DIR / "venue_classification.csv")

    cutoffs = classified.attrs["cutoffs"]
    logger.info("venue_summary.csv        : %s venues", f"{len(summary):,}")
    logger.info("venue_classification.csv : %s venues", f"{len(classified):,}")
    logger.info("  league median 1st innings: %s, median run rate: %s",
                cutoffs["league_median_first_innings"], cutoffs["league_median_run_rate"])
    logger.info("  index cut-offs: low <= %s, high >= %s",
                cutoffs["low_cutoff"], cutoffs["high_cutoff"])
    for label, count in classified["classification"].value_counts().items():
        logger.info("  %-20s : %s venues", label, count)

    return {"venue_summary.csv": summary, "venue_classification.csv": classified}


if __name__ == "__main__":
    run_venue_analysis()
