"""Typed command execution, permission checks, approvals and local audit events."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ValidationError

from technopdf.errors import InvalidToolArgumentsError, ToolExecutionError
from technopdf.tools.registry import ToolRegistry, ToolResult, ToolSpec


@dataclass(frozen=True, slots=True)
class CallerPolicy:
    """Executor-enforced caller permissions; agent callers are least-privilege."""

    caller_id: str
    allowed_tools: frozenset[str]
    allowed_documents: frozenset[UUID]
    can_mutate: bool = False
    trusted_desktop: bool = False
    allowed_read_roots: tuple[Path, ...] = ()
    allowed_write_roots: tuple[Path, ...] = ()


@dataclass(frozen=True, slots=True)
class Approval:
    """Short-lived approval bound to caller, tool, document and argument digest."""

    token: UUID
    caller_id: str
    tool_name: str
    document_id: UUID | None
    arguments_digest: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class AuditEvent:
    event_id: UUID
    timestamp: datetime
    caller_id: str
    tool_name: str
    document_id: UUID | None
    outcome: str
    duration_ms: int
    error_type: str | None = None


@dataclass(frozen=True, slots=True)
class ToolCommand:
    spec: ToolSpec
    arguments_model: type[BaseModel]
    handler: Callable[[BaseModel], ToolResult]
    requires_approval: bool = False


def _digest(value: object) -> str:
    import hashlib
    import json

    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


class ToolExecutor:
    """Single dispatch gate used by native UI and future MCP/agent callers."""

    def __init__(self, registry: ToolRegistry | None = None) -> None:
        self.registry = registry or ToolRegistry()
        self._commands: dict[str, ToolCommand] = {}
        self._approvals: dict[UUID, Approval] = {}
        self._events: list[AuditEvent] = []
        self._lock = RLock()
        self._max_audit_events = 1000

    @property
    def audit_events(self) -> tuple[AuditEvent, ...]:
        with self._lock:
            return tuple(self._events)

    def register(self, command: ToolCommand) -> None:
        with self._lock:
            if command.spec.input_schema != command.arguments_model.model_json_schema():
                raise ValueError("tool schema must exactly match its Pydantic argument model")
            self.registry.register(command.spec, lambda _arguments: ToolResult({}))
            self._commands[command.spec.name] = command

    def issue_approval(
        self,
        *,
        caller_id: str,
        tool_name: str,
        document_id: UUID | None,
        arguments: dict[str, Any],
        lifetime_seconds: int = 120,
    ) -> Approval:
        approval = Approval(
            uuid4(),
            caller_id,
            tool_name,
            document_id,
            _digest(arguments),
            datetime.now(UTC) + timedelta(seconds=max(1, min(lifetime_seconds, 600))),
        )
        with self._lock:
            self._approvals[approval.token] = approval
        return approval

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        policy: CallerPolicy,
        document_id: UUID | None = None,
        approval_token: UUID | None = None,
    ) -> ToolResult:
        started = time.monotonic()
        outcome = "success"
        error_type: str | None = None
        audit_document_id = document_id
        command = self._commands.get(name)
        try:
            if command is None:
                raise InvalidToolArgumentsError("tool is not registered")
            try:
                parsed = command.arguments_model.model_validate(arguments, strict=True)
            except ValidationError as exc:
                raise InvalidToolArgumentsError("arguments did not match the tool schema") from exc
            _enforce_file_roots(parsed, policy)
            embedded_id = getattr(parsed, "document_id", None)
            if embedded_id is not None:
                if document_id is not None and embedded_id != document_id:
                    raise PermissionError("document scope does not match command arguments")
                audit_document_id = embedded_id
            if name not in policy.allowed_tools:
                raise PermissionError("caller is not allowed to use this tool")
            if audit_document_id is not None and audit_document_id not in policy.allowed_documents:
                raise PermissionError("caller is not allowed to access this document")
            if not command.spec.read_only and not policy.can_mutate:
                raise PermissionError("caller is not allowed to modify documents")
            if command.requires_approval and not policy.trusted_desktop:
                self._consume_approval(approval_token, policy, command, audit_document_id, arguments)
            return command.handler(parsed)
        except PermissionError as exc:
            outcome, error_type = "denied", type(exc).__name__
            raise
        except InvalidToolArgumentsError as exc:
            outcome, error_type = "invalid_arguments", type(exc).__name__
            raise
        except Exception as exc:
            outcome, error_type = "failed", type(exc).__name__
            if isinstance(exc, ToolExecutionError):
                raise
            raise ToolExecutionError("tool execution failed") from exc
        finally:
            with self._lock:
                self._events.append(
                    AuditEvent(
                        uuid4(),
                        datetime.now(UTC),
                        policy.caller_id,
                        name,
                        audit_document_id,
                        outcome,
                        int((time.monotonic() - started) * 1000),
                        error_type,
                    )
                )
                if len(self._events) > self._max_audit_events:
                    del self._events[: len(self._events) - self._max_audit_events]

    def _consume_approval(
        self,
        token: UUID | None,
        policy: CallerPolicy,
        command: ToolCommand,
        document_id: UUID | None,
        arguments: dict[str, Any],
    ) -> None:
        from technopdf.errors import ToolExecutionError

        with self._lock:
            approval = self._approvals.pop(token, None) if token else None
        if (
            approval is None
            or approval.expires_at <= datetime.now(UTC)
            or approval.caller_id != policy.caller_id
            or approval.tool_name != command.spec.name
            or approval.document_id != document_id
            or approval.arguments_digest != _digest(arguments)
        ):
            raise ToolExecutionError("a matching unexpired approval is required")


def _enforce_file_roots(arguments: BaseModel, policy: CallerPolicy) -> None:
    """Ensure file-operation roots in the typed request are within caller policy."""
    for field_name, allowed_roots in (
        ("approved_read_roots", policy.allowed_read_roots),
        ("approved_write_roots", policy.allowed_write_roots),
    ):
        requested_roots = getattr(arguments, field_name, None)
        if requested_roots is None:
            continue
        for requested in requested_roots:
            requested_path = Path(requested).expanduser().resolve(strict=False)
            if not any(_is_within(requested_path, Path(root)) for root in allowed_roots):
                raise PermissionError("requested file root is outside caller policy")


def _is_within(path: Path, root: Path) -> bool:
    resolved_root = root.expanduser().resolve(strict=False)
    try:
        path.relative_to(resolved_root)
        return True
    except ValueError:
        return False
