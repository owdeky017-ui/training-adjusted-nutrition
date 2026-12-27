"""Add optional distance and reported workout energy to existing training sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("exercise_log", sa.Column("distance_km", sa.REAL(), nullable=True))
    op.add_column("exercise_log", sa.Column("workout_kcal", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("exercise_log", "workout_kcal")
    op.drop_column("exercise_log", "distance_km")
