from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    RectangleObject,
    TextStringObject,
)

import technopdf.api.app as api_module
from technopdf.api.app import create_app  # noqa: E402
from technopdf.pdf.creation import create_text_pdf  # noqa: E402
from technopdf.pdf.render import PdfiumRenderer  # noqa: E402

TOKEN = "test-local-api-token-0123456789abcdef"
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Host": "localhost"}


def _pdf_bytes(page_count: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=612, height=792)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _client(storage: Path, *, source_ip: str = "127.0.0.1") -> TestClient:
    return TestClient(
        create_app(token=TOKEN, storage_directory=storage),
        client=(source_ip, 12345),
    )


def test_api_requires_token_and_loopback_host_and_origin(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        unauthorized = client.get("/api/v1/documents", headers={"Host": "localhost"})
        assert unauthorized.status_code == 401, unauthorized.text
        assert unauthorized.headers["www-authenticate"] == "Bearer"
        assert (
            client.get(
                "/api/v1/documents", headers={"Authorization": f"Bearer {TOKEN}", "Host": "attacker.example"}
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/documents",
                headers={**HEADERS, "Origin": "https://attacker.example"},
            ).status_code
            == 403
        )
    with _client(tmp_path, source_ip="203.0.113.9") as remote_client:
        remote = remote_client.get("/api/v1/documents", headers=HEADERS)
        assert remote.status_code == 403
        assert remote.json()["error"]["code"] == "client_rejected"


def test_api_local_browser_mode_needs_loopback_origin_but_no_token(tmp_path: Path) -> None:
    app = create_app(storage_directory=tmp_path)
    with TestClient(app, client=("127.0.0.1", 12345)) as client:
        missing_origin = client.get("/api/v1/documents", headers={"Host": "localhost"})
        assert missing_origin.status_code == 403
        response = client.get(
            "/api/v1/documents",
            headers={"Host": "localhost", "Origin": "http://localhost:4200"},
        )
        assert response.status_code == 200, response.text
        denied = client.get(
            "/api/v1/documents",
            headers={"Host": "localhost", "Origin": "https://attacker.example"},
        )
        assert denied.status_code == 403
    with TestClient(app, client=("203.0.113.9", 12345)) as remote:
        assert (
            remote.get(
                "/api/v1/documents", headers={"Host": "localhost", "Origin": "http://localhost:4200"}
            ).status_code
            == 403
        )


def test_api_remote_mode_requires_secret_exact_origin_and_public_host(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="requires TECHNOPDF_API_TOKEN"):
        create_app(remote_mode=True, public_host="api.example", allowed_origins=["https://studio.example"])
    with pytest.raises(ValueError, match="exact HTTPS origins"):
        create_app(
            token=TOKEN,
            remote_mode=True,
            public_host="api.example",
            allowed_origins=["http://studio.example"],
        )

    app = create_app(
        token=TOKEN,
        remote_mode=True,
        public_host="api.example",
        allowed_origins=["https://studio.example"],
        storage_directory=tmp_path,
    )
    headers = {**HEADERS, "Host": "api.example", "Origin": "https://studio.example"}

    async def exercise_remote_requests() -> None:
        transport = httpx.ASGITransport(app=app, client=("10.0.0.8", 12345))
        async with httpx.AsyncClient(transport=transport, base_url="https://api.example") as remote:
            unauthorized = await remote.get("/api/v1/tools", headers={"Host": "api.example"})
            assert unauthorized.status_code == 401
            allowed = await remote.get("/api/v1/tools", headers=headers)
            assert allowed.status_code == 200, allowed.text
            assert allowed.headers.get("access-control-allow-origin") == "https://studio.example"

            wrong_host = await remote.get("/api/v1/tools", headers={**headers, "Host": "attacker.example"})
            assert wrong_host.status_code == 403
            wrong_origin = await remote.get("/api/v1/tools", headers={**headers, "Origin": "https://attacker.example"})
            assert wrong_origin.status_code == 403
            missing_token = await remote.get(
                "/api/v1/tools", headers={"Host": "api.example", "Origin": "https://studio.example"}
            )
            assert missing_token.status_code == 401

    asyncio.run(exercise_remote_requests())


def test_api_upload_rejects_wrong_media_type_and_oversize_declaration(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        wrong_type = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "text/plain"},
            content=b"not a PDF",
        )
        assert wrong_type.status_code == 415

        oversize = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf", "Content-Length": str(256 * 1024 * 1024 + 1)},
        )
        assert oversize.status_code == 413


def test_api_views_pdf_metadata_without_changing_document(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=500)
    writer.add_metadata(
        {
            "/Title": "Review copy",
            "/Author": "A. Writer",
            "/Subject": "Metadata check",
            "/Keywords": "local, review",
            "/CreationDate": "D:20261204090000Z",
            "/ModDate": "D:20261204100000Z",
        }
    )
    source = BytesIO()
    writer.write(source)
    source_bytes = source.getvalue()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        document_id = opened.json()["document_id"]
        response = client.get(f"/api/v1/documents/{document_id}/metadata", headers=HEADERS)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["title"] == "Review copy"
        assert result["author"] == "A. Writer"
        assert result["subject"] == "Metadata check"
        assert result["keywords"] == "local, review"
        assert result["creation_date"] == "D:20261204090000Z"
        assert result["modification_date"] == "D:20261204100000Z"
        assert result["pages"] == [{"page_number": 1, "width_points": 300, "height_points": 500, "rotation_degrees": 0}]
        assert result["revision"] == 0
        assert result["dirty"] is False
        assert client.get(f"/api/v1/documents/{document_id}/revision", headers=HEADERS).json()["revision"] == 0


