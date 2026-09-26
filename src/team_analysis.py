"""Team metrics.

Outputs (data/output/):
    team_summary.csv            record, scoring and win rates
    team_batting_first_vs_chasing.csv
    team_by_season.csv
    team_phase_performance.csv  batting and bowling per phase

Win percentage conventions
--------------------------
Two figures are reported because a super-over result is genuinely ambiguous:

    win_pct             = wins / decided            (decided = matches - no results)
    win_pct_excl_ties   = wins / (decided - ties)

A tied match is credited to its super-over winner, so it counts as a win/loss in
``win_pct``. ``win_pct_excl_ties`` removes those matches entirely, which is the
stricter reading. No-results are excluded from both denominators.

Usage
-----
    python -m src.team_analysis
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

logger = get_logger("teams")

MIN_OVERS_FOR_LOWEST_SCORE = 10  # a 2-run abandoned innings should not be a "record"


def team_match_log(matches: pd.DataFrame) -> pd.DataFrame:
    """One row per team per match (each match appears twice, once per side)."""
    pair = matches[
        ["match_id", "season", "venue", "team1", "team2", "winner",
         "is_tie", "is_no_result", "toss_winner", "toss_decision"]
    ]
    return pd.concat(
        [
            pair.rename(columns={"team1": "team", "team2": "opponent"}),
            pair.rename(columns={"team2": "team", "team1": "opponent"}),
        ],
        ignore_index=True,
    )


def team_record(matches: pd.DataFrame) -> pd.DataFrame:
    """Won/lost/tied/no-result record and win percentages per team."""
    log = team_match_log(matches)
    log["won"] = log["winner"].eq(log["team"])
    log["decided"] = ~log["is_no_result"].astype(bool)
    log["lost"] = log["decided"] & ~log["won"]
    log["tied"] = log["is_tie"].astype(bool)

    record = log.groupby("team", as_index=False).agg(
        matches=("match_id", "nunique"),
        won=("won", "sum"),
        lost=("lost", "sum"),
        tied=("tied", "sum"),
        no_result=("is_no_result", "sum"),
        decided=("decided", "sum"),
    )
    record["win_pct"] = base.safe_divide(record["won"], record["decided"], 100.0).round(2)
    record["win_pct_excl_ties"] = base.safe_divide(
        record["won"], record["decided"] - record["tied"], 100.0
    ).round(2)
    return record


def team_scoring(innings: pd.DataFrame) -> pd.DataFrame:
    """Runs scored and conceded per team."""
    scored = innings.groupby("team", as_index=False).agg(
        innings_batted=("runs", "size"),
        total_runs=("runs", "sum"),
        avg_score=("runs", "mean"),
        highest_score=("runs", "max"),
        avg_run_rate=("run_rate", "mean"),
        wickets_lost=("wickets", "sum"),
        balls_faced=("legal_balls", "sum"),
    )

    # A team concedes whatever its opponent scored in the same match.
    full_innings = innings[innings["legal_balls"] >= MIN_OVERS_FOR_LOWEST_SCORE * 6]
    conceded = innings.groupby("opponent", as_index=False).agg(
        innings_bowled=("runs", "size"),
        runs_conceded=("runs", "sum"),
        balls_bowled=("legal_balls", "sum"),
    )
    lowest = full_innings.groupby("team", as_index=False)["runs"].min().rename(
        columns={"runs": "lowest_score"}
    )

    result = (
        scored.merge(conceded, left_on="team", right_on="opponent", how="left")
        .drop(columns=["opponent"])
        .merge(lowest, on="team", how="left")
    )
    result["avg_conceded"] = base.safe_divide(result["runs_conceded"], result["innings_bowled"])
    result["conceded_run_rate"] = base.safe_divide(result["runs_conceded"], result["balls_bowled"], 6.0)
    for column in ("avg_score", "avg_conceded", "avg_run_rate", "conceded_run_rate"):
        result[column] = result[column].round(2)
    return result


def team_first_vs_chasing(innings: pd.DataFrame) -> pd.DataFrame:
    """Batting-first against chasing performance."""
    frame = innings.copy()
    frame["situation"] = np.where(frame["batting_first"], "Batting first", "Chasing")
    result = frame.groupby(["team", "situation"], as_index=False).agg(
        matches=("match_id", "nunique"),
        innings=("runs", "size"),
        wins=("won", "sum"),
        runs=("runs", "sum"),
        avg_score=("runs", "mean"),
        avg_run_rate=("run_rate", "mean"),
        wickets_lost=("wickets", "sum"),
    )
    result["win_pct"] = base.safe_divide(result["wins"], result["innings"], 100.0).round(2)
    result["avg_score"] = result["avg_score"].round(2)
    result["avg_run_rate"] = result["avg_run_rate"].round(2)
    return result.sort_values(["team", "situation"]).reset_index(drop=True)


def team_by_season(innings: pd.DataFrame) -> pd.DataFrame:
    """Team performance per season."""
    result = innings.groupby(["team", "season"], as_index=False).agg(
        matches=("match_id", "nunique"),
        wins=("won", "sum"),
        runs=("runs", "sum"),
        avg_score=("runs", "mean"),
        avg_run_rate=("run_rate", "mean"),
    )
    result["win_pct"] = base.safe_divide(result["wins"], result["matches"], 100.0).round(2)
    result["avg_score"] = result["avg_score"].round(2)
    result["avg_run_rate"] = result["avg_run_rate"].round(2)
    return result.sort_values(["season", "win_pct"], ascending=[True, False]).reset_index(drop=True)


def team_phase_performance(deliveries: pd.DataFrame) -> pd.DataFrame:
    """Batting and bowling output per team per phase."""
    df = deliveries[~deliveries["is_super_over_innings"].fillna(False).astype(bool)]

    batting = df.groupby(["batting_team", "phase", "phase_order"], as_index=False).agg(
        batting_runs=("runs_off_bat", "sum"),
        batting_balls=("is_ball_faced", "sum"),
        batting_legal_balls=("is_legal_delivery", "sum"),
        wickets_lost=("is_batter_dismissal", "sum"),
        fours=("is_boundary_4", "sum"),
        sixes=("is_boundary_6", "sum"),
        dot_balls=("is_dot_ball", "sum"),
    ).rename(columns={"batting_team": "team"})

    bowling = df.groupby(["bowling_team", "phase"], as_index=False).agg(
        bowling_runs_conceded=("bowler_runs", "sum"),
        bowling_balls=("is_legal_delivery", "sum"),
        wickets_taken=("is_bowler_wicket", "sum"),
    ).rename(columns={"bowling_team": "team"})

    result = batting.merge(bowling, on=["team", "phase"], how="outer")
    result["batting_run_rate"] = base.safe_divide(
        result["batting_runs"], result["batting_legal_balls"], 6.0
    ).round(2)
    result["bowling_economy"] = base.safe_divide(
        result["bowling_runs_conceded"], result["bowling_balls"], 6.0
    ).round(2)
    result["batting_dot_pct"] = base.safe_divide(
        result["dot_balls"], result["batting_balls"], 100.0
    ).round(2)
    return result.sort_values(["team", "phase_order"]).reset_index(drop=True)


def run_team_analysis() -> dict[str, pd.DataFrame]:
    """Build and persist every team table."""
    config.ensure_directories()
    deliveries = base.load_enriched()
    matches = base.load_matches()
    innings = base.team_innings_table(deliveries, matches)

    summary = (
        team_record(matches)
        .merge(team_scoring(innings), on="team", how="left")
        .sort_values("win_pct", ascending=False)
        .reset_index(drop=True)
    )

    tables = {
        "team_summary.csv": summary,
        "team_batting_first_vs_chasing.csv": team_first_vs_chasing(innings),
        "team_by_season.csv": team_by_season(innings),
        "team_phase_performance.csv": team_phase_performance(deliveries),
    }
    for filename, table in tables.items():
        write_csv(table, config.OUTPUT_DIR / filename)
        logger.info("%-38s : %s rows", filename, f"{len(table):,}")

    best = summary.iloc[0]
    logger.info("  best win%% : %s (%.2f%% of %s decided matches)",
                best["team"], best["win_pct"], best["decided"])
    return tables


if __name__ == "__main__":
    run_team_analysis()
