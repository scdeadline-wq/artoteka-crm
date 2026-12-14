"""Управление доступом сотрудников к боту из CRM."""
from alembic import op
import sqlalchemy as sa

revision = "0016_telegram_access"
down_revision = "0015_coauthors_sales"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "telegram_access",
        sa.Column("telegram_id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    # Удаление запретов может вернуть доступ пользователям из .env.
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM telegram_access)")):
        raise RuntimeError("Перед откатом перенесите действующие права Telegram в .env и очистите telegram_access")
    op.drop_table("telegram_access")