def test_api_edits_pdf_metadata_with_approval_and_preserves_original(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=500)
    writer.add_metadata({"/Title": "Original", "/Author": "A. Writer"})
    source = BytesIO()
    writer.write(source)
    source_bytes = source.getvalue()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        document_id = opened.json()["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/metadata_set"
        arguments = {"title": "Updated title", "keywords": ["alpha", "beta"]}
        refused = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": arguments},
        )
        assert refused.status_code == 409
        edited = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": arguments, "approved": True},
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        metadata = PdfReader(BytesIO(downloaded.content)).metadata
        assert metadata is not None
        assert metadata.title == "Updated title"
        assert metadata.author == "A. Writer"
        assert metadata.get("/Keywords") == "alpha, beta"
        assert metadata.get("/ModDate", "").startswith("D:")
        assert source_bytes == source.getvalue()


def test_api_removes_selected_pdf_metadata_with_approval(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=500)
    writer.add_metadata(
        {
            "/Title": "Private title",
            "/Author": "Private author",
            "/Keywords": "private keyword",
            "/CreationDate": "D:20261204090000Z",
        }
    )
    xmp = DecodedStreamObject()
    xmp.set_data(b"<x:xmpmeta xmlns:x='adobe:ns:meta/'>private packet</x:xmpmeta>")
    xmp[NameObject("/Type")] = NameObject("/Metadata")
    xmp[NameObject("/Subtype")] = NameObject("/XML")
    writer._root_object[NameObject("/Metadata")] = writer._add_object(xmp)
    source = BytesIO()
    writer.write(source)
    source_bytes = source.getvalue()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        document_id = opened.json()["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/metadata_remove"
        refused = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}},
        )
        assert refused.status_code == 409
        removed = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}, "approved": True},
        )
        assert removed.status_code == 200, removed.text
        assert removed.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        cleaned = PdfReader(BytesIO(downloaded.content))
        assert cleaned.metadata is not None
        assert all(
            cleaned.metadata.get(key) is None
            for key in (
                "/Title",
                "/Author",
                "/Subject",
                "/Keywords",
                "/Creator",
                "/Producer",
                "/CreationDate",
                "/ModDate",
            )
        )
        assert "/Metadata" not in cleaned.trailer["/Root"]
        assert source_bytes == source.getvalue()


def test_api_removes_render_detected_blank_pages_with_approval(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=500)
    content_page = writer.add_blank_page(width=300, height=500)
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
    content_page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): font})
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 18 Tf 50 250 Td (KEEP THIS PAGE) Tj ET")
    content_page[NameObject("/Contents")] = writer._add_object(content)
    source = BytesIO()
    writer.write(source)
    source_bytes = source.getvalue()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        document_id = opened.json()["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/remove_blank_pages"
        refused = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"threshold": 99}},
        )
        assert refused.status_code == 409
        removed = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"threshold": 99}, "approved": True},
        )
        assert removed.status_code == 200, removed.text
        assert removed.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        cleaned = PdfReader(BytesIO(downloaded.content))
        assert len(cleaned.pages) == 1
        assert "KEEP THIS PAGE" in (cleaned.pages[0].extract_text() or "")
        assert source_bytes == source.getvalue()


def test_api_adds_pdf_outline_bookmark_with_approval(tmp_path: Path) -> None:
    source_bytes = _pdf_bytes(page_count=2)
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        document_id = opened.json()["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/bookmark_add"
        arguments = {"title": "Chapter Two", "page_number": 2}
        refused = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": arguments},
        )
        assert refused.status_code == 409
        added = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": arguments, "approved": True},
        )
        assert added.status_code == 200, added.text
        assert added.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reopened = PdfReader(BytesIO(downloaded.content))
        assert len(reopened.outline) == 1
        assert reopened.outline[0].title == "Chapter Two"
        assert reopened.get_destination_page_number(reopened.outline[0]) == 1


def test_api_removes_all_page_annotations_with_approval(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=500)
    writer.add_annotation(
        page_number=0,
        annotation={"/Type": "/Annot", "/Subtype": "/Text", "/Rect": [10, 10, 30, 30], "/Contents": "Private comment"},
    )
    source = BytesIO()
    writer.write(source)
    source_bytes = source.getvalue()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        document_id = opened.json()["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/annotations_remove"
        refused = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}},
        )
        assert refused.status_code == 409
        removed = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}, "approved": True},
        )
        assert removed.status_code == 200, removed.text
        assert removed.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reopened = PdfReader(BytesIO(downloaded.content))
        assert reopened.pages[0].get("/Annots") is None
        assert source_bytes == source.getvalue()


