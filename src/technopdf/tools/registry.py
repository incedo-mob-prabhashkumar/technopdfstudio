"""Protocol and data contracts for the unified typed tool registry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Stable, transport-neutral declaration of one application tool."""

    name: str
    title: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool
    destructive: bool


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Structured result returned by a tool implementation."""

    content: dict[str, Any]


@runtime_checkable
class ToolHandler(Protocol):
    """Callable service implementation behind a tool declaration."""

    def __call__(self, arguments: dict[str, Any]) -> ToolResult: ...


@runtime_checkable
class RegistryProtocol(Protocol):
    """Unified interface used by desktop and future local MCP dispatchers."""

    def list_tools(self) -> tuple[ToolSpec, ...]: ...

    def invoke(self, name: str, arguments: dict[str, Any]) -> ToolResult: ...


class ToolRegistry:
    """Concrete immutable-schema registry with strict duplicate rejection."""

    def __init__(self) -> None:
        self._tools: dict[str, tuple[ToolSpec, ToolHandler]] = {}

    def register(self, spec: ToolSpec, handler: ToolHandler) -> None:
        if spec.name in self._tools:
            raise ValueError(f"tool is already registered: {spec.name}")
        self._tools[spec.name] = (spec, handler)

    def list_tools(self) -> tuple[ToolSpec, ...]:
        return tuple(spec for spec, _handler in self._tools.values())

    def invoke(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        try:
            _spec, handler = self._tools[name]
        except KeyError as exc:
            from technopdf.errors import UnknownToolError

            raise UnknownToolError(f"unknown tool: {name}") from exc
        del arguments, handler
        from technopdf.errors import ToolExecutionError

        raise ToolExecutionError("direct registry calls are disabled; use the policy-enforcing ToolExecutor")
