import unittest
from unittest.mock import Mock, MagicMock
from sqlalchemy import select, literal, text, table, column, insert, delete

from backend.app.database import Database, ReadSession
from backend.app.services.readiness import check_readiness
from backend.app.schema_spec import REQUIRED_COLUMNS
from backend.app.errors import APIError


class DatabaseTests(unittest.TestCase):
    def test_constructing_database_never_connects(self):
        database = Database()
        self.assertIsNone(database._engine)
        self.assertIsNone(database._settings)
        database.close()

    def test_only_nonlocking_select_objects_cross_boundary(self):
        connection = Mock()
        session = ReadSession(connection)
        relation = table("fixture", column("id"))
        for statement in ("SELECT 1", text("SELECT 1"), insert(relation), delete(relation),
                          select(relation).with_for_update()):
            with self.subTest(statement_type=type(statement).__name__):
                with self.assertRaises(TypeError):
                    session.select(statement)
        connection.execute.assert_not_called()
        statement = select(literal(1))
        session.select(statement)
        connection.execute.assert_called_once_with(statement, {})

    def test_readonly_snapshot_and_rollback_on_success_or_failure(self):
        for fail in (False, True):
            database = Database()
            database._engine = Mock()
            connection = MagicMock()
            database._engine.connect.return_value.__enter__ = Mock(return_value=connection)
            database._engine.connect.return_value.__exit__ = Mock(return_value=False)
            try:
                with database.read():
                    if fail:
                        raise RuntimeError("fixture failure")
            except RuntimeError:
                pass
            connection.exec_driver_sql.assert_called_once_with("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            connection.rollback.assert_called_once()
            connection.commit.assert_not_called()

    def schema_session(self, *, missing=False, version="8.0.36", engine="InnoDB"):
        session = Mock()
        columns = [{"TABLE_NAME": name, "COLUMN_NAME": col}
                   for name, cols in REQUIRED_COLUMNS.items() for col in cols]
        if missing:
            columns = []
        session.select.side_effect = [
            [{"version": version}], columns,
            [{"TABLE_NAME": name, "ENGINE": engine} for name in REQUIRED_COLUMNS],
            *[[{"rows": 0}] for _ in REQUIRED_COLUMNS]]
        return session

    def test_readiness_checks_schema_engines_and_actual_selects(self):
        session = self.schema_session()
        self.assertEqual(check_readiness(session, "fixture_schema"), "8.0.36")
        self.assertEqual(session.select.call_count, 13)
        for call in session.select.call_args_list:
            self.assertTrue(str(call.args[0]).lstrip().startswith("SELECT"))

    def test_missing_schema_wrong_server_or_nontransactional_tables_fail(self):
        for session in (self.schema_session(missing=True), self.schema_session(version="5.6.51"),
                        self.schema_session(version="8.0.1-MariaDB"), self.schema_session(engine="MyISAM")):
            with self.assertRaises(APIError) as caught:
                check_readiness(session, "fixture_schema")
            self.assertEqual(caught.exception.code, "DATA_INCONSISTENT")
