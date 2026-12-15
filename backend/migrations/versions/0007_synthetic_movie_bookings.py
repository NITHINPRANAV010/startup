"""Add user-owned synthetic movie booking reservations and seat holds."""

from alembic import op
from sqlalchemy import text

from aster_backend.models import MovieBookingReservationRecord, MovieSeatClaimRecord

revision = "0007_synthetic_movie_bookings"
down_revision = "0006_browser_workspace_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    MovieBookingReservationRecord.__table__.create(bind=bind, checkfirst=True)
    MovieSeatClaimRecord.__table__.create(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        for table in ("movie_booking_reservations", "movie_seat_claims"):
            op.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{table}" TO aster_app'))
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
    raise RuntimeError("Synthetic booking history must not be removed by downgrade")
