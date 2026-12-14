"""Соавторы произведений и продажи без указания покупателя."""
import sqlalchemy as sa
from alembic import op

revision = "0015_coauthors_sales"
down_revision = "0014_artwork_created_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "artwork_coauthors",
        sa.Column("artwork_id", sa.Integer(), sa.ForeignKey("artworks.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("artist_id", sa.Integer(), sa.ForeignKey("artists.id"), primary_key=True),
    )
    op.create_index("ix_artwork_coauthors_artist_id", "artwork_coauthors", ["artist_id"])
    op.alter_column("sales", "client_id", nullable=True)


def downgrade() -> None:
    # Откат без потери авторства и без подстановки фиктивных покупателей.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM artwork_coauthors)")):
        raise RuntimeError("Перед откатом сохраните и удалите связи соавторов")
    op.alter_column("sales", "client_id", nullable=False)
    op.drop_table("artwork_coauthors")
