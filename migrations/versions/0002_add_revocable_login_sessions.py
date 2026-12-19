"""Add revocable login sessions without rewriting any existing account."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_sessions",
        sa.Column("token_hash", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.Integer(), nullable=False),
    )
    op.create_index("idx_sessions_user", "login_sessions", ["user_id"])
    op.create_index("idx_sessions_expiry", "login_sessions", ["expires_at"])


def downgrade() -> None:
    """Sign out all browsers. The users and their records remain intact."""
    op.drop_table("login_sessions")
