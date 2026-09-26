"""Create the cricket_analytics MySQL database and load every table.

Pipeline position:  data/processed/*.csv  ->  MySQL

Steps
-----
1. connect and create the database if it does not exist
2. run sql/schema.sql (dimensions, facts, aggregate table definitions)
3. load dimensions, then read the surrogate ids back
4. load the facts, resolving business keys to those ids
5. run sql/data_loading.sql to build the aggregate summaries
6. verify row counts and referential integrity

Safety
------
The script rebuilds its OWN tables inside the ``cricket_analytics`` database. It
drops only the tables this project creates - never the database itself - and
only when ``--keep-existing`` is not passed. Credentials come from ``.env``;
see ``.env.example``.

Usage
-----
    python scripts/build_database.py                  # full rebuild
    python scripts/build_database.py --keep-existing  # append to existing tables
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.mappings import CITY_CANONICAL, TEAM_DEFUNCT
from src.utils import get_logger, read_csv

logger = get_logger("database")

# Dropped in this order so foreign keys never block the drop. The tables are
# dropped with FK checks disabled, so order is a belt-and-braces measure.
DROP_ORDER = [
    "fact_deliveries",
    "fact_squads",
    "fact_matches",
    "agg_batting_summary",
    "agg_bowling_summary",
    "dim_team_names",
    "dim_venue_names",
    "dim_players",
    "dim_teams",
    "dim_venues",
]


def _flag(series: pd.Series) -> pd.Series:
    """Convert a column to a non-nullable boolean for TINYINT(1)."""
    return series.fillna(False).astype(bool)


# --------------------------------------------------------------------------
# Connection and SQL helpers
# --------------------------------------------------------------------------

def get_engine(include_database: bool = True):
    """Build a SQLAlchemy engine for the configured server."""
    return create_engine(config.sqlalchemy_url(include_database), pool_pre_ping=True)


def split_sql_statements(script: str) -> list[str]:
    """Split a .sql file into statements.

    Lines beginning with ``--`` and blank lines are ignored. A statement ends at
    a line ending in ``;``. This is deliberately simple: the project's own SQL
    files contain no semicolons inside string literals, which is the one case
    this splitter does not attempt to handle.
    """
    statements: list[str] = []
    buffer: list[str] = []

    for line in script.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            statement = "\n".join(buffer).strip().rstrip(";").strip()
            if statement:
                statements.append(statement)
            buffer = []

    remainder = "\n".join(buffer).strip()
    if remainder:
        statements.append(remainder)
    return statements


def run_sql_file(engine, path: Path) -> int:
    """Execute every statement in a .sql file."""
    statements = split_sql_statements(path.read_text(encoding="utf-8"))
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    return len(statements)


def drop_project_tables(engine) -> None:
    """Drop this project's tables (never the database itself)."""
    with engine.begin() as connection:
        connection.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in DROP_ORDER:
            connection.execute(text(f"DROP TABLE IF EXISTS {table}"))
        connection.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    logger.info("Dropped %s project tables", len(DROP_ORDER))


# --------------------------------------------------------------------------
# Dimension loading
# --------------------------------------------------------------------------

def build_dimension_frames() -> dict[str, pd.DataFrame]:
    """Build the dimension tables and the raw-name audit tables."""
    matches = read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})
    players = read_csv(config.PLAYERS_DIM_PATH, dtype={"person_id": str})

    # Teams: canonical franchises, plus every raw spelling that maps onto them.
    team_pairs = pd.concat(
        [
            matches[["team1_raw", "team1"]].rename(columns={"team1_raw": "raw_name", "team1": "team_name"}),
            matches[["team2_raw", "team2"]].rename(columns={"team2_raw": "raw_name", "team2": "team_name"}),
        ],
        ignore_index=True,
    ).drop_duplicates()

    teams = pd.DataFrame({
        "team_name": sorted(team_pairs["team_name"].unique()),
    })
    teams["is_defunct"] = teams["team_name"].isin(TEAM_DEFUNCT)

    # Venues: canonical grounds with their canonical city.
    venues = (
        matches.groupby("venue", as_index=False)
        .agg(city=("city", "first"))
        .rename(columns={"venue": "venue_name"})
        .sort_values("venue_name")
    )
    venues["city"] = venues["city"].map(lambda c: CITY_CANONICAL.get(c, c))

    venue_pairs = (
        matches[["venue_raw", "venue"]]
        .rename(columns={"venue_raw": "raw_name", "venue": "venue_name"})
        .drop_duplicates()
        .sort_values("raw_name")
    )

    dim_players = players[["person_id", "player_name", "name_variants"]].copy()

    return {
        "dim_teams": teams.reset_index(drop=True),
        "dim_team_names": team_pairs.sort_values("raw_name").reset_index(drop=True),
        "dim_venues": venues.reset_index(drop=True),
        "dim_venue_names": venue_pairs.reset_index(drop=True),
        "dim_players": dim_players,
    }


