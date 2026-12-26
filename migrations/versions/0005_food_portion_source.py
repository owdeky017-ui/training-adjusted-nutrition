"""Record the source of each new food weight without guessing historical values."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("food_log", sa.Column("portion_source", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("food_log", "portion_source")
