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
class ToolRegistry(Protocol):
    """Unified interface used by desktop and future local MCP dispatchers."""

    def list_tools(self) -> tuple[ToolSpec, ...]: ...

    def invoke(self, name: str, arguments: dict[str, Any]) -> ToolResult: ...