def resolve_audit_ids(frames: dict[str, pd.DataFrame], team_map: dict,
                      venue_map: dict) -> dict[str, pd.DataFrame]:
    """Resolve the surrogate ids onto the raw-name audit tables.

    Returns the exact frames that get inserted, so the mapping can be inspected
    (or pre-flight tested) without a live database.
    """
    team_names = frames["dim_team_names"].copy()
    team_names["team_id"] = team_names["team_name"].map(team_map)
    venue_names = frames["dim_venue_names"].copy()
    venue_names["venue_id"] = venue_names["venue_name"].map(venue_map)

    unresolved = int(team_names["team_id"].isna().sum() + venue_names["venue_id"].isna().sum())
    if unresolved:
        raise ValueError(f"{unresolved} raw name(s) could not be mapped to a dimension row")

    return {
        "dim_team_names": team_names[["team_id", "raw_name"]],
        "dim_venue_names": venue_names[["venue_id", "raw_name"]],
    }


def load_dimensions(engine) -> dict[str, dict]:
    """Insert the dimensions and return business-key to surrogate-id maps."""
    frames = build_dimension_frames()

    for table in ("dim_teams", "dim_venues", "dim_players"):
        frames[table].to_sql(table, engine, if_exists="append", index=False, chunksize=1000)
        logger.info("  %-16s : %s rows", table, f"{len(frames[table]):,}")

    # The audit tables need the surrogate ids, so they load after their parent.
    with engine.begin() as connection:
        team_map = dict(connection.execute(text("SELECT team_name, team_id FROM dim_teams")).all())
        venue_map = dict(connection.execute(text("SELECT venue_name, venue_id FROM dim_venues")).all())
        player_map = dict(connection.execute(text("SELECT person_id, player_id FROM dim_players")).all())

    for table, frame in resolve_audit_ids(frames, team_map, venue_map).items():
        frame.to_sql(table, engine, if_exists="append", index=False, chunksize=1000)
        logger.info("  %-16s : %s rows", table, f"{len(frame):,}")

    return {"teams": team_map, "venues": venue_map, "players": player_map}


# --------------------------------------------------------------------------
# Fact loading
# --------------------------------------------------------------------------

def _require_ids(series: pd.Series, mapping: dict, label: str) -> pd.Series:
    """Map business keys to surrogate ids, failing loudly on anything unmapped."""
    mapped = series.map(mapping)
    unmapped = series.notna() & mapped.isna()
    if unmapped.any():
        missing = sorted(series[unmapped].unique())[:10]
        raise ValueError(f"{int(unmapped.sum())} {label} values have no dimension row: {missing}")
    return mapped