def test_api_upload_command_approval_revision_and_owner_scope(tmp_path: Path) -> None:
    source_bytes = _pdf_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        )
        assert opened.status_code == 200
        document_id = UUID(opened.json()["document_id"])
        assert opened.json()["page_count"] == 1

        missing_approval = client.post(
            f"/api/v1/documents/{document_id}/commands/page_insert_blank",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"at": 2}},
        )
        assert missing_approval.status_code == 409
        assert missing_approval.json()["error"]["code"] == "confirmation_required"

        inserted = client.post(
            f"/api/v1/documents/{document_id}/commands/page_insert_blank",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"at": 2}, "approved": True},
        )
        assert inserted.status_code == 200, inserted.text
        assert inserted.json()["revision"] == 1
        assert inserted.json()["page_count"] == 2
        uploaded_source = next(tmp_path.glob("*.pdf"))
        assert uploaded_source.read_bytes() == source_bytes

        generic_undo = client.post(
            f"/api/v1/documents/{document_id}/commands/doc_undo",
            headers=HEADERS,
            json={"expected_revision": 1, "arguments": {}, "approved": True},
        )
        assert generic_undo.status_code == 404

        stale = client.post(
            f"/api/v1/documents/{document_id}/commands/page_insert_blank",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"at": 3}, "approved": True},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "revision_conflict"

        foreign = UUID(int=document_id.int ^ 1)
        assert client.get(f"/api/v1/documents/{foreign}", headers=HEADERS).status_code == 404
        assert [
            item["document_id"] for item in client.get("/api/v1/documents", headers=HEADERS).json()["documents"]
        ] == [str(document_id)]
        refused_close = client.request(
            "DELETE",
            f"/api/v1/documents/{document_id}",
            headers=HEADERS,
            json={"expected_revision": 1, "arguments": {}},
        )
        assert refused_close.status_code == 409
        stale_close = client.request(
            "DELETE",
            f"/api/v1/documents/{document_id}",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}, "approved": True},
        )
        assert stale_close.status_code == 409
        assert stale_close.json()["error"]["code"] == "revision_conflict"
        closed = client.request(
            "DELETE",
            f"/api/v1/documents/{document_id}",
            headers=HEADERS,
            json={"expected_revision": 1, "arguments": {}, "approved": True},
        )
        assert closed.status_code == 200
        assert client.get(f"/api/v1/documents/{document_id}", headers=HEADERS).status_code == 404


def test_api_reorders_pages_in_reverse_order_transactionally(tmp_path: Path) -> None:
    source = tmp_path / "reverse-source.pdf"
    create_text_pdf(source, "First page\fSecond page\fThird page", approved_write_roots=(tmp_path,))
    source_bytes = source.read_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        ).json()
        document_id = opened["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/page_move"
        denied = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"page_order": [3, 2, 1]}},
        )
        assert denied.status_code == 409

        reversed_doc = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"page_order": [3, 2, 1]}, "approved": True},
        )
        assert reversed_doc.status_code == 200, reversed_doc.text
        assert reversed_doc.json()["revision"] == 1
        assert reversed_doc.json()["page_count"] == 3
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        output_pages = PdfReader(BytesIO(downloaded.content)).pages
        assert [page.extract_text().strip() for page in output_pages] == ["Third page", "Second page", "First page"]
        assert source.read_bytes() == source_bytes


def test_api_rotates_selected_pages_with_standard_angles(tmp_path: Path) -> None:
    source = tmp_path / "rotate-source.pdf"
    create_text_pdf(source, "First page\fSecond page\fThird page", approved_write_roots=(tmp_path,))
    source_bytes = source.read_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        ).json()
        document_id = opened["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/page_rotate"
        denied = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"page_numbers": [1, 3], "degrees": 180}},
        )
        assert denied.status_code == 409
        rotated = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "arguments": {"page_numbers": [1, 3], "degrees": -90},
                "approved": True,
            },
        )
        assert rotated.status_code == 200, rotated.text
        assert rotated.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        pages = PdfReader(BytesIO(downloaded.content)).pages
        assert [int(page.rotation) for page in pages] == [270, 0, 270]
        assert [page.extract_text().strip() for page in pages] == ["First page", "Second page", "Third page"]
        assert source.read_bytes() == source_bytes


def test_api_divides_pages_with_approval_and_keeps_vector_output(tmp_path: Path) -> None:
    source = tmp_path / "divide-source.pdf"
    create_text_pdf(source, "Divide marker", approved_write_roots=(tmp_path,))
    source_bytes = source.read_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        ).json()
        document_id = opened["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/page_divide"
        denied = client.post(
            endpoint,
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {"division_type": "grid-2x2"}},
        )
        assert denied.status_code == 409
        divided = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "arguments": {"division_type": "grid-2x2"},
                "approved": True,
            },
        )
        assert divided.status_code == 200, divided.text
        assert divided.json()["revision"] == 1
        assert divided.json()["page_count"] == 4
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        pages = PdfReader(BytesIO(downloaded.content)).pages
        assert len(pages) == 4
        assert all("Divide marker" in (page.extract_text() or "") for page in pages)
        assert all(float(page.mediabox.width) == pytest.approx(306) for page in pages)
        assert all(float(page.mediabox.height) == pytest.approx(396) for page in pages)
        assert source.read_bytes() == source_bytes


def test_api_crops_all_page_margins_with_approval(tmp_path: Path) -> None:
    source_bytes = _pdf_bytes(page_count=2)
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes,
        ).json()
        document_id = opened["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/page_crop"
        denied = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "arguments": {"page_numbers": [1, 2], "top": 20, "bottom": 10, "left": 5, "right": 15},
            },
        )
        assert denied.status_code == 409
        cropped = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "arguments": {"page_numbers": [1, 2], "top": 20, "bottom": 10, "left": 5, "right": 15},
                "approved": True,
            },
        )
        assert cropped.status_code == 200, cropped.text
        assert cropped.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        pages = PdfReader(BytesIO(downloaded.content)).pages
        assert len(pages) == 2
        assert all(list(page.cropbox) == [5, 10, 597, 772] for page in pages)


