"""Persist browser control checkpoints and explicitly saved sign-in state."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0008_browser_takeover"
down_revision = "0007_synthetic_movie_bookings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("tasks")}
    if "browser_control_mode" not in columns:
        op.add_column(
            "tasks",
            sa.Column(
                "browser_control_mode",
                sa.String(length=24),
                nullable=False,
                server_default="agent",
            ),
        )
    if "browser_intervention_reason" not in columns:
        op.add_column("tasks", sa.Column("browser_intervention_reason", sa.String(80)))
    if "browser_checkpoint" not in columns:
        op.add_column(
            "tasks",
            sa.Column(
                "browser_checkpoint",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            ),
        )

    if not sa.inspect(bind).has_table("browser_saved_sessions"):
        op.create_table(
            "browser_saved_sessions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(128), nullable=False),
            sa.Column("site", sa.String(80), nullable=False),
            sa.Column("encrypted_state", sa.LargeBinary(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "site"),
        )
        op.create_index("ix_browser_saved_sessions_user_id", "browser_saved_sessions", ["user_id"])
    if bind.dialect.name == "postgresql":
        op.execute(
            text('GRANT SELECT, INSERT, UPDATE, DELETE ON "browser_saved_sessions" TO aster_app')
        )
        op.execute(text('ALTER TABLE "browser_saved_sessions" ENABLE ROW LEVEL SECURITY'))
        op.execute(text('ALTER TABLE "browser_saved_sessions" FORCE ROW LEVEL SECURITY'))
        op.execute(text('DROP POLICY IF EXISTS "user_isolation" ON "browser_saved_sessions"'))
        op.execute(
            text("""CREATE POLICY "user_isolation" ON "browser_saved_sessions" TO aster_app
            USING (current_setting('app.is_admin', true) = 'true'
                OR user_id = nullif(current_setting('app.user_id', true), ''))
            WITH CHECK (current_setting('app.is_admin', true) = 'true'
                OR user_id = nullif(current_setting('app.user_id', true), ''))""")
        )


def downgrade() -> None:
    raise RuntimeError("Browser takeover checkpoints and saved sessions must not be removed")
