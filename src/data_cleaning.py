"""Clean the raw Cricsheet tables into validated, analysis-ready datasets.

Input : data/interim/{matches_raw,deliveries_raw,squads_raw}.csv
Output: data/processed/cleaned_matches.csv
        data/processed/cleaned_deliveries.csv
        data/processed/cleaned_squads.csv
        data/processed/players.csv
        reports/cleaning_log.md

Every decision taken here is recorded, with counts, in the cleaning log. The raw
data is never modified - this module only reads from data/interim and writes to
data/processed.

Cricket-correctness rules applied
---------------------------------
* A delivery is **legal** unless it is a wide or a no-ball. Byes and leg-byes are
  legal deliveries.
* A batter **faces** a ball unless it is a wide. A no-ball does count as a ball
  faced (the batter can score or be dismissed off it).
* **Bowler runs conceded** = runs off the bat + wides + no-balls. Byes and
  leg-byes are not charged to the bowler.
* **Batter dismissals** (batting average denominator) = every dismissal kind
  except "retired hurt"/"retired not out".
* **Bowler-credited wickets** = bowled, caught, lbw, stumped, hit wicket,
  caught and bowled. Run outs and retirements are excluded.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.mappings import canonical_city, canonical_team, canonical_venue
from src.utils import get_logger, read_csv, write_csv

logger = get_logger("cleaning")


# --------------------------------------------------------------------------
# Cleaning log
# --------------------------------------------------------------------------

class CleaningLog:
    """Collects cleaning decisions and validation counts, and renders Markdown."""

    def __init__(self) -> None:
        self.entries: list[tuple[str, str, str]] = []
        self.counters: Counter[str] = Counter()

    def add(self, section: str, decision: str, detail: str = "") -> None:
        self.entries.append((section, decision, detail))

    def count(self, key: str, amount: int = 1) -> None:
        # Register the key even when the count is zero: a validation check that
        # found nothing is a result worth showing, not something to hide.
        self.counters.setdefault(key, 0)
        if amount:
            self.counters[key] += int(amount)

    def render(self, headline: dict[str, str]) -> str:
        lines = [
            "# Data Cleaning Log\n",
            "Every decision applied by `src/data_cleaning.py`, with the counts that "
            "justified it. Raw data is never modified.\n",
            "\n## Row counts\n",
            "| Table | Rows |",
            "| --- | --- |",
        ]
        for label, value in headline.items():
            lines.append(f"| {label} | {value} |")

        sections: dict[str, list[tuple[str, str]]] = {}
        for section, decision, detail in self.entries:
            sections.setdefault(section, []).append((decision, detail))

        for section, items in sections.items():
            lines.append(f"\n## {section}\n")
            for decision, detail in items:
                lines.append(f"- **{decision}**" + (f" — {detail}" if detail else ""))

        lines.append("\n## Validation counters\n")
        lines.append("| Check | Count |")
        lines.append("| --- | --- |")
        for key in sorted(self.counters):
            lines.append(f"| `{key}` | {self.counters[key]:,} |")
        lines.append("")
        return "\n".join(lines)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def season_year_from_label(value) -> int | None:
    """Best-effort season year from Cricsheet's inconsistent season label."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text:
        return None
    part = text.split("/")[-1].strip()
    if not part.isdigit():
        return None
    year = int(part)
    return year + 2000 if year < 100 else year


def _build_person_lookup(squads: pd.DataFrame) -> dict[tuple[str, str], str]:
    """Map ``(match_id, display_name) -> person_id``.

    Built per match, which is what makes an ambiguous display name such as
    "Harmeet Singh" (two different people) resolvable without guessing.
    """
    return {
        (str(match_id), name): person_id
        for match_id, name, person_id in zip(
            squads["match_id"], squads["player_name"], squads["person_id"]
        )
    }


def _resolve_person_ids(
    df: pd.DataFrame, name_column: str, lookup: dict[tuple[str, str], str]
) -> pd.Series:
    """Look up person ids for a player-name column, per match."""
    return pd.Series(
        [
            lookup.get((match_id, name)) if isinstance(name, str) else None
            for match_id, name in zip(df["match_id"], df[name_column])
        ],
        index=df.index,
        dtype="object",
    )


# --------------------------------------------------------------------------
# Matches
# --------------------------------------------------------------------------

