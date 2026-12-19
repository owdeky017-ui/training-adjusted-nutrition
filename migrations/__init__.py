"""Run Alembic against the SQLite file selected by the application."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.dialects import registry
from sqlalchemy.dialects.sqlite.pysqlite import SQLiteDialect_pysqlite
from sqlalchemy.pool import NullPool


class MigrationSQLiteDialect(SQLiteDialect_pysqlite):
    """Preserve the original inline SQLite constraints during reflection."""

    supports_statement_cache = True

    def get_columns(self, connection, table_name, schema=None, **kw):
        columns = super().get_columns(connection, table_name, schema=schema, **kw)
        # Original INTEGER PRIMARY KEY columns alias the non-null SQLite rowid.
        primary = [col for col in columns if col["primary_key"]]
        if len(primary) == 1 and str(primary[0]["type"]) == "INTEGER":
            primary[0]["nullable"] = False
        return columns

    def get_table_options(self, connection, table_name, schema=None, **kw):
        # A batch rebuild otherwise loses SQLite's explicit AUTOINCREMENT.
        try:
            options = super().get_table_options(connection, table_name, schema=schema, **kw)
        except NotImplementedError:  # SQLAlchemy 2.0
            options = {}
        if schema in (None, "main"):
            ddl = connection.exec_driver_sql(
                "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (table_name,)
            ).scalar()
            if " AUTOINCREMENT" in (ddl or "").upper():
                options["sqlite_autoincrement"] = True
        return options

    def get_foreign_keys(self, connection, table_name, schema=None, **kw):
        keys = super().get_foreign_keys(connection, table_name, schema=schema, **kw)
        if not keys or schema not in (None, "main"):
            return keys

        # SQLAlchemy can miss ON DELETE on legacy inline REFERENCES clauses.
        # Recover the action from SQLite itself, never from the target models.
        rows = connection.exec_driver_sql(
            'SELECT "from", "table", "to", on_delete FROM pragma_foreign_key_list(?)',
            (table_name,),
        )
        actions = {(src, table, dest): action for src, table, dest, action in rows}
        for key in keys:
            if len(key["constrained_columns"]) == 1:
                signature = (
                    key["constrained_columns"][0], key["referred_table"], key["referred_columns"][0]
                )
                action = actions.get(signature)
                if action and action != "NO ACTION":
                    key["options"]["ondelete"] = action
        return keys


registry.register("sqlite.fyp", __name__, "MigrationSQLiteDialect")


def migration_engine(opener):
    return create_engine("sqlite+fyp://", creator=opener, poolclass=NullPool)


def config():
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


def upgrade_staged_file(opener):
    """Use the temporary setup file even if the user's environment selects another DB."""
    settings = config()
    engine = migration_engine(opener)
    with engine.connect() as connection:
        settings.attributes["connection"] = connection
        command.upgrade(settings, "head")
