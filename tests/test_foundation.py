"""Tests for the initial document models, typed errors, and configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from technopdf.config import AppConfig, load_config
from technopdf.errors import ConfigurationError
from technopdf.pdf.models import PdfDocumentInfo, PdfPageInfo


def test_page_info_uses_one_based_numbering() -> None:
    assert PdfPageInfo(1, 612.0, 792.0).page_number == 1
    with pytest.raises(ValueError, match="one-based"):
        PdfPageInfo(0, 612.0, 792.0)


def test_document_info_accepts_empty_and_rejects_negative_page_count() -> None:
    assert PdfDocumentInfo(None, 0).page_count == 0
    with pytest.raises(ValueError, match="cannot be negative"):
        PdfDocumentInfo(Path("sample.pdf"), -1)


def test_missing_configuration_uses_safe_defaults(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config == AppConfig()
    assert config.ai_network_consent is False


def test_configuration_reads_roots_and_limits(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[app]\nrecent_files_limit = 4\n[security]\napproved_read_roots = ["C:/Docs"]\n'
        'approved_write_roots = ["C:/Output"]\nai_network_consent = true\n',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.recent_files_limit == 4
    assert config.approved_read_roots == (Path("C:/Docs"),)
    assert config.approved_write_roots == (Path("C:/Output"),)
    assert config.ai_network_consent is True


def test_configuration_rejects_invalid_values(tmp_path: Path) -> None:
    path = tmp_path / "invalid.toml"
    path.write_text("[app]\nrecent_files_limit = 100\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="between 0 and 50"):
        load_config(path)


def test_configuration_rejects_malformed_toml(tmp_path: Path) -> None:
    path = tmp_path / "malformed.toml"
    path.write_text("recent_files_limit = [", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Could not read configuration"):
        load_config(path)
