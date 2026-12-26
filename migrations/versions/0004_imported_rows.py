"""Reserve CSV row IDs per account in the log transaction."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "imported_rows",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("import_id", sa.Text(), primary_key=True),
    )


def downgrade():
    op.drop_table("imported_rows")
