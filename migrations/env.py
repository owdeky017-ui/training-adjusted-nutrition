"""Compare model metadata and run migrations using the same guarded file paths as the app."""

from alembic import context
from alembic.util import CommandError

import database
from migrations import migration_engine
from models import Base


def migrate(connection):
    # SQLite batch revisions can drop a parent table while replacing it.
    # Avoid ON DELETE CASCADE on that temporary drop. Only this migration
    # connection is affected. Validate all references before committing DDL.
    try:
        with connection.begin():
            connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
            if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one():
                raise CommandError("Cannot safely rebuild SQLite tables in an active transaction.")
            # sqlite3 legacy mode does not start a transaction for DDL.
            connection.exec_driver_sql("BEGIN")
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                compare_type=True,
                compare_server_default=True,
                render_as_batch=True,
                transactional_ddl=True,
            )
            context.run_migrations()
            if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                raise CommandError("Foreign key violations. The migration was rolled back.")
    finally:
        with connection.begin():
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")


if context.is_offline_mode():
    raise CommandError("Use online mode so the existing SQLite schema can be verified.")

provided = context.config.attributes.get("connection")
if provided is not None:
    migrate(provided)
else:
    try:
        path = database.database_path()
    except ValueError as exc:
        raise CommandError(str(exc)) from exc
    if not path.is_file():
        raise CommandError(f"Missing database {path.name}. Use the setup command in README.md.")
    context.config.print_stdout(f"SQLite target: {path.name}")
    with migration_engine(database.connect).connect() as connection:
        migrate(connection)
