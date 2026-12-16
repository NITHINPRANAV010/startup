import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from aster_backend.agent import AgentModel, build_agent_model
from aster_backend.api import router
from aster_backend.browser_isolation import prepare_public_browser
from aster_backend.browser_workspace import BrowserScreenshotStore, BrowserTakeoverStore
from aster_backend.config import Settings, get_settings
from aster_backend.db import create_database_engine, run_migrations
from aster_backend.google_oauth_api import gmail_router
from aster_backend.google_oauth_api import router as google_oauth_router
from aster_backend.logging_config import configure_logging
from aster_backend.models import (
    ApprovalRecord,
    BrowserSavedSessionRecord,
    MovieBookingReservationRecord,
    TaskRecord,
    utc_now,
)
from aster_backend.orchestrator import append_event
from aster_backend.public_browser import PublicBrowserSessions
from aster_backend.tools import build_tool_registry

logger = logging.getLogger(__name__)


def scrub_expired_gmail_payloads(session_factory) -> int:
    """Erase expired encrypted private data in one bounded database transaction."""
    with session_factory() as session:
        session.info["is_admin"] = True
        session.execute(
            delete(BrowserSavedSessionRecord).where(
                BrowserSavedSessionRecord.expires_at <= utc_now()
            )
        )
        expired = session.scalars(
            select(ApprovalRecord)
            .where(
                ApprovalRecord.action_name == "gmail_send_email",
                ApprovalRecord.encrypted_parameters.is_not(None),
                ApprovalRecord.expires_at <= utc_now(),
                ApprovalRecord.status.in_(["pending", "approved"]),
            )
            .with_for_update(skip_locked=True)
        ).all()
        count = 0
        for approval in expired:
            was_pending = approval.status == "pending"
            approval.parameters = {"redacted": True}
            approval.encrypted_parameters = None
            if was_pending:
                approval.status = "expired"
                task = session.get(TaskRecord, approval.task_id)
                if task and task.status == "waiting_for_approval":
                    task.status = "failed"
                    task.error_code = "approval_expired"
                    append_event(session, task, "approval.expired", {"approval_id": approval.id})
                    append_event(session, task, "task.failed", {"code": "approval_expired"})
            count += 1
        session.commit()
        return count


def purge_expired_browser_sessions(session_factory) -> int:
    """Delete only encrypted browser state whose retention window has elapsed."""
    with session_factory() as session:
        session.info["is_admin"] = True
        result = session.execute(
            delete(BrowserSavedSessionRecord).where(
                BrowserSavedSessionRecord.expires_at <= utc_now()
            )
        )
        session.commit()
        return result.rowcount or 0


async def _expired_private_data_cleanup_loop(session_factory) -> None:
    try:
        while True:
            try:
                await asyncio.to_thread(scrub_expired_gmail_payloads, session_factory)
            except Exception:
                logger.warning("expired private data cleanup failed; will retry")
            await asyncio.sleep(60)
    except asyncio.CancelledError:
        raise


class UnavailableAgentModel:
    mode = "unavailable"

    def next_turn(self, command, tools, observations):
        raise RuntimeError("Gemini is selected but GEMINI_API_KEY is not configured")


