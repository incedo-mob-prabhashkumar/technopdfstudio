from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import BaseModel
from pypdf import PdfReader, PdfWriter

from technopdf.errors import DocumentWriteError, InvalidToolArgumentsError, ToolExecutionError
from technopdf.pdf.operations import ManagedPdfSession, rotate_pages
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.commands import build_session_executor, execute_desktop_command
from technopdf.tools.executor import CallerPolicy, ToolCommand, ToolExecutor
from technopdf.tools.registry import ToolResult, ToolSpec


@pytest.fixture
def pdf_source(tmp_path: Path) -> Path:
    path = tmp_path / "input.pdf"
    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(width=200, height=300)
    with path.open("wb") as stream:
        writer.write(stream)
    return path


def test_session_manager_stable_ids_and_close_cleanup(pdf_source: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    manager = DocumentSessionManager()
    first = manager.open(
        pdf_source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    second = manager.open(
        pdf_source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    assert first != second
    assert manager.active_id == second
    assert len(manager.list_sessions()) == 2
    path = manager.get(first).current_path
    manager.close(first)
    assert not path.exists()
    manager.close_all()
    assert manager.list_sessions() == ()
    assert manager.active_id is None


def test_undo_redo_save_marker_and_branch_invalidation(pdf_source: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    session = ManagedPdfSession(
        pdf_source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    session.apply(rotate_pages, [1], 90)
    rotated = session.current_path
    assert session.is_modified and session.can_undo
    assert PdfReader(rotated).pages[0].get("/Rotate") == 90
    session.undo(expected_revision=1)
    assert not session.is_modified
    assert session.can_redo
    with pytest.raises(DocumentWriteError, match="stale"):
        session.redo(expected_revision=1)
    session.redo(expected_revision=2)
    assert session.current_path == rotated
    saved = tmp_path / "saved.pdf"
    session.save_as(saved, approved_write_roots=(tmp_path,))
    assert not session.is_modified
    session.undo(expected_revision=3)
    assert session.is_modified
    session.apply(rotate_pages, [2], 180)
    assert not session.can_redo
    with pytest.raises(DocumentWriteError, match="stale"):
        session.undo(expected_revision=0)
    session.close()


def test_command_executor_strict_validation_stale_revision_and_audit(pdf_source: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        pdf_source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    executor = build_session_executor(manager)
    result = execute_desktop_command(
        executor,
        name="page_rotate",
        document_id=document_id,
        revision=0,
        arguments={"page_numbers": [2], "degrees": 90},
    )
    assert result.content["revision"] == 1
    assert PdfReader(manager.get(document_id).current_path).pages[1].get("/Rotate") == 90
    undo = execute_desktop_command(
        executor,
        name="doc_undo",
        document_id=document_id,
        revision=1,
        arguments={},
    )
    assert undo.content["revision"] == 2
    assert manager.get(document_id).is_modified is False
    redo = execute_desktop_command(
        executor,
        name="doc_redo",
        document_id=document_id,
        revision=2,
        arguments={},
    )
    assert redo.content["revision"] == 3
    assert manager.get(document_id).is_modified is True
    policy = CallerPolicy("agent", frozenset({"page_rotate"}), frozenset({document_id}), can_mutate=True)
    with pytest.raises(InvalidToolArgumentsError):
        executor.execute(
            "page_rotate",
            {"document_id": document_id, "expected_revision": 1, "page_numbers": [True], "degrees": 90},
            policy=policy,
            document_id=document_id,
        )
    with pytest.raises(ToolExecutionError, match="tool execution failed"):
        executor.execute(
            "page_rotate",
            {"document_id": document_id, "expected_revision": 0, "page_numbers": [1], "degrees": 90},
            policy=CallerPolicy(
                "desktop-ui",
                frozenset({"page_rotate"}),
                frozenset({document_id}),
                can_mutate=True,
                trusted_desktop=True,
            ),
            document_id=document_id,
        )
    assert [event.outcome for event in executor.audit_events] == [
        "success",
        "success",
        "success",
        "invalid_arguments",
        "failed",
    ]
    assert all(not hasattr(event, "arguments") for event in executor.audit_events)
    manager.close_all()


def test_page_insert_and_duplicate_dispatch_through_session_executor(pdf_source: Path, tmp_path: Path) -> None:
    work = tmp_path / "page-edits-work"
    work.mkdir()
    manager = DocumentSessionManager()
    document_id = manager.open(
        pdf_source,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(work,),
        working_directory=work,
    )
    executor = build_session_executor(manager)
    session = manager.get(document_id)
    initial_pages = session.page_count
    inserted = execute_desktop_command(
        executor, name="page_insert_blank", document_id=document_id, revision=0, arguments={"at": 1}
    )
    assert inserted.content["page_count"] == initial_pages + 1
    duplicated = execute_desktop_command(
        executor,
        name="page_duplicate",
        document_id=document_id,
        revision=session.revision,
        arguments={"page_numbers": [1], "at": 2},
    )
    assert duplicated.content["page_count"] == initial_pages + 2
    execute_desktop_command(executor, name="doc_undo", document_id=document_id, revision=session.revision, arguments={})
    assert session.page_count == initial_pages + 1
    execute_desktop_command(executor, name="doc_redo", document_id=document_id, revision=session.revision, arguments={})
    assert session.page_count == initial_pages + 2
    manager.close_all()


class _Args(BaseModel):
    value: int


def test_executor_requires_exact_one_use_approval_and_denies_scope() -> None:
    executor = ToolExecutor()
    spec = ToolSpec("write", "Write", "Write a file", _Args.model_json_schema(), False, True)
    executor.register(ToolCommand(spec, _Args, lambda args: ToolResult({"value": args.value}), True))
    with pytest.raises(ToolExecutionError, match="ToolExecutor"):
        executor.registry.invoke("write", {"value": 4})
    document_id = uuid4()
    policy = CallerPolicy("agent", frozenset({"write"}), frozenset({document_id}), can_mutate=True)
    args = {"value": 4}
    approval = executor.issue_approval(caller_id="agent", tool_name="write", document_id=document_id, arguments=args)
    assert executor.execute(
        "write", args, policy=policy, document_id=document_id, approval_token=approval.token
    ).content == {"value": 4}
    with pytest.raises(ToolExecutionError):
        executor.execute("write", args, policy=policy, document_id=document_id, approval_token=approval.token)
    with pytest.raises(PermissionError):
        executor.execute("write", args, policy=CallerPolicy("agent", frozenset(), frozenset(), can_mutate=True))
    assert [event.outcome for event in executor.audit_events] == ["success", "failed", "denied"]
