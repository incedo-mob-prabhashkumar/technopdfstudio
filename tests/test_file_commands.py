from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from technopdf.errors import ToolExecutionError
from technopdf.pdf.export import ImageFormat
from technopdf.sessions import DocumentSessionManager
from technopdf.tools.commands import build_session_executor, execute_desktop_file_command
from technopdf.tools.executor import CallerPolicy


@pytest.fixture
def source_pdf(tmp_path: Path) -> Path:
    source = tmp_path / "source.pdf"
    writer = PdfWriter()
    for text in ("ALPHA", "BETA", "GAMMA"):
        page = writer.add_blank_page(width=300, height=500)
        font = DictionaryObject(
            {
                NameObject("/F1"): DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                    }
                )
            }
        )
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): font})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 18 Tf 50 400 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with source.open("wb") as output:
        writer.write(output)
    return source


@pytest.fixture
def executor():
    return build_session_executor(DocumentSessionManager())


def _call(executor, tmp_path: Path, name: str, arguments: dict[str, object], *, writes: bool = True):
    write_roots = (tmp_path,) if writes else ()
    return execute_desktop_file_command(
        executor,
        name=name,
        arguments=arguments,
        approved_read_roots=(tmp_path,),
        approved_write_roots=write_roots,
    )


def test_merge_split_and_extract_use_the_shared_executor(source_pdf: Path, executor, tmp_path: Path) -> None:
    second = tmp_path / "second.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=250, height=350)
    with second.open("wb") as output:
        writer.write(output)

    merged = _call(
        executor,
        tmp_path,
        "doc_combine",
        {"sources": (source_pdf, second), "destination": tmp_path / "merged.pdf"},
    )
    assert merged.content["page_count"] == 4
    assert len(PdfReader(merged.content["destination"]).pages) == 4

    split_dir = tmp_path / "split"
    split_dir.mkdir()
    split = _call(
        executor,
        tmp_path,
        "doc_split",
        {
            "source": source_pdf,
            "output_directory": split_dir,
            "ranges": ({"first_page": 1, "last_page": 2}, {"first_page": 3, "last_page": 3}),
        },
    )
    assert [item["page_count"] for item in split.content["outputs"]] == [2, 1]
    assert len(PdfReader(split.content["outputs"][1]["destination"]).pages) == 1

    extracted = _call(
        executor,
        tmp_path,
        "page_extract",
        {"source": source_pdf, "destination": tmp_path / "extract.pdf", "page_numbers": (3, 1)},
    )
    assert extracted.content["page_count"] == 2
    texts = [page.extract_text() or "" for page in PdfReader(extracted.content["destination"]).pages]
    assert "GAMMA" in texts[0] and "ALPHA" in texts[1]


def test_text_search_extract_and_export_are_executor_commands(source_pdf: Path, executor, tmp_path: Path) -> None:
    found = _call(
        executor,
        tmp_path,
        "text_find",
        {"source": source_pdf, "query": "beta"},
        writes=False,
    )
    assert found.content["hits"][0]["page_number"] == 2
    assert found.content["hits"][0]["match_count"] == 1

    extracted = _call(
        executor,
        tmp_path,
        "text_extract",
        {"source": source_pdf, "page_numbers": (1, 3)},
        writes=False,
    )
    assert [page["page_number"] for page in extracted.content["pages"]] == [1, 3]
    assert "ALPHA" in extracted.content["pages"][0]["text"]

    text_file = _call(
        executor,
        tmp_path,
        "text_export",
        {"source": source_pdf, "destination": tmp_path / "source.txt"},
    )
    assert "BETA" in Path(text_file.content["destination"]).read_text(encoding="utf-8")


def test_image_export_runs_through_executor_and_refuses_overwrite(source_pdf: Path, executor, tmp_path: Path) -> None:
    output_dir = tmp_path / "images"
    output_dir.mkdir()
    result = _call(
        executor,
        tmp_path,
        "page_export_image",
        {
            "source": source_pdf,
            "output_directory": output_dir,
            "page_numbers": (2,),
            "image_format": ImageFormat.PNG,
            "dpi": 72,
        },
    )
    image_path = Path(result.content["outputs"][0])
    assert image_path.is_file()
    assert image_path.stat().st_size > 0
    assert executor.audit_events[-1].outcome == "success"

    with pytest.raises(Exception, match="tool execution failed"):
        _call(
            executor,
            tmp_path,
            "page_export_image",
            {
                "source": source_pdf,
                "output_directory": output_dir,
                "page_numbers": (2,),
                "image_format": ImageFormat.PNG,
                "dpi": 72,
            },
        )


def test_executor_enforces_approved_roots_before_file_io(source_pdf: Path, executor, tmp_path: Path) -> None:
    outside = tmp_path.parent
    arguments = {
        "source": source_pdf,
        "query": "ALPHA",
        "approved_read_roots": (outside,),
        "approved_write_roots": (),
    }
    with pytest.raises(PermissionError, match="outside caller policy"):
        executor.execute(
            "text_find",
            arguments,
            policy=CallerPolicy(
                "desktop-ui",
                frozenset({"text_find"}),
                frozenset(),
                allowed_read_roots=(tmp_path,),
            ),
        )


def test_write_commands_require_approval_for_non_desktop_callers(source_pdf: Path, executor, tmp_path: Path) -> None:
    with pytest.raises(ToolExecutionError, match="matching unexpired approval"):
        executor.execute(
            "text_export",
            {
                "source": source_pdf,
                "destination": tmp_path / "must-not-exist.txt",
                "approved_read_roots": (tmp_path,),
                "approved_write_roots": (tmp_path,),
            },
            policy=CallerPolicy(
                "service",
                frozenset({"text_export"}),
                frozenset(),
                can_mutate=True,
                allowed_read_roots=(tmp_path,),
                allowed_write_roots=(tmp_path,),
            ),
        )
    assert not (tmp_path / "must-not-exist.txt").exists()
