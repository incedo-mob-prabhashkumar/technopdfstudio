"""Actual PDF persistence, history, and refusals for added text properties."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from technopdf.errors import ToolExecutionError
from technopdf.pdf.creation import (
    add_text_to_page,
    create_text_pdf,
    delete_added_text,
    list_added_text_placements,
    move_added_text,
    resize_added_text_font,
)
from technopdf.pdf.operations import UnsupportedDocumentError
from technopdf.pdf.render import PdfiumRenderer
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.commands import build_session_executor, execute_desktop_command


def _fixture(tmp_path: Path) -> tuple[Path, str]:
    source, added = tmp_path / "source.pdf", tmp_path / "added.pdf"
    create_text_pdf(source, "Retained source content", approved_write_roots=(tmp_path,))
    add_text_to_page(
        source,
        added,
        1,
        "Property block",
        72,
        500,
        12,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    return added, list_added_text_placements(added, 1)[0].text_id


def _render(path: Path) -> bytes:
    renderer = PdfiumRenderer(path)
    try:
        return renderer.render_page(1, 0.5)
    finally:
        renderer.close()


def test_added_text_style_delete_history_save_and_reopen(tmp_path: Path) -> None:
    added, text_id = _fixture(tmp_path)
    original = added.read_bytes()
    initial_render = _render(added)
    manager = DocumentSessionManager()
    document_id = manager.open(
        added,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        working_directory=tmp_path,
    )
    executor, session = build_session_executor(manager), manager.get(document_id)

    def command(name: str, arguments: dict[str, object]) -> None:
        execute_desktop_command(
            executor,
            name=name,
            document_id=document_id,
            revision=session.revision,
            arguments=arguments,
        )

    try:
        selected = {"page_number": 1, "text_id": text_id}
        command("text_style_added", {**selected, "font_size": 24.0})
        placement = list_added_text_placements(session.current_path, 1)[0]
        assert placement.font_size == 24
        assert placement.bounds[0] == 72
        assert placement.text == "Property block"
        assert "Retained source content" in PdfReader(session.current_path).pages[0].extract_text()
        assert _render(session.current_path) != initial_render
        saved = session.save_as(tmp_path / "styled.pdf", approved_write_roots=(tmp_path,))
        assert list_added_text_placements(saved, 1)[0].font_size == 24
        command("text_delete_added", selected)
        assert list_added_text_placements(session.current_path, 1) == ()
        assert "Property block" not in PdfReader(session.current_path).pages[0].extract_text()
        assert "Retained source content" in PdfReader(session.current_path).pages[0].extract_text()
        _render(session.current_path)
        deleted = session.save_as(tmp_path / "deleted.pdf", approved_write_roots=(tmp_path,))
        assert "Property block" not in PdfReader(deleted).pages[0].extract_text()
        command("doc_undo", {})
        assert list_added_text_placements(session.current_path, 1)[0].font_size == 24
        command("doc_undo", {})
        assert list_added_text_placements(session.current_path, 1)[0].font_size == 12
        command("doc_redo", {})
        command("doc_redo", {})
        assert list_added_text_placements(session.current_path, 1) == ()
        assert added.read_bytes() == original
    finally:
        manager.close_all()


def test_added_text_properties_refuse_overflow_and_stale_commands_without_revision_change(tmp_path: Path) -> None:
    added, text_id = _fixture(tmp_path)
    manager = DocumentSessionManager()
    document_id = manager.open(
        added,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
        working_directory=tmp_path,
    )
    executor, session = build_session_executor(manager), manager.get(document_id)
    try:
        before = session.current_path.read_bytes()
        with pytest.raises(ToolExecutionError):
            execute_desktop_command(
                executor,
                name="text_style_added",
                document_id=document_id,
                revision=0,
                arguments={"page_number": 1, "text_id": text_id, "font_size": 200.0},
            )
        assert session.revision == 0
        assert session.current_path.read_bytes() == before
        execute_desktop_command(
            executor,
            name="text_delete_added",
            document_id=document_id,
            revision=0,
            arguments={"page_number": 1, "text_id": text_id},
        )
        with pytest.raises(ToolExecutionError):
            execute_desktop_command(
                executor,
                name="text_delete_added",
                document_id=document_id,
                revision=0,
                arguments={"page_number": 1, "text_id": text_id},
            )
        assert session.revision == 1
    finally:
        manager.close_all()


def test_font_size_supports_fractionally_moved_added_text(tmp_path: Path) -> None:
    source, text_id = _fixture(tmp_path)
    moved, styled = tmp_path / "moved.pdf", tmp_path / "styled-moved.pdf"
    move_added_text(
        source,
        moved,
        1,
        text_id,
        0.12345678,
        0.7654321,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    resize_added_text_font(
        moved,
        styled,
        1,
        text_id,
        18.0,
        approved_read_roots=(tmp_path,),
        approved_write_roots=(tmp_path,),
    )
    placement = list_added_text_placements(styled, 1)[0]
    assert placement.font_size == 18
    assert placement.bounds[0] == pytest.approx(72.12345678)
    assert "Retained source content" in PdfReader(styled).pages[0].extract_text()


@pytest.mark.parametrize("operation", [delete_added_text, resize_added_text_font])
def test_added_text_properties_refuse_untagged_and_mixed_streams(tmp_path: Path, operation: object) -> None:
    added, text_id = _fixture(tmp_path)
    reader = PdfReader(added)
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    reference = writer.pages[0][NameObject("/Contents")][-1]
    stream = reference.get_object()
    stream.set_data(stream.get_data() + b"\n0 0 20 20 re f\n")
    mixed = tmp_path / "mixed.pdf"
    writer.write(mixed)
    destination = tmp_path / "refused.pdf"
    extra = {"font_size": 24.0} if operation is resize_added_text_font else {}
    for source, identifier in ((added, str(uuid4())), (mixed, text_id)):
        with pytest.raises(UnsupportedDocumentError):
            operation(  # type: ignore[operator]
                source,
                destination,
                1,
                identifier,
                approved_read_roots=(tmp_path,),
                approved_write_roots=(tmp_path,),
                **extra,
            )
        assert not destination.exists()
