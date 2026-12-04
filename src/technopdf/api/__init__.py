"""Optional FastAPI adapter for the local browser edition."""

from technopdf.api.app import create_app, generate_local_api_token

__all__ = ["create_app", "generate_local_api_token"]
