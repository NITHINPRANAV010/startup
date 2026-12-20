import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aster_backend.agent import AgentModel
from aster_backend.auth import Actor
from aster_backend.config import Settings, get_settings
from aster_backend.events import broker
from aster_backend.gmail import GmailProviderError, GoogleGmailAdapter
from aster_backend.google_calendar import (
    CalendarProviderError,
    decrypt_tokens,
    encrypt_tokens,
)
from aster_backend.models import (
    ApprovalRecord,
    GmailExecutionReservation,
    MovieBookingReservationRecord,
    TaskEventRecord,
    TaskRecord,
    utc_now,
)
from aster_backend.movie_booking import MovieBookingOutcomeUnknown
from aster_backend.schemas import ApprovalSummary, CommandRequest, TaskSnapshot
from aster_backend.tools import (
    CalendarEventInput,
    ToolContext,
    ToolSpec,
    build_tool_registry,
    is_calendar_slot_available,
)

logger = logging.getLogger(__name__)


def gmail_action_fingerprint(secret: str, user_id: str, account: str, parameters: dict) -> str:
    canonical = {
        "user": user_id,
        "account": account.strip().casefold(),
        "to": sorted(a.casefold() for a in parameters.get("to", [])),
        "cc": sorted(a.casefold() for a in parameters.get("cc", [])),
        "bcc": sorted(a.casefold() for a in parameters.get("bcc", [])),
        "subject": parameters["subject"],
        "body": parameters["body"],
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()


TERMINAL_TASK_STATES = {"completed", "failed", "cancelled", "rejected"}


def tool_allowed(actor: Actor, spec: ToolSpec, settings: Settings) -> bool:
    if spec.required_permissions.issubset(actor.permissions):
        return True
    return (
        settings.app_env in {"development", "test"}
        and settings.enable_calendar_simulation
        and "agent:use" in actor.permissions
        and spec.simulated
        and spec.name in {"calendar_availability", "calendar_create_event"}
    )


def action_hash(
    user_id: str,
    action: str,
    parameters: dict[str, Any],
    expires_at: datetime,
    *,
    secret: str | None = None,
) -> str:
    payload = {
        "user_id": user_id,
        "action": action,
        "parameters": parameters,
        "expires_at": _as_utc(expires_at).isoformat(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    if secret:
        return hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return hashlib.sha256(encoded.encode()).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def append_event(
    session: Session, task: TaskRecord, event_type: str, data: dict[str, Any]
) -> TaskEventRecord:
    # Browser handoff events can be written concurrently by the Playwright
    # worker and an authenticated control request. Allocate the sequence in
    # the database so independent sessions cannot emit the same event number.
    sequence = session.execute(
        update(TaskRecord)
        .where(TaskRecord.id == task.id)
        .values(sequence=TaskRecord.sequence + 1, updated_at=utc_now())
        .returning(TaskRecord.sequence),
        execution_options={"synchronize_session": False},
    ).scalar_one_or_none()
    if sequence is None:
        raise ValueError("task_not_found_for_event")
    session.expire(task, ["sequence", "updated_at"])
    event = TaskEventRecord(
        task_id=task.id,
        user_id=task.user_id,
        sequence=sequence,
        event_type=event_type,
        data=data,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    broker.publish(event)
    logger.info("task event", extra={"task_id": task.id, "event_type": event_type})
    return event


def approval_parameters(
    approval: ApprovalRecord, settings: Settings | None = None
) -> dict[str, Any]:
    if approval.encrypted_parameters is None:
        return approval.parameters
    if approval.action_name == "gmail_send_email" and _as_utc(approval.expires_at) <= utc_now():
        scrub_email_approval(approval)
        return approval.parameters
    settings = settings or get_settings()
    try:
        return decrypt_tokens(settings.oauth_token_encryption_key, approval.encrypted_parameters)
    except (AttributeError, CalendarProviderError):
        raise HTTPException(500, detail={"code": "approval_data_unavailable"}) from None


def scrub_email_approval(approval: ApprovalRecord) -> None:
    if approval.action_name == "gmail_send_email":
        approval.parameters = {"redacted": True}
        approval.encrypted_parameters = None


def task_snapshot(
    session: Session,
    task: TaskRecord,
    settings: Settings | None = None,
    *,
    transient_summary: str | None = None,
) -> TaskSnapshot:
    approval = session.scalar(
        select(ApprovalRecord)
        .where(ApprovalRecord.task_id == task.id, ApprovalRecord.user_id == task.user_id)
        .order_by(ApprovalRecord.created_at.desc())
    )
    summary = None
    if approval:
        summary = ApprovalSummary(
            approval_id=approval.id,
            action=approval.action_name,
            parameters=approval_parameters(approval, settings),
            expires_at=_as_utc(approval.expires_at),
            status=approval.status,
        )
    return TaskSnapshot(
        task_id=task.id,
        client_request_id=task.client_request_id,
        command=task.command,
        status=task.status,
        sequence=task.sequence,
        summary=transient_summary if transient_summary is not None else task.summary,
        steps=task.plan or [],
        selected_tools=task.selected_tools or [],
        result=task.result,
        error_code=task.error_code,
        simulated=task.simulated,
        browser_active=task.browser_active,
        browser_paused=task.browser_paused,
        browser_control_mode=task.browser_control_mode,
        browser_intervention_reason=task.browser_intervention_reason,
        cancellation_requested=task.cancellation_requested,
        input_tokens=task.input_tokens,
        output_tokens=task.output_tokens,
        estimated_cost_usd=task.estimated_cost_usd,
        approval=summary,
        created_at=_as_utc(task.created_at),
        updated_at=_as_utc(task.updated_at),
    )


def start_task(
    session: Session,
    actor: Actor,
    request: CommandRequest,
    model: AgentModel,
    registry: dict[str, ToolSpec] | None = None,
    settings: Settings | None = None,
) -> TaskSnapshot:
    settings = settings or get_settings()
    if len(request.command) > settings.max_command_length:
        raise HTTPException(422, detail={"code": "command_too_long"})
    if "agent:use" not in actor.permissions:
        raise HTTPException(403, detail={"code": "agent_permission_required"})

    existing = session.scalar(
        select(TaskRecord).where(
            TaskRecord.user_id == actor.user_id,
            TaskRecord.client_request_id == request.client_request_id,
        )
    )
    if existing:
        return task_snapshot(session, existing, settings)

    task = TaskRecord(
        user_id=actor.user_id,
        client_request_id=request.client_request_id,
        command=request.command,
        status="created",
        simulated=model.mode == "mock",
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    append_event(session, task, "task.created", {"status": "created"})
    task.status = "planning"
    append_event(session, task, "task.planning", {"status": "planning", "mode": model.mode})

    registry = registry or build_tool_registry()
    tool_calls_count = 0
    observations: list[dict[str, Any]] = []
    selected_names: list[str] = []
    proposed_calls: list[tuple[ToolSpec, Any]] = []
    private_content_seen = False
    transient_summary: str | None = None

    try:
        for _ in range(settings.max_agent_turns):
            session.refresh(task)
            if task.status == "cancelled" or task.cancellation_requested:
                return task_snapshot(session, task, settings)
            turn = model.next_turn(
                task.command,
                [registry[name].llm_declaration() for name in sorted(registry)],
                observations,
            )
            # Cancellation can arrive while the model request is in flight. Never execute
            # an action selected by a response that arrived after cancellation.
            session.refresh(task)
            if task.status == "cancelled" or task.cancellation_requested:
                return task_snapshot(session, task, settings)
            task.input_tokens += turn.input_tokens
            task.output_tokens += turn.output_tokens
            if (
                settings.gemini_input_usd_per_million_tokens is not None
                and settings.gemini_output_usd_per_million_tokens is not None
            ):
                task.estimated_cost_usd = (
                    task.input_tokens * settings.gemini_input_usd_per_million_tokens
                    + task.output_tokens * settings.gemini_output_usd_per_million_tokens
                ) / 1_000_000
            if turn.input_tokens or turn.output_tokens:
                append_event(
                    session,
                    task,
                    "ai.usage",
                    {
                        "input_tokens": turn.input_tokens,
                        "output_tokens": turn.output_tokens,
                        "estimated_cost_usd": task.estimated_cost_usd,
                    },
                )
            if turn.text:
                if private_content_seen:
                    transient_summary = turn.text[:3000]
                else:
                    task.summary = turn.text[:3000]
            if not turn.tool_calls:
                if proposed_calls:
                    break
                if observations:
                    prepared_movie = any(
                        item.get("tool") == "controlled_movie_booking"
                        and isinstance(item.get("result"), dict)
                        and item["result"].get("status") == "prepared"
                        for item in observations
                    )
                    if prepared_movie:
                        task.status = "waiting_for_input"
                        task.result = {
                            "message": (
                                "The synthetic booking is prepared. Review its exact details "
                                "and approve before checkout."
                            ),
                            "verified": False,
                            "simulated": True,
                        }
                        append_event(
                            session,
                            task,
                            "task.waiting_for_input",
                            {
                                "message": "Booking prepared; no booking or payment has occurred.",
                            },
                        )
                        return task_snapshot(session, task, settings)
                    task.status = "completed"
                    user_message = turn.text or "Read-only task completed."
                    if private_content_seen:
                        task.summary = "Email summary generated; message content was not retained."
                        task.result = {
                            "message": "Email summary generated; message content was not retained.",
                            "verified": True,
                            "simulated": task.simulated,
                        }
                    else:
                        task.result = {
                            "message": user_message,
                            "verified": True,
                            "simulated": task.simulated,
                        }
                    append_event(session, task, "task.verifying", {"status": "verifying"})
                    task.status = "completed"
                    append_event(session, task, "task.completed", task.result)
                else:
                    task.status = "waiting_for_input"
                    append_event(
                        session,
                        task,
                        "task.waiting_for_input",
                        {"message": turn.text or "Please provide the missing task details."},
                    )
                return task_snapshot(session, task, settings, transient_summary=transient_summary)

            # Execute at most one read tool per model turn so the next plan uses its result.
            read_executed = False
            for call in turn.tool_calls:
                tool_calls_count += 1
                if tool_calls_count > settings.max_agent_turns * 2:
                    raise RuntimeError("tool_call_limit")
                spec = registry.get(call.name)
                if spec is None:
                    raise ValueError("unknown_tool")
                if spec.name not in selected_names:
                    selected_names.append(spec.name)
                task.selected_tools = list(selected_names)
                task.plan = [
                    {
                        "title": name.replace("_", " ").title(),
                        "detail": registry[name].description,
                    }
                    for name in selected_names
                ]
                append_event(
                    session,
                    task,
                    "tool.selected",
                    {"tool": spec.name, "risk": spec.risk},
                )
                if not spec.simulated and model.mode != "live":
                    if spec.name.startswith("calendar_"):
                        raise ValueError("real_calendar_requires_live_planner")
                    if spec.name.startswith("gmail_"):
                        raise ValueError("real_gmail_requires_live_planner")
                    if spec.name.startswith("computer_"):
                        raise ValueError("real_computer_requires_live_planner")
                if not tool_allowed(actor, spec, settings):
                    raise PermissionError("tool_permission_required")
                try:
                    arguments = spec.input_model.model_validate(call.arguments)
                except ValidationError as exc:
                    raise ValueError("invalid_tool_parameters") from exc
                if (
                    spec.name == "calendar_create_event"
                    and "calendar_availability" not in selected_names
                ):
                    raise ValueError("calendar_availability_required")
                if spec.name == "calendar_create_event":
                    availability = next(
                        (
                            item.get("result")
                            for item in observations
                            if item.get("tool") == "calendar_availability"
                        ),
                        None,
                    )
                    if not isinstance(arguments, CalendarEventInput) or not isinstance(
                        availability, dict
                    ):
                        raise ValueError("calendar_availability_required")
                    if not is_calendar_slot_available(
                        arguments, availability, expected_simulated=spec.simulated
                    ):
                        raise ValueError("calendar_slot_unavailable")
                if (
                    spec.risk == "read" or (spec.risk == "low" and not spec.requires_approval)
                ) and not read_executed:
                    task.status = "executing"
                    append_event(session, task, "task.executing", {"tool": spec.name})
                    append_event(
                        session,
                        task,
                        "tool.started",
                        {"tool": spec.name, "simulated": spec.simulated},
                    )
                    result = spec.handler(arguments, ToolContext(actor.user_id, task.id))
                    session.refresh(task)
                    if task.cancellation_requested and task.status != "cancelled":
                        task.status = "cancelled"
                        task.browser_active = False
                        task.browser_paused = False
                        task.error_code = None
                        append_event(session, task, "task.cancelled", {"status": "cancelled"})
                        return task_snapshot(session, task, settings)
                    if task.status == "cancelled":
                        return task_snapshot(session, task, settings)
                    if not spec.verifier(arguments, result, ToolContext(actor.user_id, task.id)):
                        if spec.name == "controlled_browser_research":
                            browser_status = result.get("status", "unknown")
                            browser_code = (
                                browser_status
                                if browser_status
                                in {
                                    "timeout",
                                    "action_limit",
                                    "action_failed",
                                    "blocked_navigation",
                                    "blocked_target",
                                    "visual_model_unavailable",
                                }
                                else "verification_failed"
                            )
                            raise ValueError(f"browser_{browser_code}")
                        raise ValueError("tool_verification_failed")
                    task.simulated = (
                        task.simulated or spec.simulated or result.get("simulated") is True
                    )
                    observations.append({"tool": spec.name, "result": result})
                    if spec.contains_user_content:
                        private_content_seen = True
                    audit_result = spec.audit_result(result) if spec.audit_result else result
                    append_event(
                        session,
                        task,
                        "tool.completed",
                        {"tool": spec.name, "result": audit_result, "simulated": task.simulated},
                    )
                    if spec.name == "controlled_browser_research":
                        task.selected_tools = selected_names
                        task.status = "completed"
                        task.summary = result["answer"]
                        task.result = {
                            "message": result["answer"],
                            "verified": True,
                            "simulated": task.simulated,
                            "tool": spec.name,
                            "source_title": result["source_title"],
                            "source_path": result["source_path"],
                            "source_text": result["source_text"],
                            "controlled_test_site": True,
                        }
                        append_event(session, task, "task.completed", task.result)
                        return task_snapshot(session, task, settings)
                    read_executed = True
                    task.status = "planning"
                    append_event(
                        session,
                        task,
                        "task.planning",
                        {"status": "planning", "after_tool": spec.name},
                    )
                    break
                if spec.requires_approval:
                    proposed_calls.append((spec, arguments))
                    break
                if spec.risk != "read":
                    # No write action may bypass the approval policy.
                    proposed_calls.append((spec, arguments))
                    break
            if proposed_calls:
                break
            if not read_executed:
                # The model provided no safe function call; treat its text as a clarification.
                task.status = "waiting_for_input"
                task.selected_tools = selected_names
                append_event(
                    session,
                    task,
                    "task.waiting_for_input",
                    {
                        "message": (
                            "Email content was processed without storing it. "
                            "Please clarify the request."
                            if private_content_seen
                            else task.summary or "Please clarify the request."
                        )
                    },
                )
                return task_snapshot(session, task, settings, transient_summary=transient_summary)

        task.selected_tools = selected_names
        task.plan = [
            {"title": name.replace("_", " ").title(), "detail": registry[name].description}
            for name in dict.fromkeys(selected_names)
        ]
        if not proposed_calls:
            task.status = "failed"
            task.error_code = "agent_turn_limit"
            append_event(session, task, "task.failed", {"code": task.error_code})
            return task_snapshot(session, task, settings)
        if len(proposed_calls) != 1:
            raise ValueError("one_sensitive_action_per_approval")

        spec, arguments = proposed_calls[0]
        expires_at = utc_now() + timedelta(minutes=settings.approval_ttl_minutes)
        parameters = arguments.model_dump(mode="json")
        if spec.name == "movie_booking_confirm":
            from aster_backend.movie_booking import approval_view

            reservation = session.scalar(
                select(MovieBookingReservationRecord).where(
                    MovieBookingReservationRecord.user_id == actor.user_id,
                    MovieBookingReservationRecord.task_id == task.id,
                    MovieBookingReservationRecord.booking_ref == arguments.booking_ref,
                )
            )
            if reservation is None or reservation.status != "prepared":
                raise ValueError("movie_booking_not_found")
            parameters = approval_view(reservation)
        sensitive_email = spec.name == "gmail_send_email"
        digest = action_hash(
            actor.user_id,
            spec.name,
            parameters,
            expires_at,
            secret=settings.oauth_token_encryption_key if sensitive_email else None,
        )
        encrypted_parameters = (
            encrypt_tokens(settings.oauth_token_encryption_key, parameters)
            if sensitive_email
            else None
        )
        approval = ApprovalRecord(
            task_id=task.id,
            user_id=actor.user_id,
            action_name=spec.name,
            parameters={"redacted": True} if sensitive_email else parameters,
            encrypted_parameters=encrypted_parameters,
            action_hash=digest,
            idempotency_key=hashlib.sha256(f"{task.id}:{digest}".encode()).hexdigest(),
            status="pending",
            expires_at=expires_at,
        )
        session.add(approval)
        session.commit()
        session.refresh(approval)
        task.status = "waiting_for_approval"
        task.simulated = task.simulated or spec.simulated
        task.selected_tools = selected_names
        task.summary = task.summary or "Review this exact action before execution."
        append_event(
            session,
            task,
            "approval.required",
            {
                "approval_id": approval.id,
                "action": spec.name,
                **(
                    {"contains_email_content": True}
                    if sensitive_email
                    else {"parameters": parameters}
                ),
                "expires_at": expires_at.isoformat(),
                "simulated": spec.simulated,
            },
        )
    except PermissionError:
        task.status = "failed"
        task.error_code = "tool_permission_required"
        append_event(session, task, "task.failed", {"code": task.error_code})
    except ValidationError:
        task.status = "failed"
        task.error_code = "invalid_tool_parameters"
        append_event(session, task, "task.failed", {"code": task.error_code})
    except ValueError as exc:
        session.refresh(task)
        if task.status == "cancelled" or task.cancellation_requested:
            if task.status != "cancelled":
                task.status = "cancelled"
                append_event(session, task, "task.cancelled", {"status": "cancelled"})
            task.error_code = None
            return task_snapshot(session, task, settings)
        code = (
            str(exc)
            if str(exc)
            in {
                "unknown_tool",
                "invalid_tool_parameters",
                "tool_verification_failed",
                "one_sensitive_action_per_approval",
                "calendar_availability_required",
                "calendar_slot_unavailable",
                "real_calendar_requires_live_planner",
                "real_gmail_requires_live_planner",
                "real_computer_requires_live_planner",
                "agent_turn_limit",
            }
            or str(exc).startswith("browser_")
            or str(exc).startswith("movie_browser_")
            or str(exc).startswith("movie_booking_")
            or str(exc).startswith("computer_use_")
            or str(exc) == "movie_duplicate_action_blocked"
            else "invalid_tool_parameters"
        )
        task.status = "failed"
        task.error_code = code
        append_event(session, task, "task.failed", {"code": code})
    except GmailProviderError as exc:
        task.status = "failed"
        task.error_code = str(exc) if str(exc).startswith("gmail_") else "gmail_integration_failed"
        append_event(session, task, "task.failed", {"code": task.error_code})
    except CalendarProviderError:
        task.status = "failed"
        task.error_code = "calendar_integration_failed"
        append_event(session, task, "task.failed", {"code": task.error_code})
    except Exception as exc:
        code = (
            str(exc)
            if str(exc) in {"tool_call_limit", "agent_turn_limit"}
            else "agent_execution_failed"
        )
        task.status = "failed"
        task.error_code = code
        append_event(session, task, "task.failed", {"code": code})
        logger.warning(
            f"agent task failed ({type(exc).__name__})",
            extra={"task_id": task.id, "error_code": code, "error_type": type(exc).__name__},
        )
    return task_snapshot(session, task, settings)


def decide_approval(
    session: Session,
    actor: Actor,
    approval_id: str,
    decision: str,
    decision_key: str,
    registry: dict[str, ToolSpec] | None = None,
    settings: Settings | None = None,
    *,
    confirm_repeat: bool = False,
) -> TaskSnapshot:
    registry = registry or build_tool_registry()
    settings = settings or get_settings()
    approval = session.scalar(
        select(ApprovalRecord)
        .where(ApprovalRecord.id == approval_id, ApprovalRecord.user_id == actor.user_id)
        .with_for_update()
    )
    if approval is None:
        raise HTTPException(404, detail={"code": "approval_not_found"})
    task = session.scalar(
        select(TaskRecord)
        .where(TaskRecord.id == approval.task_id, TaskRecord.user_id == actor.user_id)
        .with_for_update()
    )
    if task is None:
        raise HTTPException(404, detail={"code": "task_not_found"})

    if approval.decision_idempotency_key:
        if approval.decision_idempotency_key != decision_key or approval.decision != decision:
            raise HTTPException(409, detail={"code": "approval_already_decided"})
        return task_snapshot(session, task, settings)
    if approval.status != "pending":
        raise HTTPException(409, detail={"code": "approval_not_pending"})
    if _as_utc(approval.expires_at) <= utc_now():
        approval.status = "expired"
        scrub_email_approval(approval)
        task.status = "failed"
        task.error_code = "approval_expired"
        append_event(session, task, "approval.expired", {"approval_id": approval.id})
        append_event(session, task, "task.failed", {"code": "approval_expired"})
        raise HTTPException(410, detail={"code": "approval_expired"})
    action_parameters = approval_parameters(approval, settings)
    recomputed = action_hash(
        approval.user_id,
        approval.action_name,
        action_parameters,
        approval.expires_at,
        secret=(
            settings.oauth_token_encryption_key
            if approval.action_name == "gmail_send_email"
            else None
        ),
    )
    if not hmac_compare(recomputed, approval.action_hash):
        raise HTTPException(409, detail={"code": "approval_action_changed"})

    if decision == "approve" and approval.action_name == "gmail_send_email":
        # Live sending remains disabled until the reservation and confirmation flow is verified.
        if settings.app_env != "test" or not settings.gmail_send_enabled:
            raise HTTPException(503, detail={"code": "gmail_sending_temporarily_disabled"})

    if decision == "reject":
        approval.decision_idempotency_key = decision_key
        approval.decision = decision
        approval.decided_at = utc_now()
        approval.status = "rejected"
        task.status = "rejected"
        append_event(session, task, "approval.rejected", {"approval_id": approval.id})
        scrub_email_approval(approval)
        append_event(session, task, "task.rejected", {"status": "rejected"})
        return task_snapshot(session, task, settings)

    if approval.action_name == "movie_booking_confirm":
        from aster_backend.movie_booking import approval_view

        booking_ref = action_parameters.get("booking_ref")
        reservation = session.scalar(
            select(MovieBookingReservationRecord)
            .where(
                MovieBookingReservationRecord.user_id == actor.user_id,
                MovieBookingReservationRecord.task_id == task.id,
                MovieBookingReservationRecord.booking_ref == booking_ref,
            )
            .with_for_update()
        )
        if reservation is None or reservation.status != "prepared":
            raise HTTPException(409, detail={"code": "movie_booking_reservation_changed"})
        current_parameters = approval_view(reservation)
        old_parameters = approval.parameters
        changed_fields = [
            key
            for key in (
                "movie_name",
                "theatre_name",
                "show_date_label",
                "showtime",
                "seats",
                "unit_price",
                "total_price",
            )
            if old_parameters.get(key) != current_parameters.get(key)
        ]
        if changed_fields:
            changes = [
                {
                    "field": key,
                    "approved": old_parameters.get(key),
                    "current": current_parameters.get(key),
                }
                for key in changed_fields
            ]
            approval.status = "superseded"
            approval.decision = decision
            approval.decision_idempotency_key = decision_key
            approval.decided_at = utc_now()
            expires_at = utc_now() + timedelta(minutes=settings.approval_ttl_minutes)
            replacement = ApprovalRecord(
                task_id=task.id,
                user_id=actor.user_id,
                action_name=approval.action_name,
                parameters=current_parameters,
                action_hash=action_hash(
                    actor.user_id,
                    approval.action_name,
                    current_parameters,
                    expires_at,
                ),
                idempotency_key=f"changed-{uuid4()}",
                status="pending",
                expires_at=expires_at,
            )
            session.add(replacement)
            task.status = "waiting_for_approval"
            task.error_code = None
            labels = {
                "unit_price": "price per ticket",
                "total_price": "total price",
                "show_date_label": "date",
                "showtime": "showtime",
                "movie_name": "movie",
                "theatre_name": "theatre",
                "seats": "seats",
            }
            change_text = "; ".join(
                f"{labels[item['field']]}: "
                f"{('₹' if item['field'] in {'unit_price', 'total_price'} else '')}"
                f"{item['approved']} → "
                f"{('₹' if item['field'] in {'unit_price', 'total_price'} else '')}"
                f"{item['current']}"
                for item in changes
            )
            task.result = {
                "message": (
                    "Booking details changed after your approval ("
                    f"{change_text}). Review the updated approval before checkout."
                ),
                "verified": False,
                "simulated": True,
                "approval_changes": changes,
            }
            session.commit()
            append_event(
                session,
                task,
                "approval.details_changed",
                {"changes": changes, "replacement_approval_id": replacement.id},
            )
            append_event(
                session,
                task,
                "approval.required",
                {
                    "approval_id": replacement.id,
                    "action": replacement.action_name,
                    "parameters": current_parameters,
                    "expires_at": _as_utc(expires_at).isoformat(),
                    "simulated": True,
                    "reason": "details_changed_after_approval",
                },
            )
            return task_snapshot(session, task, settings)

    spec = registry.get(approval.action_name)
    required_event = session.scalar(
        select(TaskEventRecord)
        .where(
            TaskEventRecord.task_id == task.id,
            TaskEventRecord.user_id == actor.user_id,
            TaskEventRecord.event_type == "approval.required",
        )
        .order_by(TaskEventRecord.sequence.desc())
    )
    if (
        spec is not None
        and required_event is not None
        and required_event.data.get("simulated") != spec.simulated
    ):
        raise HTTPException(409, detail={"code": "integration_mode_changed"})
    if spec is None or not spec.requires_approval or not tool_allowed(actor, spec, settings):
        raise HTTPException(403, detail={"code": "tool_permission_required"})
    if not spec.simulated and task.simulated:
        raise HTTPException(409, detail={"code": "integration_mode_changed"})
    try:
        if approval.action_name == "movie_booking_confirm":
            arguments = spec.input_model.model_validate(
                {"booking_ref": action_parameters.get("booking_ref")}
            )
        else:
            arguments = spec.input_model.model_validate(action_parameters)
    except ValidationError as exc:
        raise HTTPException(409, detail={"code": "approval_action_invalid"}) from exc

    if spec.name == "gmail_send_email":
        # Older sends may have had their approved content erased before fingerprints existed.
        # Without those details, treating a new action as distinct would risk a duplicate.
        untracked = session.scalar(
            select(ApprovalRecord.id)
            .where(
                ApprovalRecord.user_id == actor.user_id,
                ApprovalRecord.action_name == "gmail_send_email",
                ApprovalRecord.status == "approved",
                ~select(GmailExecutionReservation.id)
                .where(
                    GmailExecutionReservation.user_id == actor.user_id,
                    GmailExecutionReservation.task_id == ApprovalRecord.task_id,
                )
                .exists(),
            )
            .limit(1)
        )
        if untracked is not None:
            raise HTTPException(409, detail={"code": "gmail_historical_send_untracked"})
        try:
            account = (
                GoogleGmailAdapter(session, settings)._client(actor.user_id).account_identity()
            )
        except GmailProviderError:
            raise HTTPException(
                502, detail={"code": "gmail_account_identity_unavailable"}
            ) from None
        # Refresh may commit; re-lock and revalidate the approval before reserving.
        approval = session.scalar(
            select(ApprovalRecord)
            .where(ApprovalRecord.id == approval_id, ApprovalRecord.user_id == actor.user_id)
            .with_for_update()
        )
        if approval is None or approval.status != "pending":
            raise HTTPException(409, detail={"code": "approval_already_decided"})
        if _as_utc(approval.expires_at) <= utc_now() or not hmac_compare(
            approval.action_hash,
            action_hash(
                actor.user_id,
                approval.action_name,
                approval_parameters(approval, settings),
                approval.expires_at,
                secret=settings.oauth_token_encryption_key,
            ),
        ):
            raise HTTPException(409, detail={"code": "approval_action_changed"})
        fingerprint = gmail_action_fingerprint(
            settings.oauth_token_encryption_key, actor.user_id, account, action_parameters
        )
        try:
            with session.begin_nested():
                session.add(
                    GmailExecutionReservation(
                        user_id=actor.user_id, fingerprint=fingerprint, task_id=task.id
                    )
                )
                session.flush()
        except IntegrityError:
            reservation = session.scalar(
                select(GmailExecutionReservation)
                .where(
                    GmailExecutionReservation.user_id == actor.user_id,
                    GmailExecutionReservation.fingerprint == fingerprint,
                )
                .with_for_update()
            )
            if reservation is None:
                raise HTTPException(
                    409, detail={"code": "gmail_duplicate_action_blocked"}
                ) from None
            previous = session.scalar(
                select(TaskRecord).where(
                    TaskRecord.id == reservation.task_id, TaskRecord.user_id == actor.user_id
                )
            )
            verified = bool(
                previous
                and previous.status == "completed"
                and previous.result
                and previous.result.get("verified") is True
            )
            warning = session.scalar(
                select(TaskEventRecord)
                .where(
                    TaskEventRecord.task_id == task.id,
                    TaskEventRecord.event_type == "gmail.duplicate_warning",
                )
                .order_by(TaskEventRecord.sequence.desc())
            )
            acknowledged = bool(
                warning
                and warning.data.get("previous_task_id") == reservation.task_id
                and warning.data.get("fingerprint") == fingerprint
            )
            if not verified or not confirm_repeat or not acknowledged:
                append_event(
                    session,
                    task,
                    "gmail.duplicate_warning",
                    {
                        "previous_task_id": reservation.task_id,
                        "fingerprint": fingerprint,
                        "repeat_confirmation_available": verified,
                    },
                )
                raise HTTPException(
                    409,
                    detail={
                        "code": "gmail_duplicate_action_blocked",
                        "repeat_confirmation_available": verified,
                    },
                ) from None
            reservation.task_id = task.id
            session.flush()
    approval.decision_idempotency_key = decision_key
    approval.decision = decision
    approval.decided_at = utc_now()
    approval.status = "approved"

    task.status = "executing"
    session.commit()
    append_event(session, task, "task.executing", {"tool": spec.name})
    append_event(session, task, "tool.started", {"tool": spec.name, "simulated": spec.simulated})
    completed_tools = session.scalars(
        select(TaskEventRecord)
        .where(
            TaskEventRecord.task_id == task.id,
            TaskEventRecord.user_id == actor.user_id,
            TaskEventRecord.event_type == "tool.completed",
        )
        .order_by(TaskEventRecord.sequence)
    ).all()
    prior_tool_results = {
        event.data["tool"]: event.data["result"]
        for event in completed_tools
        if isinstance(event.data, dict)
        and isinstance(event.data.get("tool"), str)
        and isinstance(event.data.get("result"), dict)
    }
    context = ToolContext(actor.user_id, task.id, prior_tool_results)
    try:
        result = spec.handler(arguments, context)
    except Exception as exc:
        task.status = "failed"
        if isinstance(exc, MovieBookingOutcomeUnknown):
            task.status = "outcome_unknown"
            task.error_code = "movie_booking_outcome_unknown"
        elif isinstance(exc, GmailProviderError):
            task.error_code = (
                "gmail_send_outcome_unknown"
                if str(exc) in {"gmail_send_outcome_unknown", "gmail_send_verification_failed"}
                else str(exc)
                if str(exc).startswith("gmail_")
                else "gmail_integration_failed"
            )
            if task.error_code == "gmail_send_outcome_unknown":
                task.status = "outcome_unknown"
                approval.expires_at = utc_now() + timedelta(
                    hours=settings.gmail_reconciliation_retention_hours
                )
            else:
                scrub_email_approval(approval)
        elif isinstance(exc, CalendarProviderError) and str(exc) in {
            "calendar_creation_outcome_unknown",
            "calendar_verification_failed",
            "calendar_read_failed",
        }:
            task.error_code = "execution_outcome_unknown"
            task.status = "outcome_unknown"
        elif isinstance(exc, CalendarProviderError) and str(exc) == "calendar_slot_unavailable":
            task.error_code = "calendar_slot_unavailable"
        elif str(exc) == "computer_use_outcome_unknown":
            task.status = "outcome_unknown"
            task.error_code = "computer_use_outcome_unknown"
        elif str(exc).startswith("computer_use_"):
            task.error_code = str(exc)
        else:
            task.error_code = "integration_failed"
        event = "task.outcome_unknown" if task.status == "outcome_unknown" else "task.failed"
        append_event(session, task, event, {"tool": spec.name, "code": task.error_code})
        logger.warning(
            f"tool execution failed ({type(exc).__name__})",
            extra={"task_id": task.id, "error_code": task.error_code},
        )
        return task_snapshot(session, task, settings)

    task.status = "verifying"
    append_event(session, task, "task.verifying", {"tool": spec.name})
    verified = bool(spec.verifier(arguments, result, context))
    task.simulated = task.simulated or spec.simulated or result.get("simulated") is True
    if not verified:
        task.status = "outcome_unknown" if spec.name.startswith("computer_") else "failed"
        task.error_code = (
            "computer_use_outcome_unknown"
            if spec.name.startswith("computer_")
            else "result_verification_failed"
        )
        task.result = {
            "simulated": task.simulated,
            "verified": False,
            **(
                {
                    "message": (
                        "The Notepad update could not be confirmed. Inspect the Aster-opened "
                        "unsaved document before starting another task. Aster will not retry it."
                    )
                }
                if spec.name.startswith("computer_")
                else {}
            ),
        }
        append_event(
            session,
            task,
            "task.outcome_unknown" if task.status == "outcome_unknown" else "task.failed",
            {"code": task.error_code},
        )
        return task_snapshot(session, task, settings)
    task.result = {
        "verified": True,
        "simulated": task.simulated,
        "tool": spec.name,
        "output": result,
    }
    if spec.name == "gmail_send_email":
        scrub_email_approval(approval)
    task.status = "completed"
    append_event(
        session,
        task,
        "tool.completed",
        {
            "tool": spec.name,
            "result": (
                {key: value for key, value in result.items() if key not in {"message_id", "body"}}
                if spec.name == "gmail_send_email"
                else result
            ),
            "simulated": task.simulated,
        },
    )
    append_event(session, task, "task.completed", task.result)
    return task_snapshot(session, task, settings)


def hmac_compare(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(left, right)
