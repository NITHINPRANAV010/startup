from alembic import op
from sqlalchemy import inspect, text

from aster_backend import models  # noqa: F401
from aster_backend.db import Base

revision = "0001_persist_agent_data"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # create_all is additive and lets existing Milestone 3 databases receive new tables.
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("tasks")}
    for name, sql_type in (
        ("input_tokens", "INTEGER NOT NULL DEFAULT 0"),
        ("output_tokens", "INTEGER NOT NULL DEFAULT 0"),
        ("estimated_cost_usd", "FLOAT NOT NULL DEFAULT 0"),
    ):
        if name not in columns:
            op.execute(text(f"ALTER TABLE tasks ADD COLUMN {name} {sql_type}"))

    if bind.dialect.name == "postgresql":
        op.execute(
            text(
                """DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aster_app') THEN
                    CREATE ROLE aster_app NOLOGIN NOBYPASSRLS;
                END IF;
                END $$"""
            )
        )
        op.execute(text("ALTER ROLE aster_app NOLOGIN NOBYPASSRLS"))
        op.execute(text("GRANT aster_app TO CURRENT_USER"))
        op.execute(text("GRANT USAGE ON SCHEMA public TO aster_app"))
        for table in ("tasks", "approvals", "task_events", "user_preferences"):
            op.execute(
                text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO aster_app')
            )
            op.execute(text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
            op.execute(text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
            op.execute(text(f'DROP POLICY IF EXISTS "user_isolation" ON "{table}"'))
            op.execute(
                text(
                    f'''CREATE POLICY "user_isolation" ON "{table}" TO aster_app
                    USING (
                        current_setting('app.is_admin', true) = 'true'
                        OR user_id = nullif(current_setting('app.user_id', true), '')
                    )
                    WITH CHECK (
                        current_setting('app.is_admin', true) = 'true'
                        OR user_id = nullif(current_setting('app.user_id', true), '')
                    )'''
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("tasks", "approvals", "task_events", "user_preferences"):
            op.execute(text(f'DROP POLICY IF EXISTS "user_isolation" ON "{table}"'))
            op.execute(text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))
    op.drop_table("user_preferences")
