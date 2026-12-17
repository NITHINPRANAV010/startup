"""Persist owner-scoped, expiring local Computer Use grants."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0009_computer_use_sessions"
down_revision = "0008_browser_takeover"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("computer_use_sessions"):
        op.create_table(
            "computer_use_sessions",
            sa.Column("device_id", sa.String(64), primary_key=True),
            sa.Column("user_id", sa.String(128), nullable=False),
            sa.Column("application_scope", sa.String(32), nullable=False),
            sa.Column("granted_actions", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_computer_use_sessions_user_id", "computer_use_sessions", ["user_id"])
        op.create_index(
            "ix_computer_use_sessions_user_expiry",
            "computer_use_sessions",
            ["user_id", "expires_at"],
        )
    if bind.dialect.name == "postgresql":
        op.execute(
            text('GRANT SELECT, INSERT, UPDATE, DELETE ON "computer_use_sessions" TO aster_app')
        )
        op.execute(text('ALTER TABLE "computer_use_sessions" ENABLE ROW LEVEL SECURITY'))
        op.execute(text('ALTER TABLE "computer_use_sessions" FORCE ROW LEVEL SECURITY'))
        op.execute(text('DROP POLICY IF EXISTS "user_isolation" ON "computer_use_sessions"'))
        op.execute(
            text("""CREATE POLICY "user_isolation" ON "computer_use_sessions" TO aster_app
            USING (current_setting('app.is_admin', true) = 'true'
                OR user_id = nullif(current_setting('app.user_id', true), ''))
            WITH CHECK (current_setting('app.is_admin', true) = 'true'
                OR user_id = nullif(current_setting('app.user_id', true), ''))""")
        )


def downgrade() -> None:
    raise RuntimeError("Computer Use authorization history must not be removed by downgrade")