def test_api_explains_safe_refusal_for_interactive_form_pdfs(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer._root_object[NameObject("/AcroForm")] = DictionaryObject({NameObject("/Fields"): ArrayObject()})
    source_bytes = BytesIO()
    writer.write(source_bytes)
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=source_bytes.getvalue(),
        )
        document_id = opened.json()["document_id"]
        refused = client.post(
            f"/api/v1/documents/{document_id}/commands/page_divide",
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "arguments": {"division_type": "grid-2x2"},
                "approved": True,
            },
        )
        assert refused.status_code == 422
        assert refused.json()["error"]["message"] == "Interactive forms are not rewritten by this operation backend"
        assert client.get(f"/api/v1/documents/{document_id}/revision", headers=HEADERS).json()["revision"] == 0


def test_api_upload_page_limit_closes_and_cleans_rejected_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api_module, "MAX_API_PAGES", 1)
    with _client(tmp_path) as client:
        rejected = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=_pdf_bytes(page_count=2),
        )
        assert rejected.status_code == 413
        assert rejected.json()["error"]["code"] == "document_too_many_pages"
        assert not list(tmp_path.glob("*.pdf"))


def test_api_session_limit_includes_successful_sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_module, "MAX_API_SESSIONS", 1)
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        assert created.status_code == 200, created.text
        limited = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "session_limit_reached"


def test_api_merge_owned_documents_uses_executor_and_preserves_inputs(tmp_path: Path) -> None:
    first_bytes = _pdf_bytes(page_count=2)
    second_bytes = _pdf_bytes(page_count=1)
    with _client(tmp_path) as client:
        first = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=first_bytes
        )
        second = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=second_bytes
        )
        assert first.status_code == second.status_code == 200
        first_id = UUID(first.json()["document_id"])
        second_id = UUID(second.json()["document_id"])
        payload = {
            "document_ids": [str(first_id), str(second_id)],
            "expected_revisions": [
                {"document_id": str(first_id), "revision": 0},
                {"document_id": str(second_id), "revision": 0},
            ],
        }
        unapproved = client.post("/api/v1/documents/merge", headers=HEADERS, json=payload)
        assert unapproved.status_code == 409
        merged = client.post("/api/v1/documents/merge", headers=HEADERS, json={**payload, "approved": True})
        assert merged.status_code == 200, merged.text
        assert merged.json()["page_count"] == 3
        assert any(path.read_bytes() == first_bytes for path in tmp_path.glob("*.pdf"))
        assert any(path.read_bytes() == second_bytes for path in tmp_path.glob("*.pdf"))
        output = client.get(f"/api/v1/documents/{merged.json()['document_id']}/download", headers=HEADERS)
        assert output.status_code == 200
        assert len(PdfReader(BytesIO(output.content)).pages) == 3


def test_api_extract_pages_checks_revision_approval_and_returns_new_session(tmp_path: Path) -> None:
    source_bytes = _pdf_bytes(page_count=3)
    with _client(tmp_path) as client:
        source = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=source_bytes
        )
        assert source.status_code == 200
        document_id = UUID(source.json()["document_id"])
        base = {"expected_revision": 0, "page_numbers": [2]}
        unapproved = client.post(f"/api/v1/documents/{document_id}/extract", headers=HEADERS, json=base)
        assert unapproved.status_code == 409
        stale = client.post(
            f"/api/v1/documents/{document_id}/extract",
            headers=HEADERS,
            json={**base, "expected_revision": 2, "approved": True},
        )
        assert stale.status_code == 409
        extracted = client.post(
            f"/api/v1/documents/{document_id}/extract",
            headers=HEADERS,
            json={**base, "approved": True},
        )
        assert extracted.status_code == 200, extracted.text
        assert extracted.json()["page_count"] == 1
        assert any(path.read_bytes() == source_bytes for path in tmp_path.glob("*.pdf"))
        output = client.get(f"/api/v1/documents/{extracted.json()['document_id']}/download", headers=HEADERS)
        assert len(PdfReader(BytesIO(output.content)).pages) == 1


def test_api_split_ranges_preserves_source_and_returns_openable_pdfs(tmp_path: Path) -> None:
    source_bytes = _pdf_bytes(page_count=4)
    with _client(tmp_path) as client:
        source = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=source_bytes
        ).json()
        document_id = source["document_id"]
        payload = {
            "expected_revision": 0,
            "ranges": [{"first_page": 1, "last_page": 2}, {"first_page": 4, "last_page": 4}],
        }
        refused = client.post(f"/api/v1/documents/{document_id}/split", headers=HEADERS, json=payload)
        assert refused.status_code == 409
        split = client.post(
            f"/api/v1/documents/{document_id}/split", headers=HEADERS, json={**payload, "approved": True}
        )
        assert split.status_code == 200, split.text
        outputs = split.json()["documents"]
        assert [item["page_count"] for item in outputs] == [2, 1]
        for output in outputs:
            downloaded = client.get(f"/api/v1/documents/{output['document_id']}/download", headers=HEADERS)
            assert downloaded.status_code == 200
            assert len(PdfReader(BytesIO(downloaded.content)).pages) == output["page_count"]
        assert any(path.read_bytes() == source_bytes for path in tmp_path.glob("*.pdf"))


