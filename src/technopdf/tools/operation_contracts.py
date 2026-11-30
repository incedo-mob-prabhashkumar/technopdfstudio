"""Typed, transport-neutral schemas for implemented document operations.

These declarations prepare the shared registry boundary. They do not install
handlers or expose arbitrary filesystem access; a future executor must inject
approved roots and require approval for destructive calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from technopdf.tools.registry import ToolSpec


@dataclass(frozen=True, slots=True)
class OperationContract:
    """Python service mapping plus the upstream PDFCraft tool identity."""

    spec: ToolSpec
    python_service: str
    upstream_name: str
    schema_note: str | None = None


def _spec(
    name: str,
    title: str,
    description: str,
    properties: dict[str, Any],
    required: list[str],
    *,
    read_only: bool,
    destructive: bool,
) -> ToolSpec:
    return ToolSpec(
        name=name,
        title=title,
        description=description,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        read_only=read_only,
        destructive=destructive,
    )


_positive_page = {"type": "integer", "minimum": 1, "description": "One-based page number."}
_path = {"type": "string", "minLength": 1}
_page_list = {"type": "array", "items": _positive_page, "minItems": 1}

OPERATION_CONTRACTS: tuple[OperationContract, ...] = (
    OperationContract(
        _spec(
            "doc_combine",
            "Combine PDFs",
            "Merge two or more local PDFs in order into a new PDF.",
            {"sources": {"type": "array", "items": _path, "minItems": 2}, "destination": _path},
            ["sources", "destination"],
            read_only=False,
            destructive=False,
        ),
        "merge_pdfs",
        "doc_combine",
        "Python subset accepts PDFs only; no Office/image conversion, passwords, groups, or form-conflict policy.",
    ),
    OperationContract(
        _spec(
            "doc_split",
            "Split PDF",
            "Split a local PDF into individual pages or caller-specified inclusive one-based ranges.",
            {
                "source": _path,
                "output_directory": _path,
                "ranges": {
                    "type": ["array", "null"],
                    "items": {
                        "type": "object",
                        "properties": {"first_page": _positive_page, "last_page": _positive_page},
                        "required": ["first_page", "last_page"],
                        "additionalProperties": False,
                    },
                },
            },
            ["source", "output_directory"],
            read_only=False,
            destructive=False,
        ),
        "split_pdf",
        "doc_split",
        "Python supports inclusive page ranges or one-file-per-page; bookmark and size-based splitting "
        "are not implemented.",
    ),
    OperationContract(
        _spec(
            "page_extract",
            "Extract pages",
            "Copy selected one-based pages, in the requested order, to a new PDF.",
            {"source": _path, "destination": _path, "page_numbers": _page_list},
            ["source", "destination", "page_numbers"],
            read_only=False,
            destructive=False,
        ),
        "extract_pages",
        "page_extract",
        "Python returns one validated PDF output; it does not mutate an open source document.",
    ),
    OperationContract(
        _spec(
            "page_rotate",
            "Rotate pages",
            "Rotate selected one-based pages clockwise by a multiple of 90 degrees into a new PDF.",
            {
                "source": _path,
                "destination": _path,
                "page_numbers": _page_list,
                "degrees": {"type": "integer", "multipleOf": 90},
            },
            ["source", "destination", "page_numbers", "degrees"],
            read_only=False,
            destructive=True,
        ),
        "rotate_pages",
        "page_rotate",
        "The Python contract writes a separate output; it does not expose PDFCraft subset/orientation filters.",
    ),
    OperationContract(
        _spec(
            "page_delete",
            "Delete pages",
            "Write a copy without the selected one-based pages; at least one page must remain.",
            {"source": _path, "destination": _path, "page_numbers": _page_list},
            ["source", "destination", "page_numbers"],
            read_only=False,
            destructive=True,
        ),
        "delete_pages",
        "page_delete",
        "Python writes a new output and refuses deleting every page; no in-place session mutation is "
        "exposed by this contract.",
    ),
    OperationContract(
        _spec(
            "page_move",
            "Reorder pages",
            "Write pages in the supplied one-based order; repeated numbers intentionally duplicate pages.",
            {"source": _path, "destination": _path, "page_order": _page_list},
            ["source", "destination", "page_order"],
            read_only=False,
            destructive=True,
        ),
        "reorder_pages",
        "page_move",
        "Schema differs: Python accepts a complete ordered page list; upstream moves selected pages to "
        "a target position.",
    ),
    OperationContract(
        _spec(
            "text_extract",
            "Extract text",
            "Extract text from selected pages or the complete local PDF.",
            {"source": _path, "page_numbers": {"type": ["array", "null"], "items": _positive_page}},
            ["source"],
            read_only=True,
            destructive=False,
        ),
        "extract_document_text",
        "text_extract",
        "Python currently returns plain text only; upstream has optional HTML, rectangles, and exclusions.",
    ),
    OperationContract(
        _spec(
            "text_find",
            "Find text",
            "Search local page text with optional case-sensitive matching and one-based result pages.",
            {"source": _path, "query": {"type": "string", "minLength": 1}, "case_sensitive": {"type": "boolean"}},
            ["source", "query"],
            read_only=True,
            destructive=False,
        ),
        "find_text",
        "text_find",
        "Python returns one result per matching page with a snippet and count; it does not return glyph "
        "rectangles or continuation tokens.",
    ),
    OperationContract(
        _spec(
            "page_render",
            "Render page",
            "Render one one-based page to PNG bytes at the requested DPI.",
            {"source": _path, "page_number": _positive_page, "dpi": {"type": "integer", "minimum": 36, "maximum": 600}},
            ["source", "page_number"],
            read_only=True,
            destructive=False,
        ),
        "PdfiumRenderer.render_page",
        "page_render",
        "Python supports bounded PNG rendering through pypdfium2; it does not return upstream render warnings/tiles.",
    ),
    OperationContract(
        _spec(
            "doc_save",
            "Save PDF As",
            "Atomically save the current managed PDF revision to an explicitly approved destination.",
            {"destination": _path},
            ["destination"],
            read_only=False,
            destructive=False,
        ),
        "ManagedPdfSession.save_as",
        "doc_save",
        "The future session executor must supply the selected output directory as an approved write root.",
    ),
)


def list_operation_contracts() -> tuple[OperationContract, ...]:
    """Return stable schemas for implemented operations; no handlers are attached."""
    return OPERATION_CONTRACTS
