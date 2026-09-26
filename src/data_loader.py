"""Load raw Cricsheet IPL JSON files into flat, analysis-ready tables.

Input : data/raw/ipl_json/*.json   (one file per match, never modified)
Output: data/interim/matches_raw.csv
        data/interim/deliveries_raw.csv
        data/interim/squads_raw.csv

This module only *flattens* the JSON. It makes no cleaning decisions - no
renaming, no filtering, no de-duplication. Everything factual that Cricsheet
records is carried through so that the cleaning layer has full evidence to work
from.

Key structural facts established by inspecting the raw data:

* ``delivery["actual_delivery"]`` is an ``"over.ball"`` string where the over is
  0-indexed and the ball number counts **legal deliveries only** - an illegal
  delivery repeats the previous ball number. ``(over, ball)`` is therefore not
  unique, so ``delivery_seq`` (position within the innings) is the real key.
* ``info["season"]`` is inconsistent (``"2007/08"``, ``2009``, ``"2020/21"``,
  and ``"2012"`` alongside ``2012``). The reliable season is the year of the
  first match date, so this loader keeps the raw value as ``season_raw`` and
  leaves normalisation to the cleaning layer.
* ``outcome`` appears in four shapes. Tied matches carry ``eliminator`` (the
  super-over winner) instead of ``winner``, and no-results carry neither.
* ``info["registry"]["people"]`` maps each display name to a stable person id,
  which is how inconsistent player names get resolved downstream.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger

logger = get_logger("loader")

MATCH_COLUMNS = [
    "match_id", "season_raw", "match_date", "city", "venue",
    "team1", "team2", "toss_winner", "toss_decision",
    "outcome_winner", "outcome_eliminator", "outcome_result",
    "win_by_runs", "win_by_wickets", "method", "player_of_match",
    "event_name", "event_match_number", "balls_per_over", "overs_limit",
    "team_type", "gender", "match_type", "innings_count",
    "has_super_over", "has_absent_hurt", "has_miscounted_overs",
]

DELIVERY_COLUMNS = [
    "match_id", "innings_no", "innings_team", "is_super_over_innings", "target",
    "over_no", "ball_in_over", "delivery_seq",
    "batter", "bowler", "non_striker",
    "runs_batter", "runs_extras", "runs_total",
    "wides", "noballs", "byes", "legbyes", "penalty",
    "is_wicket", "wicket_kind", "player_out", "fielder_1", "fielder_2",
    "n_wickets", "has_review",
]

SQUAD_COLUMNS = ["match_id", "team", "player_name", "person_id"]


def _first(value: Any, default: Any = None) -> Any:
    """Return the first element of a list, or the value itself."""
    if isinstance(value, list):
        return value[0] if value else default
    return value if value is not None else default


def _parse_delivery_ball(actual_delivery: Any, over_index: Any) -> tuple[int | None, int | None, bool]:
    """Split ``"over.ball"`` into 1-based over and ball numbers.

    Returns ``(over_no, ball_in_over, was_malformed)``.
    """
    if isinstance(actual_delivery, str) and "." in actual_delivery:
        over_part, ball_part = actual_delivery.split(".", 1)
        try:
            return int(over_part) + 1, int(ball_part), False
        except ValueError:
            pass
    fallback_over = (over_index + 1) if isinstance(over_index, int) else None
    return fallback_over, None, True


def parse_match(match: dict, match_id: str) -> tuple[dict, list[dict], list[dict], list[str]]:
    """Flatten one Cricsheet match into a match row, delivery rows and squad rows."""
    info = match.get("info") or {}
    innings = match.get("innings") or []
    outcome = info.get("outcome") or {}
    toss = info.get("toss") or {}
    event = info.get("event") or {}
    win_by = outcome.get("by") or {}
    teams = info.get("teams") or []
    issues: list[str] = []

    match_row = {
        "match_id": match_id,
        "season_raw": info.get("season"),
        "match_date": _first(info.get("dates")),
        "city": info.get("city"),
        "venue": info.get("venue"),
        "team1": teams[0] if len(teams) > 0 else None,
        "team2": teams[1] if len(teams) > 1 else None,
        "toss_winner": toss.get("winner"),
        "toss_decision": toss.get("decision"),
        "outcome_winner": outcome.get("winner"),
        "outcome_eliminator": outcome.get("eliminator"),
        "outcome_result": outcome.get("result"),
        "win_by_runs": win_by.get("runs"),
        "win_by_wickets": win_by.get("wickets"),
        "method": outcome.get("method"),
        "player_of_match": "; ".join(info.get("player_of_match") or []) or None,
        "event_name": event.get("name"),
        "event_match_number": event.get("match_number"),
        "balls_per_over": info.get("balls_per_over"),
        "overs_limit": info.get("overs"),
        "team_type": info.get("team_type"),
        "gender": info.get("gender"),
        "match_type": info.get("match_type"),
        "innings_count": len(innings),
        "has_super_over": any(block.get("super_over") for block in innings),
        "has_absent_hurt": any("absent_hurt" in block for block in innings),
        "has_miscounted_overs": any("miscounted_overs" in block for block in innings),
    }

    if not teams:
        issues.append("match has no teams listed")
    if not info.get("dates"):
        issues.append("match has no date")
    if not innings:
        issues.append("match has no innings")

    delivery_rows: list[dict] = []
    malformed_balls = 0

    for innings_index, block in enumerate(innings):
        sequence = 0
        for over_block in block.get("overs") or []:
            for delivery in over_block.get("deliveries") or []:
                sequence += 1
                over_no, ball_in_over, malformed = _parse_delivery_ball(
                    delivery.get("actual_delivery"), over_block.get("over")
                )
                if malformed:
                    malformed_balls += 1

                runs = delivery.get("runs") or {}
                extras = delivery.get("extras") or {}
                wickets = delivery.get("wickets") or []
                primary_wicket = wickets[0] if wickets else {}
                fielders = primary_wicket.get("fielders") or []

                delivery_rows.append({
                    "match_id": match_id,
                    "innings_no": innings_index + 1,
                    "innings_team": block.get("team"),
                    "is_super_over_innings": bool(block.get("super_over")),
                    "target": block.get("target"),
                    "over_no": over_no,
                    "ball_in_over": ball_in_over,
                    "delivery_seq": sequence,
                    "batter": delivery.get("batter"),
                    "bowler": delivery.get("bowler"),
                    "non_striker": delivery.get("non_striker"),
                    "runs_batter": runs.get("batter", 0),
                    "runs_extras": runs.get("extras", 0),
                    "runs_total": runs.get("total", 0),
                    "wides": extras.get("wides", 0),
                    "noballs": extras.get("noballs", 0),
                    "byes": extras.get("byes", 0),
                    "legbyes": extras.get("legbyes", 0),
                    "penalty": extras.get("penalty", 0),
                    "is_wicket": bool(wickets),
                    "wicket_kind": primary_wicket.get("kind"),
                    "player_out": primary_wicket.get("player_out"),
                    "fielder_1": fielders[0].get("name") if len(fielders) > 0 else None,
                    "fielder_2": fielders[1].get("name") if len(fielders) > 1 else None,
                    "n_wickets": len(wickets),
                    "has_review": "review" in delivery,
                })

    if malformed_balls:
        issues.append(f"{malformed_balls} deliveries without a parseable actual_delivery")

    # Squad rows: who was in each XI. This is the only correct source for a
    # player's "matches played", so it is captured rather than inferred.
    registry = ((info.get("registry") or {}).get("people")) or {}
    squad_rows = [
        {
            "match_id": match_id,
            "team": team,
            "player_name": name,
            "person_id": registry.get(name),
        }
        for team, squad in (info.get("players") or {}).items()
        for name in squad
    ]

    return match_row, delivery_rows, squad_rows, issues


def load_raw_tables(json_dir: Path | None = None, limit: int | None = None):
    """Parse every match file and return the three raw tables plus diagnostics."""
    json_dir = json_dir or config.RAW_JSON_DIR
    match_files = sorted(json_dir.glob("*.json"))
    if limit:
        match_files = match_files[:limit]
    if not match_files:
        raise FileNotFoundError(
            f"No match files found in {json_dir}. Run: python scripts/download_data.py"
        )

    logger.info("Parsing %s match files from %s", f"{len(match_files):,}", json_dir)

    match_rows: list[dict] = []
    delivery_rows: list[dict] = []
    squad_rows: list[dict] = []
    all_issues: list[str] = []
    person_names: defaultdict[str, Counter] = defaultdict(Counter)
    person_matches: Counter = Counter()

    for path in match_files:
        try:
            with open(path, encoding="utf-8") as handle:
                match = json.load(handle)
        except (json.JSONDecodeError, OSError) as error:
            all_issues.append(f"{path.name}: unreadable ({error})")
            continue

        match_row, match_deliveries, match_squads, issues = parse_match(match, path.stem)
        match_rows.append(match_row)
        delivery_rows.extend(match_deliveries)
        squad_rows.extend(match_squads)
        all_issues.extend(f"{path.stem}: {issue}" for issue in issues)

        # Registry: a person id may appear under several display names.
        registry = ((match.get("info") or {}).get("registry") or {}).get("people") or {}
        for name, person_id in registry.items():
            person_names[person_id][name] += 1
        for person_id in registry.values():
            person_matches[person_id] += 1

    matches_df = pd.DataFrame(match_rows, columns=MATCH_COLUMNS)
    deliveries_df = pd.DataFrame(delivery_rows, columns=DELIVERY_COLUMNS)
    squads_df = pd.DataFrame(squad_rows, columns=SQUAD_COLUMNS)

    players_df = pd.DataFrame(
        [
            {
                "person_id": person_id,
                "player_name": names.most_common(1)[0][0],
                "n_name_variants": len(names),
                "n_matches": person_matches[person_id],
            }
            for person_id, names in person_names.items()
        ]
    ).sort_values("player_name").reset_index(drop=True)

    diagnostics = {
        "files": len(match_files),
        "matches": len(matches_df),
        "deliveries": len(deliveries_df),
        "squads": len(squads_df),
        "players": len(players_df),
        "issues": all_issues,
        "people_with_multiple_names": int((players_df["n_name_variants"] > 1).sum()),
    }
    return matches_df, deliveries_df, squads_df, players_df, diagnostics


def run_loader() -> dict:
    """Parse the raw JSON files and write the interim tables."""
    config.ensure_directories()
    matches, deliveries, squads, players, diagnostics = load_raw_tables()

    from src.utils import write_csv

    write_csv(matches, config.MATCHES_RAW_PATH)
    write_csv(deliveries, config.DELIVERIES_RAW_PATH)
    write_csv(squads, config.SQUADS_RAW_PATH)

    logger.info("matches_raw.csv     : %s rows", f"{len(matches):,}")
    logger.info("deliveries_raw.csv  : %s rows", f"{len(deliveries):,}")
    logger.info("squads_raw.csv      : %s rows", f"{len(squads):,}")
    logger.info("distinct people     : %s (%s appear under >1 display name)",
                f"{len(players):,}", diagnostics["people_with_multiple_names"])
    logger.info("parse issues        : %s", len(diagnostics["issues"]))
    for issue in diagnostics["issues"][:10]:
        logger.warning("  %s", issue)
    return diagnostics


if __name__ == "__main__":
    run_loader()