def test_api_search_uses_owned_session_and_returns_matching_page(tmp_path: Path) -> None:
    source_path = tmp_path / "search-source.pdf"
    create_text_pdf(source_path, "searchable phrase", approved_write_roots=(tmp_path,))
    source_bytes = source_path.read_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=source_bytes
        ).json()
        result = client.get(
            f"/api/v1/documents/{opened['document_id']}/search", headers=HEADERS, params={"query": "searchable"}
        )
        assert result.status_code == 200, result.text
        assert result.json()["hits"][0]["page_number"] == 1
        assert "searchable" in result.json()["hits"][0]["snippet"]
        assert (
            client.get(
                f"/api/v1/documents/{UUID(int=UUID(opened['document_id']).int ^ 1)}/search",
                headers=HEADERS,
                params={"query": "searchable"},
            ).status_code
            == 404
        )


def test_api_exports_text_and_page_images_as_downloadable_artifacts(tmp_path: Path) -> None:
    source_path = tmp_path / "export-source.pdf"
    create_text_pdf(source_path, "exportable phrase", approved_write_roots=(tmp_path,))
    source_bytes = source_path.read_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=source_bytes
        ).json()
        document_id = opened["document_id"]
        payload = {"page_numbers": [1]}
        refused = client.post(f"/api/v1/documents/{document_id}/export-text", headers=HEADERS, json=payload)
        assert refused.status_code == 409
        text = client.post(
            f"/api/v1/documents/{document_id}/export-text", headers=HEADERS, json={**payload, "approved": True}
        )
        assert text.status_code == 200, text.text
        assert "exportable phrase" in text.text
        for image_format, expected_format in (
            ("png", "PNG"),
            ("jpeg", "JPEG"),
            ("webp", "WEBP"),
            ("bmp", "BMP"),
            ("tiff", "TIFF"),
        ):
            images = client.post(
                f"/api/v1/documents/{document_id}/export-images",
                headers=HEADERS,
                json={**payload, "image_format": image_format, "dpi": 72, "quality": 87, "approved": True},
            )
            assert images.status_code == 200, images.text
            with ZipFile(BytesIO(images.content)) as archive:
                names = archive.namelist()
                assert len(names) == 1
                with Image.open(BytesIO(archive.read(names[0]))) as exported:
                    assert exported.format == expected_format
        assert any(path.read_bytes() == source_bytes for path in tmp_path.glob("*.pdf"))


def test_api_add_image_to_page_uses_bounded_revision_checked_upload(tmp_path: Path) -> None:
    image_bytes = BytesIO()
    Image.new("RGB", (16, 12), (220, 30, 60)).save(image_bytes, format="PNG")
    source_bytes = _pdf_bytes()
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=source_bytes
        ).json()
        document_id = opened["document_id"]
        path = f"/api/v1/documents/{document_id}/pages/1/images"
        params = {"expected_revision": 0, "x": 80, "y": 90, "width": 120, "approved": True}
        unapproved = client.post(
            path,
            headers={**HEADERS, "Content-Type": "image/png"},
            params={**params, "approved": False},
            content=image_bytes.getvalue(),
        )
        assert unapproved.status_code == 409
        added = client.post(
            path, headers={**HEADERS, "Content-Type": "image/png"}, params=params, content=image_bytes.getvalue()
        )
        assert added.status_code == 200, added.text
        assert added.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        output_path = tmp_path / "image-output.pdf"
        output_path.write_bytes(downloaded.content)
        inventory = api_module.inspect_page_content(output_path, 1)
        assert any(item.kind == "image" for item in inventory.objects)
        assert any(path.read_bytes() == source_bytes for path in tmp_path.glob("*.pdf"))


def test_api_add_shape_appears_in_pdf_content_inventory(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes()
        ).json()
        document_id = opened["document_id"]
        created = client.post(
            f"/api/v1/documents/{document_id}/commands/shape_add",
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "approved": True,
                "arguments": {
                    "page_number": 1,
                    "shape": "ellipse",
                    "x": 60,
                    "y": 70,
                    "width": 120,
                    "height": 80,
                    "stroke_color": [0, 0, 1],
                    "fill_color": [1, 0, 0],
                    "line_width": 2,
                },
            },
        )
        assert created.status_code == 200, created.text
        assert created.json()["revision"] == 1
        assert created.json()["result"]["page_count"] == 1
        inventory = client.get(f"/api/v1/documents/{document_id}/pages/1/objects", headers=HEADERS).json()
        shape = next(item for item in inventory["objects"] if item["kind"] == "shape")
        assert shape["resource_name"] == "ellipse"
        assert shape["bounds"] == [60.0, 70.0, 180.0, 150.0]
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        output_path = tmp_path / "rendered-shape.pdf"
        output_path.write_bytes(downloaded.content)
        renderer = PdfiumRenderer(output_path)
        try:
            png = Image.open(BytesIO(renderer.render_page(1, scale=1.0)))
            red, green, blue = png.convert("RGB").getpixel((120, 682))
            assert red > green * 2 and red > blue * 2
        finally:
            renderer.close()