def build_fact_frames(ids: dict[str, dict]) -> dict[str, pd.DataFrame]:
    """Build the fact tables with surrogate ids resolved."""
    matches = read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})
    deliveries = read_csv(config.ENRICHED_DELIVERIES_PATH, dtype={"match_id": str})
    squads = read_csv(config.CLEANED_SQUADS_PATH, dtype={"match_id": str})

    team_map, venue_map, player_map = ids["teams"], ids["venues"], ids["players"]

    fact_matches = pd.DataFrame({
        "match_id": matches["match_id"],
        "season": matches["season"].astype("Int64"),
        "match_date": pd.to_datetime(matches["match_date"]).dt.date,
        "venue_id": _require_ids(matches["venue"], venue_map, "venue"),
        "team1_id": _require_ids(matches["team1"], team_map, "team"),
        "team2_id": _require_ids(matches["team2"], team_map, "team"),
        "toss_winner_id": _require_ids(matches["toss_winner"], team_map, "toss winner"),
        "toss_decision": matches["toss_decision"],
        "winner_id": _require_ids(matches["winner"], team_map, "winner").astype("Int64"),
        "result_type": matches["result_type"],
        "margin_runs": matches["win_by_runs"].astype("Int64"),
        "margin_wickets": matches["win_by_wickets"].astype("Int64"),
        "method": matches["method"],
        "is_tie": _flag(matches["is_tie"]),
        "is_no_result": _flag(matches["is_no_result"]),
        "has_super_over": _flag(matches["has_super_over"]),
        "overs_limit": matches["overs_limit"].astype("Int64"),
    })

    fact_deliveries = pd.DataFrame({
        "match_id": deliveries["match_id"],
        "innings_no": deliveries["innings_no"].astype("Int64"),
        "over_no": deliveries["over_no"].astype("Int64"),
        "ball_in_over": deliveries["ball_in_over"].astype("Int64"),
        "delivery_seq": deliveries["delivery_seq"].astype("Int64"),
        "batting_team_id": _require_ids(deliveries["batting_team"], team_map, "batting team"),
        "bowling_team_id": _require_ids(deliveries["bowling_team"], team_map, "bowling team"),
        "batter_id": _require_ids(deliveries["batter_id"], player_map, "batter"),
        "bowler_id": _require_ids(deliveries["bowler_id"], player_map, "bowler"),
        "non_striker_id": _require_ids(deliveries["non_striker_id"], player_map, "non-striker").astype("Int64"),
        "runs_off_bat": deliveries["runs_off_bat"].astype("Int64"),
        "runs_extras": deliveries["runs_extras"].astype("Int64"),
        "runs_total": deliveries["runs_total"].astype("Int64"),
        "bowler_runs": deliveries["bowler_runs"].astype("Int64"),
        "wides": deliveries["wides"].astype("Int64"),
        "noballs": deliveries["noballs"].astype("Int64"),
        "byes": deliveries["byes"].astype("Int64"),
        "legbyes": deliveries["legbyes"].astype("Int64"),
        "penalty": deliveries["penalty"].astype("Int64"),
        "is_legal_delivery": _flag(deliveries["is_legal_delivery"]),
        "is_ball_faced": _flag(deliveries["is_ball_faced"]),
        "is_dot_ball": _flag(deliveries["is_dot_ball"]),
        "is_boundary_4": _flag(deliveries["is_boundary_4"]),
        "is_boundary_6": _flag(deliveries["is_boundary_6"]),
        "is_wicket": _flag(deliveries["is_wicket"]),
        "is_bowler_wicket": _flag(deliveries["is_bowler_wicket"]),
        "is_batter_dismissal": _flag(deliveries["is_batter_dismissal"]),
        "wicket_kind": deliveries["wicket_kind"],
        "player_out_id": _require_ids(deliveries["player_out_id"], player_map, "dismissed player").astype("Int64"),
        "fielder_1": deliveries["fielder_1"],
        "phase": deliveries["phase"],
        "phase_order": deliveries["phase_order"].astype("Int64"),
        "is_super_over": _flag(deliveries["is_super_over_innings"]),
    })

    fact_squads = pd.DataFrame({
        "match_id": squads["match_id"],
        "team_id": _require_ids(squads["team"], team_map, "squad team"),
        "player_id": _require_ids(squads["person_id"], player_map, "squad player"),
    })

    return {
        "fact_matches": fact_matches,
        "fact_deliveries": fact_deliveries,
        "fact_squads": fact_squads,
    }


def load_facts(engine, ids: dict[str, dict]) -> None:
    """Insert the fact tables.

    Foreign key checks are disabled for the duration because the rows are known
    to be valid (every business key was resolved against a dimension above) and
    checking 295k rows against seven foreign keys dominates load time. Integrity
    is then proven explicitly by ``verify_database``.
    """
    frames = build_fact_frames(ids)

    with engine.begin() as connection:
        connection.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table, frame in frames.items():
            frame.to_sql(table, engine, if_exists="append", index=False, chunksize=5000)
            logger.info("  %-16s : %s rows", table, f"{len(frame):,}")
        connection.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------

ORPHAN_CHECKS = [
    ("fact_matches.venue_id", "fact_matches m LEFT JOIN dim_venues v ON v.venue_id = m.venue_id WHERE v.venue_id IS NULL"),
    ("fact_matches.team1_id", "fact_matches m LEFT JOIN dim_teams t ON t.team_id = m.team1_id WHERE t.team_id IS NULL"),
    ("fact_matches.winner_id", "fact_matches m LEFT JOIN dim_teams t ON t.team_id = m.winner_id WHERE m.winner_id IS NOT NULL AND t.team_id IS NULL"),
    ("fact_deliveries.match_id", "fact_deliveries d LEFT JOIN fact_matches m ON m.match_id = d.match_id WHERE m.match_id IS NULL"),
    ("fact_deliveries.batter_id", "fact_deliveries d LEFT JOIN dim_players p ON p.player_id = d.batter_id WHERE p.player_id IS NULL"),
    ("fact_deliveries.bowler_id", "fact_deliveries d LEFT JOIN dim_players p ON p.player_id = d.bowler_id WHERE p.player_id IS NULL"),
    ("fact_deliveries.player_out_id", "fact_deliveries d LEFT JOIN dim_players p ON p.player_id = d.player_out_id WHERE d.player_out_id IS NOT NULL AND p.player_id IS NULL"),
    ("fact_squads.player_id", "fact_squads s LEFT JOIN dim_players p ON p.player_id = s.player_id WHERE p.player_id IS NULL"),
]


