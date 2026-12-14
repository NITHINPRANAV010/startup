"""Add isolated Gmail OAuth storage and integration-bound OAuth state."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect, text

from aster_backend.models import GoogleGmailConnectionRecord

revision = "0003_google_gmail"
down_revision = "0002_google_calendar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    state_columns = {column["name"] for column in inspector.get_columns("google_oauth_states")}
    if "integration" not in state_columns:
        op.add_column(
            "google_oauth_states",
            sa.Column(
                "integration", sa.String(length=24), nullable=False, server_default="calendar"
            ),
        )
    approval_columns = {column["name"] for column in inspector.get_columns("approvals")}
    if "encrypted_parameters" not in approval_columns:
        op.add_column(
            "approvals", sa.Column("encrypted_parameters", sa.LargeBinary(), nullable=True)
        )
    GoogleGmailConnectionRecord.__table__.create(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        table = GoogleGmailConnectionRecord.__tablename__
        op.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO aster_app'))
        op.execute(text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        op.execute(text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
        op.execute(text(f'DROP POLICY IF EXISTS "user_isolation" ON "{table}"'))
        op.execute(
            text(f'''CREATE POLICY "user_isolation" ON "{table}" TO aster_app
            USING (current_setting('app.is_admin', true) = 'true'
                OR user_id = nullif(current_setting('app.user_id', true), ''))
            WITH CHECK (current_setting('app.is_admin', true) = 'true'
                OR user_id = nullif(current_setting('app.user_id', true), ''))''')
        )


def downgrade() -> None:
    raise RuntimeError("Gmail OAuth migration is intentionally non-destructive")
