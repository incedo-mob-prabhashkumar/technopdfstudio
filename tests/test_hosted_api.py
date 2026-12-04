import sys
from io import BytesIO

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from pypdf import PdfReader

from technopdf.api.hosted import create_hosted_app


def test_hosted_worker_create_download_and_access_control() -> None:
    token = "test-hosted-secret-0123456789abcdef"
    app = create_hosted_app(token, "api.example", "https://studio.example", enforce_limits=sys.platform == "linux")
    headers = {"Host": "api.example", "Origin": "https://studio.example", "Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        assert client.get("/api/v1/documents", headers={"Host": "api.example"}).status_code == 401
        assert client.get("/api/v1/documents", headers={**headers, "Origin": "https://evil.example"}).status_code == 403
        created = client.post("/api/v1/documents/create", headers=headers, json={"approved": True})
        assert created.status_code == 200, created.text
        identifier = created.json()["document_id"]
        downloaded = client.get(f"/api/v1/documents/{identifier}/download", headers=headers)
        assert downloaded.status_code == 200, downloaded.text
        assert len(PdfReader(BytesIO(downloaded.content)).pages) == 1