def verify_database(engine, expected: dict[str, int]) -> bool:
    """Check row counts and prove referential integrity with explicit queries."""
    passed = True
    logger.info("Verification: row counts")
    with engine.connect() as connection:
        for table, count in expected.items():
            actual = connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
            ok = actual == count
            passed &= ok
            logger.info("  [%s] %-20s expected %s, found %s",
                        "PASS" if ok else "FAIL", table, f"{count:,}", f"{actual:,}")

        logger.info("Verification: referential integrity")
        for label, clause in ORPHAN_CHECKS:
            orphans = connection.execute(text(f"SELECT COUNT(*) FROM {clause}")).scalar_one()
            ok = orphans == 0
            passed &= ok
            logger.info("  [%s] %-32s %s orphan rows", "PASS" if ok else "FAIL", label, orphans)

        logger.info("Verification: aggregates reconcile with the fact tables")
        checks = [
            ("batting runs == deliveries runs off bat",
             "SELECT (SELECT SUM(runs) FROM agg_batting_summary) = "
             "(SELECT SUM(runs_off_bat) FROM fact_deliveries WHERE is_super_over = 0)"),
            ("bowling wickets == bowler-credited wickets",
             "SELECT (SELECT SUM(wickets) FROM agg_bowling_summary) = "
             "(SELECT SUM(is_bowler_wicket) FROM fact_deliveries WHERE is_super_over = 0)"),
            ("bowling balls == legal deliveries",
             "SELECT (SELECT SUM(balls) FROM agg_bowling_summary) = "
             "(SELECT SUM(is_legal_delivery) FROM fact_deliveries WHERE is_super_over = 0)"),
        ]
        for label, query in checks:
            ok = bool(connection.execute(text(query)).scalar_one())
            passed &= ok
            logger.info("  [%s] %s", "PASS" if ok else "FAIL", label)

        top = connection.execute(text(
            "SELECT player_name, runs FROM agg_batting_summary ORDER BY runs DESC LIMIT 3"
        )).all()
        logger.info("  top run scorers from MySQL: %s",
                    ", ".join(f"{name} {runs:,}" for name, runs in top))
    return passed


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-existing", action="store_true",
                        help="do not drop the project's tables before loading")
    args = parser.parse_args()

    config.ensure_directories()
    started = time.perf_counter()

    try:
        server_engine = get_engine(include_database=False)
        with server_engine.begin() as connection:
            connection.execute(text(
                "CREATE DATABASE IF NOT EXISTS cricket_analytics "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            ))
        logger.info("Database '%s' ready", config.DB_CONFIG["database"])
    except Exception as error:
        logger.error("Could not connect to MySQL at %s:%s as '%s'.",
                     config.DB_CONFIG["host"], config.DB_CONFIG["port"], config.DB_CONFIG["user"])
        logger.error("  %s: %s", type(error).__name__, error)
        logger.error("  Copy .env.example to .env and set DB_USER / DB_PASSWORD, then retry.")
        return 1

    engine = get_engine()
    if not args.keep_existing:
        drop_project_tables(engine)

    statements = run_sql_file(engine, config.SQL_DIR / "schema.sql")
    logger.info("Applied sql/schema.sql (%s statements)", statements)

    logger.info("Loading dimensions")
    ids = load_dimensions(engine)

    logger.info("Loading facts")
    load_facts(engine, ids)

    statements = run_sql_file(engine, config.SQL_DIR / "data_loading.sql")
    logger.info("Applied sql/data_loading.sql (%s statements)", statements)

    expected = {
        "dim_teams": len(ids["teams"]),
        "dim_venues": len(ids["venues"]),
        "dim_players": len(ids["players"]),
        "fact_matches": len(read_csv(config.CLEANED_MATCHES_PATH, dtype={"match_id": str})),
        "fact_deliveries": len(read_csv(config.ENRICHED_DELIVERIES_PATH, dtype={"match_id": str})),
        "fact_squads": len(read_csv(config.CLEANED_SQUADS_PATH, dtype={"match_id": str})),
    }
    passed = verify_database(engine, expected)

    logger.info("Finished in %.1fs", time.perf_counter() - started)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