def test_api_add_link_survives_rewrite_and_rejects_executable_schemes(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes()
        ).json()
        document_id = opened["document_id"]
        path = f"/api/v1/documents/{document_id}/commands/link_add"
        args = {"page_number": 1, "url": "https://example.com/docs", "x": 60, "y": 70, "width": 180, "height": 24}
        added = client.post(path, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": args})
        assert added.status_code == 200, added.text
        inventory = client.get(f"/api/v1/documents/{document_id}/pages/1/objects", headers=HEADERS).json()
        link = next(item for item in inventory["objects"] if item["kind"] == "link")
        assert link["text"] == "https://example.com/docs"
        assert link["bounds"] == [60.0, 70.0, 240.0, 94.0]

        rejected = client.post(
            path,
            headers=HEADERS,
            json={"expected_revision": 1, "approved": True, "arguments": {**args, "url": "javascript:alert(1)"}},
        )
        assert rejected.status_code == 422

        text_added = client.post(
            f"/api/v1/documents/{document_id}/commands/text_add",
            headers=HEADERS,
            json={
                "expected_revision": 1,
                "approved": True,
                "arguments": {"page_number": 1, "text": "Link retained", "x": 72, "y": 700, "font_size": 12},
            },
        )
        assert text_added.status_code == 200, text_added.text
        final_objects = client.get(f"/api/v1/documents/{document_id}/pages/1/objects", headers=HEADERS).json()
        assert any(
            item["kind"] == "link" and item["text"] == "https://example.com/docs" for item in final_objects["objects"]
        )


def test_api_add_sticky_note_is_approved_revisable_and_reopenable(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes()
        ).json()
        document_id = opened["document_id"]
        endpoint = f"/api/v1/documents/{document_id}/commands/sticky_note_add"
        arguments = {
            "page_number": 1,
            "x": 72,
            "y": 100,
            "contents": "Please review this section.",
            "author": "Reviewer",
        }
        missing_approval = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "approved": False,
                "arguments": arguments,
            },
        )
        assert missing_approval.status_code == 409

        created = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "approved": True,
                "arguments": arguments,
            },
        )
        assert created.status_code == 200, created.text
        assert created.json()["revision"] == 1

        rewritten = client.post(
            f"/api/v1/documents/{document_id}/commands/text_add",
            headers=HEADERS,
            json={
                "expected_revision": 1,
                "approved": True,
                "arguments": {"page_number": 1, "text": "Note retained", "x": 72, "y": 700, "font_size": 12},
            },
        )
        assert rewritten.status_code == 200, rewritten.text
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        annotation = PdfReader(BytesIO(downloaded.content)).pages[0]["/Annots"][0].get_object()
        assert annotation["/Subtype"] == "/Text"
        assert annotation["/Contents"] == "Please review this section."
        assert annotation["/T"] == "Reviewer"

        invalid = client.post(
            endpoint,
            headers=HEADERS,
            json={
                "expected_revision": 2,
                "approved": True,
                "arguments": {**arguments, "contents": "bad\u0000note"},
            },
        )
        assert invalid.status_code == 422


def test_api_add_page_numbers_is_one_approved_revision_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes(3)
        ).json()
        document_id = opened["document_id"]
        command = f"/api/v1/documents/{document_id}/commands/page_numbers_add"
        args = {
            "page_numbers": [1, 2, 3],
            "start_number": 7,
            "prefix": "Page ",
            "suffix": " of 9",
            "font_size": 10,
            "margin": 24,
        }
        result = client.post(command, headers=HEADERS, json={"expected_revision": 0, "arguments": args})
        assert result.status_code == 409
        result = client.post(
            command, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": args}
        )
        assert result.status_code == 200, result.text
        assert result.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        extracted = [page.extract_text() or "" for page in PdfReader(BytesIO(downloaded.content)).pages]
        assert [line.splitlines()[-1] for line in extracted] == ["Page 7 of 9", "Page 8 of 9", "Page 9 of 9"]


def test_api_add_watermark_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes(2)
        ).json()
        document_id = opened["document_id"]
        command = f"/api/v1/documents/{document_id}/commands/watermark_add"
        args = {"page_numbers": [2], "text": "CONFIDENTIAL", "opacity": 0.3, "rotation": -45}
        result = client.post(command, headers=HEADERS, json={"expected_revision": 0, "arguments": args})
        assert result.status_code == 409
        result = client.post(
            command, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": args}
        )
        assert result.status_code == 200, result.text
        assert result.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        reader = PdfReader(BytesIO(downloaded.content))
        assert ["CONFIDENTIAL" in (page.extract_text() or "") for page in reader.pages] == [False, True]


