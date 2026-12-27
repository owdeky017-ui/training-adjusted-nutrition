"""Record training type and entry source while preserving historical sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("exercise_log", sa.Column("session_type", sa.Text(), nullable=True))
    op.add_column("exercise_log", sa.Column("source", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("exercise_log", "source")
    op.drop_column("exercise_log", "session_type")
