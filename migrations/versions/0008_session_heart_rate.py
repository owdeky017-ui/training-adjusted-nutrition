"""Store per-session heart rate inputs. Leave legacy readings and origins untouched."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

COLUMNS = (
    ("hr_rest", sa.REAL),
    ("hr_max", sa.REAL),
    ("hr_avg_source", sa.Text),
    ("hr_rest_source", sa.Text),
    ("hr_max_source", sa.Text),
    ("hr_max_age", sa.Integer),
    ("hr_sex", sa.Text),
)


def upgrade():
    for name, kind in COLUMNS:
        op.add_column("exercise_log", sa.Column(name, kind(), nullable=True))


def downgrade():
    for name, _ in reversed(COLUMNS):
        op.drop_column("exercise_log", name)
