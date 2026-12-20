from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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
    browser_control_mode: Literal[
        "agent", "takeover_required", "human", "resume_requested", "closed"
    ] = "agent"
    browser_intervention_reason: str | None = None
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
    action: Literal["pause", "resume", "take_control"]
    save_session: bool = False


class BrowserInputRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["click", "tap", "scroll", "key", "text"]
    x: float | None = Field(default=None, ge=0, le=1280)
    y: float | None = Field(default=None, ge=0, le=800)
    direction: Literal["up", "down"] | None = None
    key: (
        Literal[
            "Enter",
            "Tab",
            "Escape",
            "Backspace",
            "Control+A",
            "ArrowUp",
            "ArrowDown",
            "ArrowLeft",
            "ArrowRight",
        ]
        | None
    ) = None
    text: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_action_payload(self):
        if self.action in {"click", "tap"} and (self.x is None or self.y is None):
            raise ValueError("browser_pointer_coordinates_required")
        if self.action == "scroll" and self.direction is None:
            raise ValueError("browser_scroll_direction_required")
        if self.action == "key" and self.key is None:
            raise ValueError("browser_key_required")
        if self.action == "text" and self.text is None:
            raise ValueError("browser_text_required")
        return self


class BrowserSavedSessionUseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(min_length=36, max_length=36)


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


class ComputerUseSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    application: Literal["notepad"] = "notepad"
    duration_minutes: int = Field(default=15, ge=1, le=15)
    confirm_local_control: Literal[True]


class ComputerUseSessionSnapshot(BaseModel):
    device_id: str
    application: Literal["notepad"]
    granted_actions: list[str]
    active: bool
    expires_at: datetime | None = None
    emergency_stop_hotkey: str


class ComputerUseTargetSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal[True]


class ComputerUseTargetCandidate(BaseModel):
    candidate_id: str
    window_id: int
    window_title: str
    tab_title: str
    tab_count: int


class ComputerUseTargetList(BaseModel):
    items: list[ComputerUseTargetCandidate]


class ComputerUseTargetSelectionSnapshot(BaseModel):
    selected: Literal[True]
    window_id: int
    window_title: str
    tab_title: str
    expires_in_seconds: int
