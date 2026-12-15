from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command: str = Field(min_length=1, max_length=4000)
    client_request_id: str = Field(min_length=8, max_length=128)

    @field_validator("command")
    @classmethod
    def normalize_command(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Command cannot be blank")
        return value


class TaskStep(BaseModel):
    title: str
    detail: str


class ApprovalSummary(BaseModel):
    approval_id: str
    action: str
    parameters: dict[str, Any]
    expires_at: datetime
    status: str


class TaskSnapshot(BaseModel):
    task_id: str
    client_request_id: str = ""
    command: str
    status: str
    sequence: int
    summary: str | None = None
    steps: list[TaskStep] = Field(default_factory=list)
    selected_tools: list[str] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    error_code: str | None = None
    simulated: bool
    browser_active: bool = False
    browser_paused: bool = False
    cancellation_requested: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float | None = None
    approval: ApprovalSummary | None = None
    created_at: datetime
    updated_at: datetime


class TaskList(BaseModel):
    items: list[TaskSnapshot]
    next_cursor: str | None = None


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    idempotency_key: str = Field(min_length=8, max_length=128)
    confirm_repeat: bool = False


class EventTicketRequest(BaseModel):
    task_id: str


class EventTicketResponse(BaseModel):
    ticket: str
    expires_in_seconds: int


class BrowserControlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["pause", "resume"]


class EventEnvelope(BaseModel):
    event_id: str
    task_id: str
    sequence: int
    occurred_at: datetime
    type: str
    data: dict[str, Any]


class UserPreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Literal["system", "light", "dark"]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    llm_provider: str
    ai_mode: Literal["live", "mock", "unavailable"]


class GmailConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    access: bool
    ai_processing: bool = False
