"""Allow a confirmed repeat to claim a reservation under existing RLS."""

from alembic import op
from sqlalchemy import text

revision = "0005_gmail_repeat_grant"
down_revision = "0004_gmail_reservations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(text("GRANT UPDATE ON gmail_execution_reservations TO aster_app"))


def downgrade() -> None:
    raise RuntimeError("Gmail repeat grant migration is intentionally non-destructive")
