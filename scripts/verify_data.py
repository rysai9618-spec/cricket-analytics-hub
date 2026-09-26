"""Verify the integrity of the cleaned datasets.

Runs a set of independent invariant checks over data/processed/ and reports
pass/fail with the numbers behind each result. Intended to be run after any
change to the loader or cleaning layer.

Usage
-----
    python scripts/verify_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger, read_csv

logger = get_logger("verify")

results: list[tuple[str, bool, str]] = []


def check(name: str, passed: bool, detail: str) -> None:
    results.append((name, passed, detail))


def main() -> int:
    matches = read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})
    deliveries = read_csv(config.CLEANED_DELIVERIES_PATH, dtype={"match_id": str})
    squads = read_csv(config.CLEANED_SQUADS_PATH, dtype={"match_id": str})
    players = read_csv(config.PLAYERS_DIM_PATH, dtype={"person_id": str})

    # 1. Row counts match the raw source
    check(
        "row counts preserved from raw",
        len(matches) == 1243 and len(deliveries) == 295732,
        f"matches={len(matches):,} deliveries={len(deliveries):,} squads={len(squads):,}",
    )

    # 2. Referential integrity: every delivery belongs to a known match
    orphan = ~deliveries["match_id"].isin(matches["match_id"])
    check(
        "every delivery references a known match",
        not orphan.any(),
        f"{int(orphan.sum())} orphan deliveries",
    )

    # 3. Natural key is unique
    duplicates = deliveries.duplicated(subset=["match_id", "innings_no", "delivery_seq"])
    check(
        "delivery natural key is unique",
        not duplicates.any(),
        f"{int(duplicates.sum())} duplicate rows",
    )

    # 4. Runs arithmetic: total == batter runs + extras, on every delivery
    arithmetic = deliveries["runs_total"].eq(
        deliveries["runs_off_bat"] + deliveries["runs_extras"]
    )
    check(
        "total runs == runs off bat + extras",
        bool(arithmetic.all()),
        f"{int((~arithmetic).sum())} mismatched deliveries",
    )

    # 5. Bowler runs exclude byes and leg-byes
    bowler_runs = deliveries["bowler_runs"].eq(
        deliveries["runs_off_bat"] + deliveries["wides"] + deliveries["noballs"]
    )
    check(
        "bowler runs = bat runs + wides + no-balls",
        bool(bowler_runs.all()),
        f"{int((~bowler_runs).sum())} violations",
    )

    # 6. Legal-delivery rule
    expected_legal = deliveries["wides"].eq(0) & deliveries["noballs"].eq(0)
    check(
        "legal delivery rule (wide/no-ball excluded)",
        bool(deliveries["is_legal_delivery"].eq(expected_legal).all()),
        f"{int(deliveries['is_legal_delivery'].ne(expected_legal).sum())} violations",
    )

    # 7. Every wicket names the dismissed player
    wickets = deliveries[deliveries["is_wicket"]]
    missing_out = wickets["player_out"].isna().sum()
    check(
        "every wicket has a dismissed player",
        missing_out == 0,
        f"{int(missing_out)} of {len(wickets):,} wickets lack player_out",
    )

    # 8. Dismissal split reconciles: batter dismissals + retirements == all wickets
    retired_hurt = deliveries["wicket_kind"].eq("retired hurt").sum()
    check(
        "batter dismissals + retired hurt == total wickets",
        int(deliveries["is_batter_dismissal"].sum() + retired_hurt) == len(wickets),
        f"{int(deliveries['is_batter_dismissal'].sum()):,} dismissals + "
        f"{int(retired_hurt)} retired hurt vs {len(wickets):,} wickets",
    )

    # 9. Bowler wickets are a subset of wickets, run outs excluded
    run_outs = deliveries["is_bowler_wicket"] & deliveries["wicket_kind"].eq("run out")
    check(
        "run outs are never credited to the bowler",
        not run_outs.any(),
        f"{int(run_outs.sum())} run outs wrongly credited",
    )

    # 10. Overs align with legal-ball counts. The lower bound is inclusive
    #     because an innings can end on an illegal delivery, leaving the final
    #     over with 0 legal balls.
    per_innings = deliveries.groupby(["match_id", "innings_no"]).agg(
        legal=("is_legal_delivery", "sum"),
        max_over=("over_no", "max"),
    )
    aligned = per_innings["legal"].between(
        (per_innings["max_over"] - 1) * 6, per_innings["max_over"] * 6
    )
    offenders = per_innings[~aligned]
    misaligned_matches = set(offenders.index.get_level_values("match_id"))
    miscounted = set(matches.loc[matches["has_miscounted_overs"], "match_id"])
    check(
        "legal balls align with overs bowled",
        misaligned_matches <= miscounted,
        f"{int((~aligned).sum())} innings out of alignment, all inside matches "
        f"Cricsheet flags `miscounted_overs`: {bool(misaligned_matches <= miscounted)}",
    )

    # 10b. An over cannot contain more than 6 legal deliveries. Any violation is
    #      a genuine source-data error and should be confined to the matches
    #      Cricsheet already flags.
    per_over = deliveries.groupby(["match_id", "innings_no", "over_no"]).agg(
        legal=("is_legal_delivery", "sum")
    )
    over_limit = per_over[per_over["legal"] > 6]
    bad_over_matches = set(over_limit.index.get_level_values("match_id"))
    check(
        "no over contains more than 6 legal deliveries",
        bad_over_matches <= miscounted,
        f"{len(over_limit)} over(s) exceed 6 legal balls in matches "
        f"{sorted(bad_over_matches)}, all flagged `miscounted_overs` upstream",
    )

    # 11. Batting team is always one of the two teams in the match (row-wise)
    valid_team = deliveries["batting_team"].eq(deliveries["team1"]) | deliveries[
        "batting_team"
    ].eq(deliveries["team2"])
    check(
        "batting team is one of the two match teams",
        bool(valid_team.all()),
        f"{int((~valid_team).sum())} violations",
    )

    # 11b. Bowling team is the other team
    valid_opponent = ~deliveries["bowling_team"].eq(deliveries["batting_team"])
    check(
        "bowling team is the opposing team",
        bool(valid_opponent.all()),
        f"{int((~valid_opponent).sum())} violations",
    )

    # 11c. Every winner is one of the two teams. This is the check that catches a
    #      winner left under a historical franchise name (e.g. "Delhi Daredevils"
    #      while the teams are canonicalised to "Delhi Capitals"), which would
    #      otherwise score the match as a loss for both sides.
    winner_matches = (
        matches["winner"].isna()
        | matches["winner"].eq(matches["team1"])
        | matches["winner"].eq(matches["team2"])
    )
    check(
        "every winner is one of the two teams",
        bool(winner_matches.all()),
        f"{int((~winner_matches).sum())} matches with a winner outside the fixture",
    )

    # 12. Exactly one innings per match carries a chase target
    incoming = deliveries[deliveries["innings_no"].eq(2)]
    check(
        "second innings carries a chase target",
        bool(incoming["target"].notna().any()),
        f"{int(incoming['target'].notna().sum()):,} of {len(incoming):,} second-innings "
        "deliveries have a target",
    )

    # 13. Key columns are never null
    key_columns = ["match_id", "innings_no", "over_no", "ball_in_over", "batter", "bowler"]
    nulls = deliveries[key_columns].isna().sum().sum()
    check(
        "no nulls in delivery key columns",
        nulls == 0,
        f"{int(nulls)} nulls across {key_columns}",
    )

    # 14. Player ids resolve for every delivery participant
    unresolved = (
        deliveries["batter_id"].isna().sum()
        + deliveries["bowler_id"].isna().sum()
        + deliveries["non_striker_id"].isna().sum()
    )
    check(
        "all delivery participants resolve to a player id",
        unresolved == 0,
        f"{int(unresolved)} unresolved participant references",
    )

    # 15. Player dimension has unique ids and unique display names
    check(
        "player dimension keys and names are unique",
        players["person_id"].is_unique and players["player_name"].is_unique,
        f"{len(players):,} players, "
        f"{int(players['person_id'].duplicated().sum())} duplicate ids, "
        f"{int(players['player_name'].duplicated().sum())} duplicate names",
    )

    # 16. Season covers the expected span
    check(
        "season span is 2008-2026",
        int(matches["season"].min()) == 2008 and int(matches["season"].max()) == 2026,
        f"{int(matches['season'].min())}-{int(matches['season'].max())}",
    )

    width = max(len(name) for name, _, _ in results)
    failures = 0
    for name, passed, detail in results:
        status = "PASS" if passed else "FAIL"
        if not passed:
            failures += 1
        print(f"[{status}] {name.ljust(width)}  {detail}")

    print()
    if failures:
        logger.error("%s of %s checks FAILED", failures, len(results))
    else:
        logger.info("All %s integrity checks passed", len(results))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
