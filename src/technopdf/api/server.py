"""Run the optional local-only API as one loopback process."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

import uvicorn

from technopdf.api.app import create_app


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Start TechnoPDF's local API")
    parser.add_argument("--port", type=int, default=8817, help="loopback port (default: 8817)")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    print(f"TechnoPDF local API: http://127.0.0.1:{args.port}")
    print("No token needed for local browser use. Remote access and reverse proxies are unsupported.")
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, workers=1, access_log=False)


if __name__ == "__main__":
    main()
