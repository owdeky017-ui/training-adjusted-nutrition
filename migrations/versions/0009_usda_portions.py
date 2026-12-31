"""Preserve USDA portion provenance separately from the legacy serving and logs."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    weight = sa.REAL().with_variant(sa.Double(), "postgresql")
    op.create_table(
        "food_portions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("food_id", sa.Integer, sa.ForeignKey("foods.id"), nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("version", sa.Text, nullable=False),
        sa.Column("fdc_id", sa.Text, nullable=False),
        sa.Column("food_name", sa.Text, nullable=False),
        sa.Column("portion_id", sa.Text, nullable=False),
        sa.Column("amount", weight, nullable=False),
        sa.Column("measure_unit_id", sa.Text, nullable=False),
        sa.Column("measure_name", sa.Text),
        sa.Column("portion_description", sa.Text, nullable=False),
        sa.Column("modifier", sa.Text, nullable=False),
        sa.Column("gram_weight", weight, nullable=False),
        sa.Column("unit", sa.Text),
        sa.Column("rejection_reason", sa.Text),
        sa.UniqueConstraint("source", "version", "portion_id"),
        sqlite_autoincrement=True,
    )
    op.create_index("idx_portions_food_unit", "food_portions", ["food_id", "unit"])
    op.add_column("food_log", sa.Column("portion_reference", sa.Text))


def downgrade():
    op.drop_column("food_log", "portion_reference")
    op.drop_table("food_portions")
