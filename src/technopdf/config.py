"""Small, dependency-free application configuration model."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from technopdf.errors import ConfigurationError


@dataclass(frozen=True, slots=True)
class AppConfig:
    """User-level settings that are safe to load before opening any document."""

    recent_files_limit: int = 10
    approved_read_roots: tuple[Path, ...] = ()
    approved_write_roots: tuple[Path, ...] = ()
    ai_network_consent: bool = False

    def __post_init__(self) -> None:
        if not 0 <= self.recent_files_limit <= 50:
            raise ConfigurationError("recent_files_limit must be between 0 and 50")


def default_config_path() -> Path:
    """Return the platform-appropriate per-user TOML settings path."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "TechnoPDF Studio" / "config.toml"


def load_config(path: Path | None = None) -> AppConfig:
    """Load configuration, using safe defaults when no file exists."""
    config_path = path or default_config_path()
    try:
        with config_path.open("rb") as stream:
            values = tomllib.load(stream)
    except FileNotFoundError:
        return AppConfig()
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigurationError(f"Could not read configuration at {config_path}") from exc

    try:
        app_values = values.get("app", {})
        security_values = values.get("security", {})
        return AppConfig(
            recent_files_limit=app_values.get("recent_files_limit", 10),
            approved_read_roots=tuple(Path(item) for item in security_values.get("approved_read_roots", [])),
            approved_write_roots=tuple(Path(item) for item in security_values.get("approved_write_roots", [])),
            ai_network_consent=security_values.get("ai_network_consent", False),
        )
    except (AttributeError, TypeError, ValueError) as exc:
        raise ConfigurationError(f"Configuration values in {config_path} have invalid types") from exc
