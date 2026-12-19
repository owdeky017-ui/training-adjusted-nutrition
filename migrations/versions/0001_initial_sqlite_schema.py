"""Initial SQLite schema, including the verified pre-Alembic layout."""

import sqlite3
from contextlib import closing
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from alembic.util import CommandError

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Only accept the original project DDL. Even an extra index warrants review.
CATALOG = """
    SELECT type, name, sql FROM sqlite_schema
    WHERE name NOT GLOB 'sqlite_*' AND name != 'alembic_version'
    ORDER BY type, name
"""


def upgrade() -> None:
    db = op.get_bind()
    existing = db.exec_driver_sql(CATALOG).all()
    if existing:
        snapshot = Path(__file__).resolve().parents[2] / "data" / "schema.sql"
        with closing(sqlite3.connect(":memory:")) as reference:
            reference.executescript(snapshot.read_text(encoding="utf-8"))
            if existing != reference.execute(CATALOG).fetchall():
                raise CommandError(
                    "Unknown schema. Compare it with the original data/schema.sql before adoption."
                )
        # Alembic writes the revision after this returns. Never recreate live tables.
        return

    op.create_table(
        'exercises',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('source_id', sa.Text(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('category', sa.Text(), nullable=True),
        sa.Column('level', sa.Text(), nullable=True),
        sa.Column('mechanic', sa.Text(), nullable=True),
        sa.Column('force', sa.Text(), nullable=True),
        sa.Column('equipment', sa.Text(), nullable=True),
        sa.Column('primary_muscles', sa.Text(), nullable=True),
        sa.Column('secondary_muscles', sa.Text(), nullable=True),
        sa.Column('instructions', sa.Text(), nullable=True),
        sa.Column('image_urls', sa.Text(), nullable=True),
        sa.Column('met', sa.REAL(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source_id'),
        sqlite_autoincrement=True
    )

    op.create_table(
        'foods',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('source', sa.Text(), nullable=False),
        sa.Column('source_id', sa.Text(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('name_norm', sa.Text(), nullable=False),
        sa.Column('brand', sa.Text(), nullable=True),
        sa.Column('kcal_100g', sa.REAL(), nullable=True),
        sa.Column('protein_100g', sa.REAL(), nullable=True),
        sa.Column('carb_100g', sa.REAL(), nullable=True),
        sa.Column('fat_100g', sa.REAL(), nullable=True),
        sa.Column('serving_g', sa.REAL(), nullable=True),
        sa.Column('serving_label', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source', 'source_id'),
        sqlite_autoincrement=True
    )
    with op.batch_alter_table('foods', schema=None) as batch_op:
        batch_op.create_index('idx_foods_name_norm', ['name_norm'], unique=False)

    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.Text(), nullable=False),
        sa.Column('password_hash', sa.Text(), nullable=False),
        sa.Column('created_at', sa.Text(), server_default=sa.text("(datetime('now'))"), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
        sqlite_autoincrement=True
    )

    op.create_table(
        'exercise_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('performed_at', sa.Text(), nullable=False),
        sa.Column('exercise_id', sa.Integer(), nullable=True),
        sa.Column('sets', sa.Integer(), nullable=True),
        sa.Column('reps', sa.Integer(), nullable=True),
        sa.Column('weight_kg', sa.REAL(), nullable=True),
        sa.Column('duration_min', sa.REAL(), nullable=True),
        sa.Column('rpe', sa.REAL(), nullable=True),
        sa.Column('hr_avg', sa.REAL(), nullable=True),
        sa.Column('volume_load', sa.REAL(), nullable=True),
        sa.Column('trimp', sa.REAL(), nullable=True),
        sa.Column('created_at', sa.Text(), server_default=sa.text("(datetime('now'))"), nullable=False),
        sa.ForeignKeyConstraint(['exercise_id'], ['exercises.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sqlite_autoincrement=True
    )
    with op.batch_alter_table('exercise_log', schema=None) as batch_op:
        batch_op.create_index('idx_exercise_log_user_time', ['user_id', 'performed_at'], unique=False)

    op.create_table(
        'food_aliases',
        sa.Column('alias_norm', sa.Text(), nullable=False),
        sa.Column('food_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['food_id'], ['foods.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('alias_norm', 'food_id')
    )

    op.create_table(
        'food_log',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('logged_at', sa.Text(), nullable=False),
        sa.Column('raw_text', sa.Text(), nullable=False),
        sa.Column('food_id', sa.Integer(), nullable=True),
        sa.Column('quantity_g', sa.REAL(), nullable=True),
        sa.Column('kcal', sa.REAL(), nullable=True),
        sa.Column('protein_g', sa.REAL(), nullable=True),
        sa.Column('carb_g', sa.REAL(), nullable=True),
        sa.Column('fat_g', sa.REAL(), nullable=True),
        sa.Column('confidence', sa.REAL(), nullable=True),
        sa.Column('method', sa.Text(), nullable=True),
        sa.Column('created_at', sa.Text(), server_default=sa.text("(datetime('now'))"), nullable=False),
        sa.ForeignKeyConstraint(['food_id'], ['foods.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sqlite_autoincrement=True
    )
    with op.batch_alter_table('food_log', schema=None) as batch_op:
        batch_op.create_index('idx_food_log_user_time', ['user_id', 'logged_at'], unique=False)

    op.create_table(
        'profiles',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('weight_kg', sa.REAL(), nullable=False),
        sa.Column('height_cm', sa.REAL(), nullable=True),
        sa.Column('age', sa.Integer(), nullable=True),
        sa.Column('sex', sa.Text(), nullable=True),
        sa.Column('hr_rest', sa.REAL(), nullable=True),
        sa.Column('hr_max', sa.REAL(), nullable=True),
        sa.Column('activity_factor', sa.REAL(), server_default=sa.text('(1.375)'), nullable=False),
        sa.Column('goal_type', sa.Text(), server_default='maintain', nullable=False),
        sa.Column('protein_g_per_kg', sa.REAL(), server_default=sa.text('(1.6)'), nullable=False),
        sa.Column('updated_at', sa.Text(), server_default=sa.text("(datetime('now'))"), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id')
    )


def downgrade() -> None:
    raise CommandError("Cannot downgrade below the initial schema. Restore a verified backup instead.")
