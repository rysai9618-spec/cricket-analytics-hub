"""MySQL-only connections, lazily opened, inside read-only snapshots.

Only SQLAlchemy Select objects may pass the data access boundary. The sole
non-SELECT application statement starts a read-only transaction. It changes
session/transaction state, never tables. All transactions end with rollback.
"""
from contextlib import contextmanager
from threading import Lock
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Connection
from sqlalchemy.sql import Select

from .settings import Settings, load_settings


class ReadSession:
    def __init__(self, connection: Connection):
        self._connection = connection

    def select(self, statement: Select, parameters: dict | None = None):
        if not isinstance(statement, Select):
            raise TypeError("Only SQLAlchemy SELECT statements are permitted.")
        if statement._for_update_arg is not None:
            raise TypeError("Locking reads are not permitted.")
        return self._connection.execute(statement, parameters or {}).mappings().all()


class Database:
    def __init__(self, settings: Settings | None = None):
        self._settings = settings
        self._engine = None
        self._lock = Lock()

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = load_settings()
        return self._settings

    @property
    def engine(self):
        with self._lock:
            if self._engine is None:
                self._engine = create_engine(
                    self.settings.url, echo=False, hide_parameters=True,
                    pool_pre_ping=True, pool_size=3, max_overflow=0,
                    pool_timeout=self.settings.pool_timeout,
                    pool_recycle=300, isolation_level="REPEATABLE READ",
                    connect_args={"connect_timeout": self.settings.connect_timeout,
                                  "read_timeout": self.settings.read_timeout,
                                  "write_timeout": self.settings.read_timeout,
                                  "charset": "utf8mb4"})
            return self._engine

    @contextmanager
    def read(self) -> Iterator[ReadSession]:
        with self.engine.connect() as connection:
            try:
                connection.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
                yield ReadSession(connection)
            finally:
                connection.rollback()

    def close(self):
        if self._engine is not None:
            self._engine.dispose()
