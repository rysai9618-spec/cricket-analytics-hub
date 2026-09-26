"""Shared loading and aggregation for the analysis modules.

Every metric module needs the same building blocks, so they live here rather
than being copied seven times:

* loaders for the enriched deliveries, matches, squads and player dimension
* safe division and cricket over notation
* one-row-per-batter-per-innings and one-row-per-bowler-per-innings tables
* one-row-per-team-per-innings table

The innings tables are the foundation of every batting and bowling metric, so
they are built once, carefully, and reused.

An innings only counts for a batter if they actually came to the crease, so the
innings table is built from the union of batters, non-strikers and dismissed
players - a batter run out at the non-striker's end without facing a ball still
played an innings, and a batter who faced no balls still has an innings.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import read_csv


# --------------------------------------------------------------------------
# Loaders
# --------------------------------------------------------------------------

def load_enriched() -> pd.DataFrame:
    """Load the feature-engineered delivery table."""
    return read_csv(config.ENRICHED_DELIVERIES_PATH, dtype={"match_id": str})


def load_matches() -> pd.DataFrame:
    """Load the cleaned match table."""
    return read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})


def load_squads() -> pd.DataFrame:
    """Load the cleaned squad (playing XI) table."""
    return read_csv(config.CLEANED_SQUADS_PATH, dtype={"match_id": str})


def load_players() -> pd.DataFrame:
    """Load the player dimension."""
    return read_csv(config.PLAYERS_DIM_PATH, dtype={"person_id": str})


def player_name_map() -> pd.Series:
    """Return a ``person_id -> display name`` mapping."""
    players = load_players()
    return players.set_index("person_id")["player_name"]


def attach_player_name(df: pd.DataFrame, id_col: str, out_col: str,
                       names: pd.Series | None = None) -> pd.DataFrame:
    """Add a display-name column for a person-id column."""
    names = player_name_map() if names is None else names
    df[out_col] = df[id_col].map(names)
    return df


# --------------------------------------------------------------------------
# Small numeric helpers
# --------------------------------------------------------------------------

def safe_divide(numerator, denominator, scale: float = 1.0):
    """Divide, returning NaN instead of raising or inventing infinity.

    Used for every rate metric: batting average is undefined with no
    dismissals, economy is undefined with no balls bowled, and so on. Returning
    NaN keeps those honest rather than showing 0 or infinity.
    """
    numerator = pd.Series(numerator) if not isinstance(numerator, pd.Series) else numerator
    denominator = pd.Series(denominator) if not isinstance(denominator, pd.Series) else denominator
    result = numerator.astype("float64") / denominator.astype("float64").replace(0, np.nan)
    return result * scale


def balls_to_overs(balls) -> float:
    """Convert a legal-ball count to cricket over notation (7 balls -> 1.1)."""
    balls = pd.Series(balls) if not isinstance(balls, pd.Series) else balls
    complete = (balls // 6).astype("Int64")
    remainder = (balls % 6).astype("Int64")
    return (complete + remainder / 10).astype("float64")


def overs_decimal(balls) -> float:
    """Convert a legal-ball count to decimal overs (7 balls -> 1.167), for rates."""
    balls = pd.Series(balls) if not isinstance(balls, pd.Series) else balls
    return balls.astype("float64") / 6.0


# --------------------------------------------------------------------------
# Innings-level tables
# --------------------------------------------------------------------------

def batting_position_map(df: pd.DataFrame) -> pd.DataFrame:
    """Order in which each player came to the crease, per innings.

    The striker on the first delivery is position 1 and the non-striker is
    position 2, so the two appearances are ordered within each delivery rather
    than left tied. Built from batter *and* non-striker appearances so that a
    batter who never faced a ball still gets a position.
    """
    striker = df[["match_id", "innings_no", "delivery_seq", "batter_id"]].rename(
        columns={"batter_id": "player_id"}
    )
    striker["order_key"] = striker["delivery_seq"] * 2

    non_striker = df[["match_id", "innings_no", "delivery_seq", "non_striker_id"]].rename(
        columns={"non_striker_id": "player_id"}
    )
    non_striker["order_key"] = non_striker["delivery_seq"] * 2 + 1

    appearances = pd.concat([striker, non_striker], ignore_index=True).dropna(
        subset=["player_id"]
    )
    first_seen = appearances.groupby(
        ["match_id", "innings_no", "player_id"], as_index=False
    )["order_key"].min()
    first_seen["batting_position"] = (
        first_seen.groupby(["match_id", "innings_no"])["order_key"]
        .rank(method="first")
        .astype("Int64")
    )
    return first_seen[["match_id", "innings_no", "player_id", "batting_position"]]


def _innings_context(df: pd.DataFrame) -> pd.DataFrame:
    """Columns that are constant within a (match, innings)."""
    return df.groupby(["match_id", "innings_no"], as_index=False).agg(
        season=("season", "first"),
        match_date=("match_date", "first"),
        venue=("venue", "first"),
        batting_team=("batting_team", "first"),
        bowling_team=("bowling_team", "first"),
        is_chase=("is_chase", "first"),
        is_super_over=("is_super_over_innings", "first"),
        is_no_result=("is_no_result", "first"),
        innings_total=("runs_total", "sum"),
        innings_wickets=("is_batter_dismissal", "sum"),
        innings_legal_balls=("is_legal_delivery", "sum"),
    )


def batting_innings_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per batter per innings, including innings with no balls faced."""
    appearances = pd.concat(
        [
            df[["match_id", "innings_no", "batter_id"]].rename(columns={"batter_id": "player_id"}),
            df[["match_id", "innings_no", "non_striker_id"]].rename(columns={"non_striker_id": "player_id"}),
            df[["match_id", "innings_no", "player_out_id"]].rename(columns={"player_out_id": "player_id"}),
        ],
        ignore_index=True,
    ).dropna(subset=["player_id"]).drop_duplicates()

    batting = df.groupby(["match_id", "innings_no", "batter_id"], as_index=False).agg(
        runs=("runs_off_bat", "sum"),
        balls_faced=("is_ball_faced", "sum"),
        fours=("is_boundary_4", "sum"),
        sixes=("is_boundary_6", "sum"),
        dot_balls=("is_batter_dot", "sum"),
    ).rename(columns={"batter_id": "player_id"})

    dismissals = (
        df[df["is_batter_dismissal"]]
        .groupby(["match_id", "innings_no", "player_out_id"], as_index=False)
        .size()
        .rename(columns={"player_out_id": "player_id", "size": "dismissals"})
    )

    result = (
        appearances.merge(_innings_context(df), on=["match_id", "innings_no"], how="left")
        .merge(batting_position_map(df), on=["match_id", "innings_no", "player_id"], how="left")
        .merge(batting, on=["match_id", "innings_no", "player_id"], how="left")
        .merge(dismissals, on=["match_id", "innings_no", "player_id"], how="left")
    )

    for column in ("runs", "balls_faced", "fours", "sixes", "dot_balls"):
        result[column] = result[column].fillna(0).astype("int64")
    result["dismissals"] = result["dismissals"].fillna(0).astype("int64")
    result["is_out"] = result["dismissals"].gt(0)
    result = attach_player_name(result, "player_id", "batter")
    return result


