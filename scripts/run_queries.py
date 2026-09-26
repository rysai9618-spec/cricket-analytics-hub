"""Execute the SQL query library and save every result set.

Pipeline position:  MySQL  ->  data/output/sql/

Every .sql file in sql/ holds read-only analytical queries tagged with a
``-- name: <slug>`` comment. This script parses those tags, runs each query in
order, writes its result to ``data/output/sql/<file>/<slug>.csv`` and reports
pass/fail with a row count. Only SELECT/WITH statements are executed, so the
library can never modify the database.

Usage
-----
    python scripts/run_queries.py
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config
from src.utils import get_logger

logger = get_logger("queries")

NAME_PATTERN = re.compile(r"^--\s*name:\s*(\S+)\s*$")

QUERY_FILES = [
    "batting_queries.sql",
    "bowling_queries.sql",
    "team_queries.sql",
    "venue_queries.sql",
    "advanced_analysis.sql",
]

READ_ONLY_STARTS = {"SELECT", "WITH"}


def parse_queries(script: str) -> list[tuple[str, str]]:
    """Split a tagged .sql file into (name, sql) pairs.

    A query begins at a ``-- name:`` line and ends at its terminating semicolon.
    Comment and blank lines are dropped; the remaining SQL is kept verbatim.
    """
    queries: list[tuple[str, str]] = []
    name: str | None = None
    buffer: list[str] = []

    for line in script.splitlines():
        stripped = line.strip()

        match = NAME_PATTERN.match(stripped)
        if match:
            if name is not None:
                raise ValueError(f"Query '{name}' is not terminated by a semicolon")
            name = match.group(1)
            buffer = []
            continue

        if name is None or not stripped or stripped.startswith("--"):
            continue

        buffer.append(line)
        if stripped.endswith(";"):
            sql = "\n".join(buffer).strip().rstrip(";").strip()
            queries.append((name, sql))
            name = None
            buffer = []

    if name is not None:
        raise ValueError(f"Query '{name}' is not terminated by a semicolon")
    return queries


def main() -> int:
    config.ensure_directories()
    engine = create_engine(config.sqlalchemy_url(), pool_pre_ping=True)
    out_root = config.OUTPUT_DIR / "sql"

    started = time.perf_counter()
    succeeded = 0
    failures = 0

    for filename in QUERY_FILES:
        path = config.SQL_DIR / filename
        queries = parse_queries(path.read_text(encoding="utf-8"))
        logger.info("%s (%s queries)", filename, len(queries))

        for name, sql in queries:
            keyword = sql.lstrip().split(None, 1)[0].upper()
            if keyword not in READ_ONLY_STARTS:
                failures += 1
                logger.error("  [FAIL] %-34s refused: not a SELECT/WITH query", name)
                continue

            try:
                with engine.connect() as connection:
                    frame = pd.read_sql(text(sql), connection)
            except Exception as error:
                failures += 1
                logger.error("  [FAIL] %-34s %s: %s", name, type(error).__name__, error)
                continue

            target = out_root / filename.removesuffix(".sql") / f"{name}.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            frame.to_csv(target, index=False)

            succeeded += 1
            logger.info("  [ ok ] %-34s %s rows", name, f"{len(frame):,}")

    logger.info(
        "%s/%s queries succeeded in %.1fs -> %s",
        succeeded, succeeded + failures, time.perf_counter() - started,
        out_root.relative_to(config.PROJECT_ROOT),
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
