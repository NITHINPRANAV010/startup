import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from aster_backend.agent import AgentModel
from aster_backend.auth import Actor
from aster_backend.config import Settings, get_settings
from aster_backend.events import broker
from aster_backend.google_calendar import CalendarProviderError
from aster_backend.models import ApprovalRecord, TaskEventRecord, TaskRecord, utc_now
from aster_backend.schemas import ApprovalSummary, CommandRequest, TaskSnapshot
from aster_backend.tools import (
    CalendarEventInput,
    ToolContext,
    ToolSpec,
    build_tool_registry,
    is_calendar_slot_available,
)

logger = logging.getLogger(__name__)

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


def action_hash(user_id: str, action: str, parameters: dict[str, Any], expires_at: datetime) -> str:
    payload = {
        "user_id": user_id,
        "action": action,
        "parameters": parameters,
        "expires_at": _as_utc(expires_at).isoformat(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def append_event(
    session: Session, task: TaskRecord, event_type: str, data: dict[str, Any]
) -> TaskEventRecord:
    task.sequence += 1
    task.updated_at = utc_now()
    event = TaskEventRecord(
        task_id=task.id,
        user_id=task.user_id,
        sequence=task.sequence,
        event_type=event_type,
        data=data,
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    broker.publish(event)
    logger.info("task event", extra={"task_id": task.id, "event_type": event_type})
    return event


def task_snapshot(session: Session, task: TaskRecord) -> TaskSnapshot:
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
            parameters=approval.parameters,
            expires_at=_as_utc(approval.expires_at),
            status=approval.status,
        )
    return TaskSnapshot(
        task_id=task.id,
        command=task.command,
        status=task.status,
        sequence=task.sequence,
        summary=task.summary,
        steps=task.plan or [],
        selected_tools=task.selected_tools or [],
        result=task.result,
        error_code=task.error_code,
        simulated=task.simulated,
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
        return task_snapshot(session, existing)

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

    try:
        for _ in range(settings.max_agent_turns):
            turn = model.next_turn(
                task.command,
                [registry[name].llm_declaration() for name in sorted(registry)],
                observations,
            )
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
                task.summary = turn.text[:3000]
            if not turn.tool_calls:
                if proposed_calls:
                    break
                if observations:
                    task.status = "completed"
                    task.result = {
                        "message": turn.text or "Read-only task completed.",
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
                return task_snapshot(session, task)

            # Execute at most one read tool per model turn so the next plan uses its result.
            read_executed = False
            for call in turn.tool_calls:
                tool_calls_count += 1
                if tool_calls_count > settings.max_agent_turns * 2:
                    raise RuntimeError("tool_call_limit")
                spec = registry.get(call.name)
                if spec is None:
                    raise ValueError("unknown_tool")
                if (
                    not spec.simulated
                    and spec.name.startswith("calendar_")
                    and model.mode != "live"
                ):
                    raise ValueError("real_calendar_requires_live_planner")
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
                if spec.risk == "read" and not read_executed:
                    append_event(
                        session,
                        task,
                        "tool.started",
                        {"tool": spec.name, "simulated": spec.simulated},
                    )
                    result = spec.handler(arguments, ToolContext(actor.user_id, task.id))
                    if not spec.verifier(arguments, result, ToolContext(actor.user_id, task.id)):
                        raise ValueError("tool_verification_failed")
                    task.simulated = (
                        task.simulated or spec.simulated or result.get("simulated") is True
                    )
                    selected_names.append(spec.name)
                    observations.append({"tool": spec.name, "result": result})
                    append_event(
                        session,
                        task,
                        "tool.completed",
                        {"tool": spec.name, "result": result, "simulated": task.simulated},
                    )
                    read_executed = True
                    break
                if spec.requires_approval:
                    proposed_calls.append((spec, arguments))
                    selected_names.append(spec.name)
                    break
                if spec.risk != "read":
                    # No write action may bypass the approval policy.
                    proposed_calls.append((spec, arguments))
                    selected_names.append(spec.name)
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
                    {"message": task.summary or "Please clarify the request."},
                )
                return task_snapshot(session, task)

        task.selected_tools = selected_names
        task.plan = [
            {"title": name.replace("_", " ").title(), "detail": registry[name].description}
            for name in dict.fromkeys(selected_names)
        ]
        if not proposed_calls:
            task.status = "failed"
            task.error_code = "agent_turn_limit"
            append_event(session, task, "task.failed", {"code": task.error_code})
            return task_snapshot(session, task)
        if len(proposed_calls) != 1:
            raise ValueError("one_sensitive_action_per_approval")

        spec, arguments = proposed_calls[0]
        expires_at = utc_now() + timedelta(minutes=settings.approval_ttl_minutes)
        parameters = arguments.model_dump(mode="json")
        digest = action_hash(actor.user_id, spec.name, parameters, expires_at)
        approval = ApprovalRecord(
            task_id=task.id,
            user_id=actor.user_id,
            action_name=spec.name,
            parameters=parameters,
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
                "parameters": parameters,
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
            }
            else "invalid_tool_parameters"
        )
        task.status = "failed"
        task.error_code = code
        append_event(session, task, "task.failed", {"code": code})
    except CalendarProviderError:
        task.status = "failed"
        task.error_code = "calendar_integration_failed"
        append_event(session, task, "task.failed", {"code": task.error_code})
    except Exception as exc:
        code = str(exc) if str(exc) == "tool_call_limit" else "agent_execution_failed"
        task.status = "failed"
        task.error_code = code
        append_event(session, task, "task.failed", {"code": code})
        logger.warning("agent task failed", extra={"task_id": task.id, "error_code": code})
    return task_snapshot(session, task)


def decide_approval(
    session: Session,
    actor: Actor,
    approval_id: str,
    decision: str,
    decision_key: str,
    registry: dict[str, ToolSpec] | None = None,
    settings: Settings | None = None,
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
        return task_snapshot(session, task)
    if approval.status != "pending":
        raise HTTPException(409, detail={"code": "approval_not_pending"})
    if _as_utc(approval.expires_at) <= utc_now():
        approval.status = "expired"
        task.status = "failed"
        task.error_code = "approval_expired"
        append_event(session, task, "approval.expired", {"approval_id": approval.id})
        append_event(session, task, "task.failed", {"code": "approval_expired"})
        raise HTTPException(410, detail={"code": "approval_expired"})
    recomputed = action_hash(
        approval.user_id, approval.action_name, approval.parameters, approval.expires_at
    )
    if not hmac_compare(recomputed, approval.action_hash):
        raise HTTPException(409, detail={"code": "approval_action_changed"})

    approval.decision_idempotency_key = decision_key
    approval.decision = decision
    approval.decided_at = utc_now()
    approval.status = "approved" if decision == "approve" else "rejected"
    if decision == "reject":
        task.status = "rejected"
        append_event(session, task, "approval.rejected", {"approval_id": approval.id})
        append_event(session, task, "task.rejected", {"status": "rejected"})
        return task_snapshot(session, task)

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
        arguments = spec.input_model.model_validate(approval.parameters)
    except ValidationError as exc:
        raise HTTPException(409, detail={"code": "approval_action_invalid"}) from exc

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
        if isinstance(exc, CalendarProviderError) and str(exc) in {
            "calendar_creation_outcome_unknown",
            "calendar_verification_failed",
            "calendar_read_failed",
        }:
            task.error_code = "execution_outcome_unknown"
        elif isinstance(exc, CalendarProviderError) and str(exc) == "calendar_slot_unavailable":
            task.error_code = "calendar_slot_unavailable"
        else:
            task.error_code = "integration_failed"
        append_event(session, task, "tool.failed", {"tool": spec.name, "code": task.error_code})
        append_event(session, task, "task.failed", {"code": task.error_code})
        logger.warning(
            "tool execution failed", extra={"task_id": task.id, "error_code": task.error_code}
        )
        return task_snapshot(session, task)

    task.status = "verifying"
    append_event(session, task, "task.verifying", {"tool": spec.name})
    verified = bool(spec.verifier(arguments, result, context))
    task.simulated = task.simulated or spec.simulated or result.get("simulated") is True
    if not verified:
        task.status = "failed"
        task.error_code = "result_verification_failed"
        task.result = {"simulated": task.simulated, "verified": False}
        append_event(session, task, "task.failed", {"code": task.error_code})
        return task_snapshot(session, task)
    task.result = {
        "verified": True,
        "simulated": task.simulated,
        "tool": spec.name,
        "output": result,
    }
    task.status = "completed"
    append_event(
        session,
        task,
        "tool.completed",
        {"tool": spec.name, "result": result, "simulated": task.simulated},
    )
    append_event(session, task, "task.completed", task.result)
    return task_snapshot(session, task)


def hmac_compare(left: str, right: str) -> bool:
    import hmac

    return hmac.compare_digest(left, right)
