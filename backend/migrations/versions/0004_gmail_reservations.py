"""Persist user-isolated Gmail execution reservations."""

from alembic import op
from sqlalchemy import text

from aster_backend.models import GmailExecutionReservation

revision = "0004_gmail_reservations"
down_revision = "0003_google_gmail"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    GmailExecutionReservation.__table__.create(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        op.execute(text("GRANT SELECT, INSERT ON gmail_execution_reservations TO aster_app"))
        op.execute(text("ALTER TABLE gmail_execution_reservations ENABLE ROW LEVEL SECURITY"))
        op.execute(text("ALTER TABLE gmail_execution_reservations FORCE ROW LEVEL SECURITY"))
        op.execute(
            text("""CREATE POLICY user_isolation ON gmail_execution_reservations TO aster_app
            USING (current_setting('app.is_admin', true) = 'true'
              OR user_id = nullif(current_setting('app.user_id', true), ''))
            WITH CHECK (current_setting('app.is_admin', true) = 'true'
              OR user_id = nullif(current_setting('app.user_id', true), ''))""")
        )


def downgrade() -> None:
    raise RuntimeError("Gmail reservations must not be deleted by downgrade")