def test_api_create_pdf_from_images_uses_approved_shared_file_executor(tmp_path: Path) -> None:
    images: list[tuple[str, tuple[str, bytes, str]]] = []
    for filename, size, color, fmt, mime in (
        ("wide.png", (40, 20), "red", "PNG", "image/png"),
        ("tall.jpg", (20, 40), "blue", "JPEG", "image/jpeg"),
        ("extra.webp", (20, 20), "green", "WEBP", "image/webp"),
        ("extra.bmp", (20, 20), "yellow", "BMP", "image/bmp"),
        ("extra.tiff", (20, 20), "purple", "TIFF", "image/tiff"),
    ):
        output = BytesIO()
        Image.new("RGB", size, color).save(output, format=fmt)
        images.append(("images", (filename, output.getvalue(), mime)))
    form = {"dpi": "72", "page_size": "a4", "orientation": "auto", "margin": "36", "scale_to_fit": "true"}
    with _client(tmp_path) as client:
        denied = client.post(
            "/api/v1/documents/from-images",
            headers=HEADERS,
            files=images,
            data=form,
        )
        assert denied.status_code == 409
        created = client.post(
            "/api/v1/documents/from-images",
            headers=HEADERS,
            files=images,
            data={**form, "approved": "true"},
        )
        assert created.status_code == 200, created.text
        assert created.json()["page_count"] == 5
        document_id = created.json()["document_id"]
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        pages = PdfReader(BytesIO(downloaded.content)).pages
        assert len(pages) == 5
        assert float(pages[0].mediabox.width) > float(pages[0].mediabox.height)
        assert float(pages[1].mediabox.width) < float(pages[1].mediabox.height)
        assert all(len(page.images) == 1 for page in pages)


def test_api_create_pdf_from_images_rejects_non_images_without_session(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes()
        ).json()
        bad = client.post(
            "/api/v1/documents/from-images",
            headers=HEADERS,
            files={"images": ("document.pdf", _pdf_bytes(), "application/pdf")},
            data={"approved": "true"},
        )
        assert bad.status_code == 415
        assert [
            item["document_id"] for item in client.get("/api/v1/documents", headers=HEADERS).json()["documents"]
        ] == [opened["document_id"]]


