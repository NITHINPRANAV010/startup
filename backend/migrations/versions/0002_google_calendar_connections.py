from alembic import op
from sqlalchemy import text

from aster_backend.models import GoogleCalendarConnectionRecord, GoogleOAuthStateRecord

revision = "0002_google_calendar"
down_revision = "0001_persist_agent_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for model in (GoogleOAuthStateRecord, GoogleCalendarConnectionRecord):
        model.__table__.create(bind=bind, checkfirst=True)
        if bind.dialect.name == "postgresql":
            table = model.__tablename__
            op.execute(
                text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO aster_app')
            )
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
    raise RuntimeError("Google OAuth data migration is intentionally non-destructive")
