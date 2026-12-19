"""Keep the original profile as the baseline until the first edit."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profile_history",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("profiles.user_id", ondelete="CASCADE"), nullable=False),
        sa.Column("valid_until", sa.Text(), nullable=False),
        sa.Column("weight_kg", sa.REAL(), nullable=False),
        sa.Column("height_cm", sa.REAL(), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("sex", sa.Text(), nullable=False),
        sa.Column("activity_factor", sa.REAL(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "valid_until"),
    )


def downgrade() -> None:
    """Discard archived values only. Keep the latest profile and all logs."""
    op.drop_table("profile_history")