def create_app(
    settings: Settings | None = None,
    *,
    database_engine=None,
    agent_model: AgentModel | None = None,
) -> FastAPI:
    configure_logging()
    settings = settings or get_settings()
    owns_engine = database_engine is None
    engine = database_engine or create_database_engine(settings.database_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        model = agent_model or build_agent_model(settings)
    except RuntimeError:
        model = UnavailableAgentModel()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        public_browser_proxy = None
        if settings.llm_provider == "gemini" and engine.dialect.name != "postgresql":
            raise RuntimeError(
                "Live Gemini mode requires PostgreSQL; SQLite is limited to mock/test mode"
            )
        run_migrations(engine)
        await asyncio.to_thread(scrub_expired_gmail_payloads, session_factory)
        if settings.llm_provider == "gemini":
            if getattr(model, "mode", "unavailable") != "live":
                raise RuntimeError("Gemini is selected but GEMINI_API_KEY is not configured")
            try:
                model.validate_connection()
            except Exception:
                raise RuntimeError(
                    "Gemini model validation failed; check GEMINI_API_KEY and GEMINI_MODEL"
                ) from None
        preflight = await asyncio.to_thread(
            prepare_public_browser,
            app_env=settings.app_env,
            enabled=settings.enable_public_browser,
            distro=settings.public_browser_wsl_distro,
        )
        app.state.public_browser_status = preflight.status
        if preflight.proxy is not None:
            try:
                await preflight.proxy.start()
                public_browser_proxy = preflight.proxy
                app.state.public_browser_status = "ready"
            except OSError:
                app.state.public_browser_status = "egress_gateway_unavailable"
                logger.warning("public browser gateway failed to bind")
        with session_factory() as session:
            session.info["is_admin"] = True
            interrupted = session.scalars(
                select(TaskRecord).where(
                    TaskRecord.status.in_(["created", "planning", "executing", "verifying"])
                )
            ).all()
            for task in interrupted:
                pending_movie = session.scalar(
                    select(MovieBookingReservationRecord).where(
                        MovieBookingReservationRecord.user_id == task.user_id,
                        MovieBookingReservationRecord.task_id == task.id,
                        MovieBookingReservationRecord.status == "executing",
                    )
                )
                if pending_movie is not None:
                    pending_movie.status = "outcome_unknown"
                    task.status = "outcome_unknown"
                    task.error_code = "movie_booking_outcome_unknown"
                    task.browser_active = False
                    task.browser_paused = False
                    append_event(
                        session,
                        task,
                        "task.outcome_unknown",
                        {
                            "code": task.error_code,
                            "message": (
                                "The booking action may have completed. It will not be repeated."
                            ),
                        },
                    )
                    continue
                if task.browser_active:
                    task.status = "failed"
                    task.error_code = "browser_interrupted"
                    task.browser_active = False
                    task.browser_paused = False
                    task.browser_control_mode = "closed"
                    task.browser_intervention_reason = None
                    append_event(
                        session,
                        task,
                        "browser.session_lost",
                        {
                            "code": "browser_session_lost",
                            "message": (
                                "The browser context ended during restart. Aster did not replay "
                                "the task; start a new task only after reviewing its history."
                            ),
                        },
                    )
                    append_event(
                        session,
                        task,
                        "task.failed",
                        {
                            "code": task.error_code,
                            "message": (
                                "The browser session closed during restart; submit the task "
                                "again if needed."
                            ),
                        },
                    )
                    continue
                gmail_approval = session.scalar(
                    select(ApprovalRecord).where(
                        ApprovalRecord.task_id == task.id,
                        ApprovalRecord.action_name == "gmail_send_email",
                        ApprovalRecord.status == "approved",
                        ApprovalRecord.encrypted_parameters.is_not(None),
                    )
                )
                uncertain = task.status in {"executing", "verifying"}
                task.status = "outcome_unknown" if uncertain else "failed"
                task.error_code = (
                    "gmail_send_outcome_unknown"
                    if uncertain and gmail_approval
                    else "execution_interrupted_unknown"
                )
                append_event(
                    session,
                    task,
                    "task.outcome_unknown" if uncertain else "task.failed",
                    {
                        "code": task.error_code,
                        "message": "Backend restarted mid-task; no automatic retry was attempted.",
                    },
                )
        payload_cleaner = asyncio.create_task(_expired_private_data_cleanup_loop(session_factory))
        try:
            yield
        finally:
            payload_cleaner.cancel()
            try:
                await payload_cleaner
            except asyncio.CancelledError:
                pass
            if public_browser_proxy is not None:
                await public_browser_proxy.close()
            if owns_engine:
                engine.dispose()

    app = FastAPI(
        title="Aster Agent API",
        description="Versioned API for approval-first agent planning and execution.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.agent_model = model
    app.state.browser_screenshots = BrowserScreenshotStore()
    app.state.browser_handoffs = BrowserTakeoverStore()
    app.state.public_browser_sessions = PublicBrowserSessions()
    app.state.public_browser_status = "disabled"
    app.state.tool_registry = build_tool_registry()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        started = time.monotonic()
        response = await call_next(request)
        if request.url.path in {
            "/api/v1/integrations/google/callback",
            "/api/v1/integrations/gmail/callback",
        }:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        logger.info(
            "http request",
            extra={"event_type": f"{request.method} {request.url.path} {response.status_code}"},
        )
        response.headers["X-Process-Time-Ms"] = str(round((time.monotonic() - started) * 1000))
        return response

    app.include_router(router)
    app.include_router(google_oauth_router)
    app.include_router(gmail_router)
    return app


app = create_app()
