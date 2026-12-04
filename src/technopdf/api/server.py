"""Run the optional local-only API as one loopback process."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence

import uvicorn

from technopdf.api.app import create_app
from technopdf.api.hosted import create_hosted_app


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Start TechnoPDF's API")
    parser.add_argument("--port", type=int, default=8817, help="loopback port (default: 8817)")
    parser.add_argument(
        "--remote",
        action="store_true",
        help=(
            "start authenticated hosted mode using TECHNOPDF_API_TOKEN, "
            "TECHNOPDF_API_HOST, and TECHNOPDF_ALLOWED_ORIGINS"
        ),
    )
    args = parser.parse_args(argv)
    if args.remote:
        token = os.environ.get("TECHNOPDF_API_TOKEN", "")
        public_host = os.environ.get("TECHNOPDF_API_HOST", "")
        allowed_origins = tuple(
            value.strip() for value in os.environ.get("TECHNOPDF_ALLOWED_ORIGINS", "").split(",") if value.strip()
        )
        raw_port = os.environ.get("PORT", "")
        if len(token) < 32 or not public_host or not allowed_origins or not raw_port.isdigit():
            parser.error(
                "remote mode requires a 32+ character TECHNOPDF_API_TOKEN, TECHNOPDF_API_HOST, "
                "TECHNOPDF_ALLOWED_ORIGINS, and Render's PORT"
            )
        port = int(raw_port)
        if not 1 <= port <= 65535:
            parser.error("PORT must be between 1 and 65535")
        if len(allowed_origins) != 1:
            parser.error("hosted mode requires exactly one browser origin")
        app = create_hosted_app(token, public_host, allowed_origins[0])
        print(f"TechnoPDF hosted API: https://{public_host}")
        print("Single-owner authenticated mode; bounded uploads; session data is temporary.")
        uvicorn.run(
            app,
            host="0.0.0.0",
            port=port,
            workers=1,
            access_log=False,
            proxy_headers=False,
        )
        return
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    print(f"TechnoPDF local API: http://127.0.0.1:{args.port}")
    print("No token needed for local browser use. Remote access and reverse proxies are unsupported.")
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, workers=1, access_log=False)


if __name__ == "__main__":
    main()