def test_api_transform_and_delete_added_shape_through_current_revision_handle(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents", headers={**HEADERS, "Content-Type": "application/pdf"}, content=_pdf_bytes()
        ).json()
        document_id = opened["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/"
        added = client.post(
            f"{base}shape_add",
            headers=HEADERS,
            json={
                "expected_revision": 0,
                "approved": True,
                "arguments": {
                    "page_number": 1,
                    "shape": "rectangle",
                    "x": 60,
                    "y": 70,
                    "width": 120,
                    "height": 80,
                    "stroke_color": [0, 0, 1],
                    "fill_color": [1, 0, 0],
                    "line_width": 2,
                },
            },
        )
        assert added.status_code == 200, added.text
        objects_url = f"/api/v1/documents/{document_id}/pages/1/objects"
        inventory = client.get(objects_url, headers=HEADERS).json()
        shape = next(item for item in inventory["objects"] if item["kind"] == "shape")
        assert shape["editable"] is True
        moved = client.post(
            f"{base}shape_transform",
            headers=HEADERS,
            json={
                "expected_revision": 1,
                "approved": True,
                "arguments": {
                    "page_number": 1,
                    "object_handle": shape["handle"],
                    "x": 90,
                    "y": 80,
                    "width": 70,
                    "height": 60,
                },
            },
        )
        assert moved.status_code == 200, moved.text
        moved_inventory = client.get(objects_url, headers=HEADERS).json()
        moved_shape = next(item for item in moved_inventory["objects"] if item["kind"] == "shape")
        assert moved_shape["bounds"] == [90.0, 80.0, 160.0, 140.0]

        deleted = client.post(
            f"{base}shape_delete",
            headers=HEADERS,
            json={
                "expected_revision": 2,
                "approved": True,
                "arguments": {"page_number": 1, "object_handle": shape["handle"]},
            },
        )
        assert deleted.status_code == 200, deleted.text
        final_inventory = client.get(objects_url, headers=HEADERS).json()
        assert not any(item["kind"] == "shape" for item in final_inventory["objects"])


def test_api_add_header_footer_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/header_footer_add"
        arguments = {
            "page_numbers": [1],
            "header_left": "Browser {page}/{total}",
            "footer_right": "End {date}",
        }
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reader = PdfReader(BytesIO(downloaded.content))
        text = reader.pages[0].extract_text() or ""
        assert "Browser 1/1" in text and "End" in text and "{date}" not in text


def test_api_invert_colors_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/invert_colors"
        arguments = {"page_numbers": [1], "scale": 0.5}
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reader = PdfReader(BytesIO(downloaded.content))
        assert len(reader.pages) == 1
        assert len(reader.pages[0]["/Resources"]["/XObject"].get_object()) == 1


def test_api_grayscale_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/pdf_grayscale"
        arguments = {"page_numbers": [], "scale": 1, "method": "luminosity"}
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reader = PdfReader(BytesIO(downloaded.content))
        assert len(reader.pages) == 1
        assert len(reader.pages[0]["/Resources"]["/XObject"].get_object()) == 1


def test_api_lists_and_fills_standard_acroform_fields_with_approval(tmp_path: Path) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    field = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject("Name"),
            NameObject("/V"): TextStringObject("Before"),
            NameObject("/Rect"): RectangleObject((10, 250, 180, 280)),
            NameObject("/F"): NumberObject(4),
            NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
        }
    )
    field_ref = writer._add_object(field)
    page[NameObject("/Annots")] = ArrayObject([field_ref])
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
            }
        )
    )
    writer._root_object[NameObject("/AcroForm")] = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Fields"): ArrayObject([field_ref]),
                NameObject("/DR"): DictionaryObject(
                    {NameObject("/Font"): DictionaryObject({NameObject("/Helv"): font})}
                ),
                NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
            }
        )
    )
    upload = BytesIO()
    writer.write(upload)
    with _client(tmp_path) as client:
        opened = client.post(
            "/api/v1/documents",
            headers={**HEADERS, "Content-Type": "application/pdf"},
            content=upload.getvalue(),
        )
        assert opened.status_code == 200, opened.text
        document_id = opened.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands"
        listed = client.post(
            f"{base}/pdf_form_fields",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}},
        )
        assert listed.status_code == 200, listed.text
        assert listed.json()["result"]["fields"][0]["name"] == "Name"
        arguments = {"fields": {"Name": "Ada Lovelace"}}
        refused = client.post(
            f"{base}/pdf_form_fill",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": arguments},
        )
        assert refused.status_code == 409
        applied = client.post(
            f"{base}/pdf_form_fill",
            headers=HEADERS,
            json={"expected_revision": 0, "approved": True, "arguments": arguments},
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reopened = PdfReader(BytesIO(downloaded.content))
        assert reopened.get_fields()["Name"]["/V"] == "Ada Lovelace"
        assert reopened.pages[0]["/Annots"][0].get_object().get("/AP", {}).get("/N") is not None


def test_api_creates_form_fields_with_approval_and_revision(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/pdf_form_create"
        arguments = {
            "fields": [
                {
                    "type": "text",
                    "name": "Name",
                    "page_number": 1,
                    "x": 72,
                    "y": 700,
                    "width": 200,
                    "height": 24,
                    "default_value": "Initial",
                }
            ]
        }
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reader = PdfReader(BytesIO(downloaded.content))
        assert reader.get_fields()["Name"]["/V"] == "Initial"
        assert reader.pages[0]["/Annots"][0].get_object().get("/AP", {}).get("/N") is not None


def test_api_compress_pdf_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/pdf_compress"
        arguments = {"quality": "low", "optimize_images": False, "remove_metadata": True}
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert len(PdfReader(BytesIO(downloaded.content)).pages) == 1


def test_api_add_page_background_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/background_add"
        arguments = {"page_numbers": [1], "color": [1.0, 0.0, 0.0], "opacity": 0.5}
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reader = PdfReader(BytesIO(downloaded.content))
        page = reader.pages[0]
        assert page["/Contents"][0].get_object()["/TechnoPDFBackground"]
        assert float(next(iter(page["/Resources"]["/ExtGState"].values())).get_object()["/ca"]) == pytest.approx(0.5)


def test_api_add_preset_stamp_requires_approval_and_reopens(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        created = client.post("/api/v1/documents/create", headers=HEADERS, json={"approved": True})
        document_id = created.json()["document_id"]
        base = f"/api/v1/documents/{document_id}/commands/stamp_add"
        arguments = {"page_numbers": [1], "preset": "CONFIDENTIAL", "position": "bottom-right", "opacity": 0.7}
        refused = client.post(base, headers=HEADERS, json={"expected_revision": 0, "arguments": arguments})
        assert refused.status_code == 409
        applied = client.post(
            base, headers=HEADERS, json={"expected_revision": 0, "approved": True, "arguments": arguments}
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["revision"] == 1
        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        reader = PdfReader(BytesIO(downloaded.content))
        assert "CONFIDENTIAL" in (reader.pages[0].extract_text() or "")
        assert b"426 36 150 40 re S" in reader.pages[0]["/Contents"][1].get_object().get_data()


def test_api_openapi_exposes_versioned_routes_and_bearer_auth(tmp_path: Path) -> None:
    schema = create_app(token=TOKEN, storage_directory=tmp_path).openapi()
    assert "/api/v1/documents" in schema["paths"]
    assert "/api/v1/documents/{document_id}/commands/{name}" in schema["paths"]
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"


def test_api_tool_schema_omits_server_owned_ids_and_unavailable_binary_commands(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/api/v1/tools", headers=HEADERS)
        assert response.status_code == 200
        tools = {tool["name"]: tool for tool in response.json()["tools"]}
        assert "link_add" in tools
        schema = tools["page_insert_blank"]["arguments_schema"]
        assert "document_id" not in schema["properties"]
        assert "expected_revision" not in schema["properties"]
        assert "image_add" not in tools
        assert "image_replace_selected" not in tools
        assert "doc_undo" not in tools
        assert "doc_redo" not in tools
        assert "doc_close" not in tools


def test_api_blank_creation_download_and_close(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        refused = client.post("/api/v1/documents/create", headers=HEADERS, json={})
        assert refused.status_code == 409

        created = client.post(
            "/api/v1/documents/create",
            headers=HEADERS,
            json={"page_width": 612.0, "page_height": 792.0, "approved": True},
        )
        assert created.status_code == 200, created.text
        document_id = created.json()["document_id"]
        assert created.json()["page_count"] == 1

        downloaded = client.get(f"/api/v1/documents/{document_id}/download", headers=HEADERS)
        assert downloaded.status_code == 200
        assert downloaded.headers["content-type"].startswith("application/pdf")
        assert downloaded.content.startswith(b"%PDF-")

        closed = client.request(
            "DELETE",
            f"/api/v1/documents/{document_id}",
            headers=HEADERS,
            json={"expected_revision": 0, "arguments": {}, "approved": True},
        )
        assert closed.status_code == 200
        assert client.get(f"/api/v1/documents/{document_id}", headers=HEADERS).status_code == 404
