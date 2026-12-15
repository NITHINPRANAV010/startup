"""Track active and paused browser tasks."""

import sqlalchemy as sa
from alembic import op

revision = "0006_browser_workspace_controls"
down_revision = "0005_gmail_repeat_grant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("tasks")}
    if "browser_active" not in columns:
        op.add_column(
            "tasks",
            sa.Column("browser_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if "browser_paused" not in columns:
        op.add_column(
            "tasks",
            sa.Column("browser_paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    raise RuntimeError("Browser workspace control state must not be removed by downgrade")
