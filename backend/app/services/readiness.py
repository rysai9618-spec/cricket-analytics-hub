"""Schema checks use information_schema and SELECT, never schema-changing DDL."""
from sqlalchemy import table, column, select, func, bindparam
from ..schema_spec import REQUIRED_COLUMNS
from ..errors import APIError


def check_readiness(session, database_name):
    version = str(session.select(select(func.version().label("version")))[0]["version"])
    if not version.startswith("8.") or "mariadb" in version.lower():
        raise APIError(503, "DATA_INCONSISTENT", "The configured source is not the expected MySQL 8 server.")
    columns = table("COLUMNS", column("TABLE_SCHEMA"), column("TABLE_NAME"), column("COLUMN_NAME"), schema="information_schema")
    rows = session.select(select(columns.c.TABLE_NAME, columns.c.COLUMN_NAME).where(
        columns.c.TABLE_SCHEMA == bindparam("schema")), {"schema": database_name})
    actual = {}
    for row in rows:
        actual.setdefault(row["TABLE_NAME"], set()).add(row["COLUMN_NAME"])
    if any(not expected.issubset(actual.get(name, set())) for name, expected in REQUIRED_COLUMNS.items()):
        raise APIError(503, "DATA_INCONSISTENT", "Required database tables or columns are unavailable.")
    tables = table("TABLES", column("TABLE_SCHEMA"), column("TABLE_NAME"), column("ENGINE"), schema="information_schema")
    engines = session.select(select(tables.c.TABLE_NAME, tables.c.ENGINE).where(
        tables.c.TABLE_SCHEMA == bindparam("schema")), {"schema": database_name})
    by_name = {r["TABLE_NAME"]: r["ENGINE"] for r in engines}
    if any(by_name.get(name) != "InnoDB" for name in REQUIRED_COLUMNS):
        raise APIError(503, "DATA_INCONSISTENT", "Required transactional tables are unavailable.")
    # Probe actual SELECT privileges, not merely metadata visibility. No metrics.
    for name in REQUIRED_COLUMNS:
        session.select(select(func.count().label("rows")).select_from(table(name)))
    return version
