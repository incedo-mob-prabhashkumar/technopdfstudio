"""Stable document identity and lifecycle for managed PDF sessions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from uuid import UUID, uuid4

from technopdf.errors import DocumentWriteError
from technopdf.pdf.operations import ManagedPdfSession


@dataclass(frozen=True, slots=True)
class SessionInfo:
    """Public metadata without exposing temporary storage paths."""

    document_id: UUID
    source_path: Path
    revision: int
    page_count: int
    is_modified: bool


class DocumentSessionManager:
    """Own sessions, stable IDs, active-document selection and cleanup."""

    def __init__(self) -> None:
        self._sessions: dict[UUID, ManagedPdfSession] = {}
        self._active: UUID | None = None
        self._lock = RLock()

    def open(
        self,
        source: Path,
        *,
        approved_read_roots: tuple[Path, ...],
        approved_write_roots: tuple[Path, ...],
        working_directory: Path,
    ) -> UUID:
        session = ManagedPdfSession(
            source,
            approved_read_roots=approved_read_roots,
            approved_write_roots=approved_write_roots,
            working_directory=working_directory,
        )
        identifier = uuid4()
        with self._lock:
            self._sessions[identifier] = session
            self._active = identifier
        return identifier

    def attach(self, session: ManagedPdfSession) -> UUID:
        """Adopt a session created by an existing desktop document adapter."""
        identifier = uuid4()
        with self._lock:
            self._sessions[identifier] = session
            self._active = identifier
        return identifier

    def get(self, document_id: UUID | str) -> ManagedPdfSession:
        identifier = UUID(str(document_id))
        with self._lock:
            try:
                return self._sessions[identifier]
            except KeyError as exc:
                raise DocumentWriteError("document session is not open") from exc

    def activate(self, document_id: UUID | str) -> None:
        identifier = UUID(str(document_id))
        with self._lock:
            if identifier not in self._sessions:
                raise DocumentWriteError("document session is not open")
            self._active = identifier

    @property
    def active_id(self) -> UUID | None:
        with self._lock:
            return self._active

    def list_sessions(self) -> tuple[SessionInfo, ...]:
        with self._lock:
            return tuple(
                SessionInfo(key, session.source_path, session.revision, session.page_count, session.is_modified)
                for key, session in self._sessions.items()
            )

    def close(self, document_id: UUID | str) -> None:
        identifier = UUID(str(document_id))
        with self._lock:
            session = self._sessions.pop(identifier, None)
            if session is None:
                raise DocumentWriteError("document session is not open")
            if self._active == identifier:
                self._active = next(iter(self._sessions), None)
        session.close()

    def close_all(self) -> None:
        with self._lock:
            sessions = tuple(self._sessions.values())
            self._sessions.clear()
            self._active = None
        for session in sessions:
            session.close()