def clean_matches(raw: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    """Validate and normalise the match table."""
    df = raw.copy()
    df["match_id"] = df["match_id"].astype(str)

    # --- dates and season -------------------------------------------------
    parsed_dates = pd.to_datetime(df["match_date"], errors="coerce", format="ISO8601")
    log.count("matches_unparseable_date", int(parsed_dates.isna().sum()))
    df["match_date"] = parsed_dates

    # Season comes from the calendar year of the match. The raw label is kept and
    # cross-checked, because Cricsheet's labels are inconsistent ("2007/08" vs
    # 2009, and the 2020/21 season was played inside calendar 2020).
    df["season"] = df["match_date"].dt.year.astype("Int64")
    label_year = df["season_raw"].map(season_year_from_label)
    disagreement = label_year.notna() & (label_year != df["season"])
    log.count("matches_season_label_disagrees_with_date", int(disagreement.sum()))
    if disagreement.any():
        examples = (
            df.loc[disagreement, ["season_raw", "season"]]
            .drop_duplicates()
            .sort_values("season")
        )
        detail = ", ".join(
            f"{row.season_raw} -> {int(row.season)}" for row in examples.itertuples()
        )
        log.add(
            "Matches",
            "season taken from the match date's calendar year",
            f"the raw season label disagrees in {int(disagreement.sum())} matches "
            f"({detail}); the date is authoritative",
        )
    else:
        log.add("Matches", "season taken from the match date's calendar year",
                "the raw season label agreed in every match")

    # --- teams ------------------------------------------------------------
    df["team1_raw"] = df["team1"]
    df["team2_raw"] = df["team2"]
    for column in ("team1", "team2", "toss_winner"):
        df[column] = df[column].map(canonical_team)
    renamed_teams = int((df["team1"] != df["team1_raw"]).sum()) + int(
        (df["team2"] != df["team2_raw"]).sum()
    )
    log.count("team_name_normalisations", renamed_teams)
    log.add("Matches", "team names mapped to a canonical franchise",
            f"{renamed_teams} team slots renamed (e.g. Delhi Daredevils -> Delhi "
            "Capitals). Defunct clubs (Deccan Chargers, Kochi Tuskers Kerala, "
            "Gujarat Lions) are deliberately kept separate - they are different "
            "clubs, not renames")

    # --- venues and cities ------------------------------------------------
    df["venue_raw"] = df["venue"]
    df["city_raw"] = df["city"]
    canonical_venues, canonical_cities, mapped_flags = [], [], []
    for raw_venue, raw_city in zip(df["venue"], df["city"]):
        venue, city, mapped = canonical_venue(raw_venue)
        canonical_venues.append(venue)
        canonical_cities.append(city if city is not None else canonical_city(raw_city))
        mapped_flags.append(mapped)
    df["venue"] = canonical_venues
    df["city"] = canonical_cities
    df["venue_mapped"] = mapped_flags

    unmapped = int((~df["venue_mapped"]).sum())
    log.count("venues_not_in_alias_map", unmapped)
    log.add(
        "Matches",
        "venues collapsed to a canonical ground",
        f"{len(df) - unmapped} of {len(df)} matches mapped; {unmapped} unmapped. "
        "Cricsheet writes the same ground with city suffixes, area suffixes and "
        "historical names (Wankhede Stadium vs 'Wankhede Stadium, Mumbai'; Feroz "
        "Shah Kotla vs Arun Jaitley Stadium; Subrata Roy Sahara Stadium vs "
        "Maharashtra Cricket Association Stadium)",
    )
    filled_cities = int(df["city_raw"].isna().sum() - df["city"].isna().sum())
    log.count("cities_filled_from_venue", filled_cities)
    log.add("Matches", "missing city filled from the venue's canonical city",
            f"{filled_cities} matches had no city recorded (all Dubai/Sharjah)")

    # --- outcome ----------------------------------------------------------
    # The winner is recorded under the franchise name used on the day, so it must
    # be canonicalised like team1/team2. Without this, a 2010 win by "Delhi
    # Daredevils" never equals the canonical "Delhi Capitals", and the match gets
    # scored as a loss for BOTH sides.
    df["winner"] = (
        df["outcome_winner"].combine_first(df["outcome_eliminator"]).map(canonical_team)
    )
    df["is_tie"] = df["outcome_result"].eq("tie")
    df["is_no_result"] = df["winner"].isna() & ~df["is_tie"]
    df["result_type"] = np.select(
        [df["is_no_result"], df["is_tie"]], ["no_result", "tie"], default="win"
    )

    # Self-check: a winner must be one of the two teams, otherwise a win has been
    # silently lost somewhere in the canonicalisation.
    winner_matches_a_team = (
        df["winner"].isna() | df["winner"].eq(df["team1"]) | df["winner"].eq(df["team2"])
    )
    log.count("winners_not_matching_either_team", int((~winner_matches_a_team).sum()))
    log.count("matches_tie", int(df["is_tie"].sum()))
    log.count("matches_no_result", int(df["is_no_result"].sum()))
    log.add(
        "Matches",
        "tied matches credited to the super-over winner",
        f"{int(df['is_tie'].sum())} tied matches carry `outcome.eliminator`; that "
        "winner is used (standard IPL record) while `is_tie` keeps the tie visible",
    )
    log.add("Matches", "no-result matches flagged, winner left null",
            f"{int(df['is_no_result'].sum())} matches had no winner; they are kept "
            "but must be excluded from win-percentage denominators")

    # --- structural flags -------------------------------------------------
    log.count("matches_with_super_over", int(df["has_super_over"].sum()))
    log.count("matches_curtailed_single_innings", int(df["innings_count"].eq(1).sum()))
    log.count("matches_with_absent_hurt_player", int(df["has_absent_hurt"].sum()))
    log.count("matches_with_miscounted_overs", int(df["has_miscounted_overs"].sum()))
    log.add(
        "Matches",
        "super overs, curtailed and flagged matches identified",
        f"{int(df['has_super_over'].sum())} matches contain a super over "
        f"(flagged `has_super_over`); {int(df['innings_count'].eq(1).sum())} matches "
        f"had only one innings bowled; {int(df['has_miscounted_overs'].sum())} "
        "matches are flagged `miscounted_overs` upstream by Cricsheet, so their "
        "over counts are not fully trustworthy",
    )

    df = df.drop(columns=["outcome_winner", "outcome_eliminator", "outcome_result"])
    return df


# --------------------------------------------------------------------------
# Deliveries
# --------------------------------------------------------------------------

def clean_deliveries(
    raw: pd.DataFrame, matches: pd.DataFrame, squads: pd.DataFrame, log: CleaningLog
) -> pd.DataFrame:
    """Validate and enrich the ball-by-ball table."""
    df = raw.copy()
    df["match_id"] = df["match_id"].astype(str)

    # --- duplicates -------------------------------------------------------
    before = len(df)
    df = df.drop_duplicates(subset=["match_id", "innings_no", "delivery_seq"])
    log.count("duplicate_deliveries_removed", before - len(df))
    log.add(
        "Deliveries",
        "duplicates removed on (match_id, innings_no, delivery_seq)",
        f"{before - len(df)} removed. Position within the innings is the natural "
        "key; neither (over, ball) nor the batter/bowler pair is unique because "
        "illegal deliveries repeat the previous ball number",
    )

    # --- match context ----------------------------------------------------
    context = matches[
        ["match_id", "season", "match_date", "venue", "team1", "team2", "is_no_result"]
    ]
    df = df.merge(context, on="match_id", how="left", validate="many_to_one")
    log.count("deliveries_without_match_context", int(df["season"].isna().sum()))

    # --- cricket-correctness flags ---------------------------------------
    df["is_legal_delivery"] = df["wides"].eq(0) & df["noballs"].eq(0)
    df["is_ball_faced"] = df["wides"].eq(0)
    df["runs_off_bat"] = df["runs_batter"]
    df["bowler_runs"] = df["runs_batter"] + df["wides"] + df["noballs"]
    df["is_dot_ball"] = df["is_legal_delivery"] & df["runs_total"].eq(0)
    df["is_boundary_4"] = df["runs_batter"].eq(4)
    df["is_boundary_6"] = df["runs_batter"].eq(6)
    df["is_bowler_wicket"] = df["is_wicket"] & df["wicket_kind"].isin(
        config.BOWLER_WICKET_KINDS
    )
    df["is_batter_dismissal"] = (
        df["is_wicket"]
        & df["wicket_kind"].notna()
        & ~df["wicket_kind"].isin(config.NON_DISMISSAL_KINDS)
    )

    log.add(
        "Deliveries",
        "legal-delivery and ball-faced rules",
        "a delivery is legal unless it is a wide or a no-ball (byes/leg-byes are "
        "legal); a batter faces every delivery except a wide, so a no-ball counts "
        "as a ball faced",
    )
    log.add(
        "Deliveries",
        "bowler runs conceded",
        "runs off the bat + wides + no-balls; byes and leg-byes are not charged to "
        "the bowler",
    )
    log.add(
        "Deliveries",
        "dismissal rules split for batting and bowling",
        f"{len(config.BOWLER_WICKET_KINDS)} wicket kinds are credited to the bowler "
        "(run outs excluded); "
        f"{int(df['is_batter_dismissal'].sum()):,} deliveries are batter dismissals, "
        f"{int(df['is_bowler_wicket'].sum()):,} are bowler-credited wickets",
    )
    log.count("retired_hurt_events", int(df["wicket_kind"].eq("retired hurt").sum()))
    log.count("retired_out_events", int(df["wicket_kind"].eq("retired out").sum()))
    log.add(
        "Deliveries",
        "retirements handled explicitly",
        f"{int(df['wicket_kind'].eq('retired hurt').sum())} 'retired hurt' events do "
        "NOT count as dismissals; "
        f"{int(df['wicket_kind'].eq('retired out').sum())} 'retired out' events do",
    )
    log.count("deliveries_with_multiple_wickets", int(df["n_wickets"].gt(1).sum()))

    # --- validation -------------------------------------------------------
    mismatch = df["runs_total"].ne(df["runs_batter"] + df["runs_extras"])
    log.count("invalid_runs_total_mismatch", int(mismatch.sum()))

    numeric = ["runs_batter", "runs_extras", "runs_total", "wides", "noballs",
               "byes", "legbyes", "penalty"]
    negative = (df[numeric] < 0).any(axis=1)
    log.count("invalid_negative_runs", int(negative.sum()))

    out_of_range_over = ~df["over_no"].between(1, config.REGULATION_OVERS)
    log.count("invalid_over_number", int(out_of_range_over.sum()))

    missing_ball = df["ball_in_over"].isna()
    log.count("missing_ball_number", int(missing_ball.sum()))

    invalid = mismatch | negative | out_of_range_over | missing_ball
    if invalid.any():
        df = df.loc[~invalid].copy()
    log.count("invalid_deliveries_dropped", int(invalid.sum()))
    log.add(
        "Deliveries",
        "invalid deliveries dropped",
        f"{int(invalid.sum())} rows failed validation (runs total != batter + "
        "extras, negative runs, over outside 1-20, or unparseable ball number)",
    )

    # --- teams ------------------------------------------------------------
    df["innings_team"] = df["innings_team"].map(canonical_team)
    df = df.rename(columns={"innings_team": "batting_team"})
    df["bowling_team"] = np.where(
        df["batting_team"].eq(df["team1"]), df["team2"], df["team1"]
    )

    # --- player identity --------------------------------------------------
    lookup = _build_person_lookup(squads)
    for name_column, id_column in (
        ("batter", "batter_id"),
        ("bowler", "bowler_id"),
        ("non_striker", "non_striker_id"),
        ("player_out", "player_out_id"),
    ):
        ids = _resolve_person_ids(df, name_column, lookup)
        df[id_column] = ids
        unresolved = int((df[name_column].notna() & ids.isna()).sum())
        log.count(f"unresolved_person_id_{name_column}", unresolved)

    total_unresolved = sum(
        log.counters[f"unresolved_person_id_{column}"]
        for column in ("batter", "bowler", "non_striker", "player_out")
    )
    if total_unresolved == 0:
        resolution_detail = (
            "every batter, bowler, non-striker and dismissed player resolved to a "
            "person id"
        )
    else:
        resolution_detail = (
            f"{total_unresolved:,} references could not be resolved (substitutes or "
            "players outside the listed XI)"
        )
    log.add(
        "Deliveries",
        "player names resolved to stable person ids",
        "Cricsheet's per-match registry maps each display name to a person id, "
        "which resolves name inconsistencies without guessing. " + resolution_detail,
    )

    log.add(
        "Deliveries",
        "umpire review and replacement metadata not carried forward",
        "the raw feed also carries DRS `review` and `replacements` blocks; neither "
        "is used by any required metric, so they are left in the raw layer only",
    )

    return df


# --------------------------------------------------------------------------
# Squads and players
# --------------------------------------------------------------------------

def clean_squads(raw: pd.DataFrame, matches: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    """Normalise the squad (playing XI) table."""
    df = raw.copy()
    df["match_id"] = df["match_id"].astype(str)
    df["team_raw"] = df["team"]
    df["team"] = df["team"].map(canonical_team)
    df = df.merge(
        matches[["match_id", "season"]], on="match_id", how="left", validate="many_to_one"
    )
    log.count("squad_rows_missing_person_id", int(df["person_id"].isna().sum()))
    log.add(
        "Squads",
        "squad (playing XI) table retained",
        f"{len(df):,} rows. A player's 'matches' count can only be measured from "
        "the XI list, so this table is kept rather than inferred from appearances",
    )
    return df


def build_players(squads: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    """Build the player dimension keyed by Cricsheet person id."""
    name_counts = (
        squads.groupby(["person_id", "player_name"]).size().reset_index(name="n")
    )
    # Canonical display name = the most frequently used variant for that person.
    best_name = (
        name_counts.sort_values(["person_id", "n", "player_name"], ascending=[True, False, True])
        .drop_duplicates("person_id")
        .set_index("person_id")["player_name"]
    )
    variants = (
        name_counts.groupby("person_id")["player_name"]
        .apply(lambda names: "; ".join(sorted(names)))
    )
    matches_played = squads.groupby("person_id")["match_id"].nunique()

    players = pd.DataFrame(
        {
            "person_id": best_name.index,
            "player_name": best_name.values,
            "name_variants": variants.reindex(best_name.index).values,
            "n_squad_appearances": matches_played.reindex(best_name.index).values,
        }
    ).reset_index(drop=True)

    # Disambiguate genuinely duplicate display names (e.g. two "Harmeet Singh").
    duplicated = players["player_name"].duplicated(keep=False)
    if duplicated.any():
        for name, group in players.loc[duplicated].groupby("player_name"):
            for position, index in enumerate(group.sort_values("person_id").index, start=1):
                players.loc[index, "player_name"] = name if position == 1 else f"{name} ({position})"
        log.add(
            "Players",
            "duplicate display names disambiguated by person id",
            f"{int(duplicated.sum())} players shared a display name; a numeric "
            "suffix was added. Grouping by name alone would have merged different "
            "people: 'Harmeet Singh' is two separate players in this dataset",
        )

    multi_named = int(players["name_variants"].str.contains(";").sum())
    log.count("players_with_multiple_name_variants", multi_named)
    log.add(
        "Players",
        "player dimension keyed by person id",
        f"{len(players):,} players built from Cricsheet's registry; {multi_named} "
        "appear under more than one display name (e.g. 'Navdeep Saini' / 'NA Saini', "
        "'S Arora' / 'Salil Arora')",
    )

    return players.sort_values("player_name").reset_index(drop=True)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def run_cleaning() -> dict[str, pd.DataFrame]:
    """Run the full cleaning pipeline and write every output."""
    config.ensure_directories()
    log = CleaningLog()

    matches_raw = read_csv(config.MATCHES_RAW_PATH, dtype={"match_id": str})
    deliveries_raw = read_csv(config.DELIVERIES_RAW_PATH, dtype={"match_id": str})
    squads_raw = read_csv(config.SQUADS_RAW_PATH, dtype={"match_id": str})

    log.add("Sources", "raw data left untouched",
            "read from data/interim/; nothing in data/raw/ is modified")
    log.add("Sources", "dataset scope",
            "men's Indian Premier League, Cricsheet ball-by-ball JSON")

    matches = clean_matches(matches_raw, log)
    squads = clean_squads(squads_raw, matches, log)
    players = build_players(squads_raw, log)
    deliveries = clean_deliveries(deliveries_raw, matches, squads_raw, log)

    write_csv(matches, config.CLEANED_MATCHES_PATH)
    write_csv(deliveries, config.CLEANED_DELIVERIES_PATH)
    write_csv(squads, config.CLEANED_SQUADS_PATH)
    write_csv(players, config.PLAYERS_DIM_PATH)

    headline = {
        "matches_raw.csv": f"{len(matches_raw):,}",
        "deliveries_raw.csv": f"{len(deliveries_raw):,}",
        "squads_raw.csv": f"{len(squads_raw):,}",
        "cleaned_matches.csv": f"{len(matches):,}",
        "cleaned_deliveries.csv": f"{len(deliveries):,}",
        "cleaned_squads.csv": f"{len(squads):,}",
        "players.csv": f"{len(players):,}",
    }
    config.CLEANING_LOG_PATH.write_text(log.render(headline), encoding="utf-8")

    logger.info("cleaned_matches.csv    : %s rows", f"{len(matches):,}")
    logger.info("cleaned_deliveries.csv : %s rows", f"{len(deliveries):,}")
    logger.info("cleaned_squads.csv     : %s rows", f"{len(squads):,}")
    logger.info("players.csv            : %s players", f"{len(players):,}")
    logger.info("cleaning log           : %s", config.CLEANING_LOG_PATH)

    return {
        "matches": matches,
        "deliveries": deliveries,
        "squads": squads,
        "players": players,
        "log": log,
    }


if __name__ == "__main__":
    run_cleaning()