def bowling_innings_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per bowler per innings, including maidens."""
    bowling = df.groupby(["match_id", "innings_no", "bowler_id"], as_index=False).agg(
        balls=("is_legal_delivery", "sum"),
        runs_conceded=("bowler_runs", "sum"),
        wickets=("is_bowler_wicket", "sum"),
        dot_balls=("is_dot_ball", "sum"),
        fours_conceded=("is_boundary_4", "sum"),
        sixes_conceded=("is_boundary_6", "sum"),
        wides=("wides", "sum"),
        noballs=("noballs", "sum"),
    ).rename(columns={"bowler_id": "player_id"})

    # A maiden is a complete over (6 legal balls) costing nothing.
    over_stats = df.groupby(
        ["match_id", "innings_no", "bowler_id", "over_no"], as_index=False
    ).agg(legal=("is_legal_delivery", "sum"), conceded=("bowler_runs", "sum"))
    maidens = (
        over_stats[over_stats["legal"].eq(6) & over_stats["conceded"].eq(0)]
        .groupby(["match_id", "innings_no", "bowler_id"], as_index=False)
        .size()
        .rename(columns={"bowler_id": "player_id", "size": "maidens"})
    )

    result = (
        bowling.merge(_innings_context(df), on=["match_id", "innings_no"], how="left")
        .merge(maidens, on=["match_id", "innings_no", "player_id"], how="left")
    )
    result["maidens"] = result["maidens"].fillna(0).astype("int64")
    result["is_super_over"] = result["is_super_over"].fillna(False)
    return attach_player_name(result, "player_id", "bowler")


def team_innings_table(df: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    """One row per team per innings, joined to the match outcome.

    Super-over innings are excluded: a one-over innings is not comparable with a
    regulation one and would otherwise distort scoring averages and inflate the
    chasing side of the batting-first vs chasing split.
    """
    context = _innings_context(df).rename(
        columns={
            "batting_team": "team",
            "bowling_team": "opponent",
            "innings_total": "runs",
            "innings_wickets": "wickets",
            "innings_legal_balls": "legal_balls",
        }
    )
    # `is_no_result` already comes from the innings context, so it is not repeated
    # here - duplicating it would make the merge produce _x/_y columns.
    match_context = matches[
        ["match_id", "city", "winner", "is_tie", "team1", "team2",
         "win_by_runs", "win_by_wickets", "method", "toss_winner", "toss_decision"]
    ]
    result = context.merge(match_context, on="match_id", how="left")
    result = result[~result["is_super_over"].fillna(False).astype(bool)].copy()
    result["run_rate"] = safe_divide(result["runs"], result["legal_balls"], 6.0)
    result["won"] = result["winner"].eq(result["team"])
    result["batting_first"] = result["innings_no"].eq(1)
    return result
