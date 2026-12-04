"""Generate platform theme tokens from design/tokens.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "design" / "tokens.json"


def main() -> None:
    tokens: dict[str, Any] = json.loads(SOURCE.read_text(encoding="utf-8"))
    python_output = '"""Generated from design/tokens.json; do not edit by hand."""\n\n'
    for section in ("layout", "dark", "light"):
        data = json.dumps(tokens[section], indent=4, sort_keys=True)
        python_output += f"{section.upper()} = {data}\n\n"
    python_path = ROOT / "src" / "technopdf" / "ui" / "theme_tokens.py"
    python_path.write_text(python_output, encoding="utf-8")

    sass_output = "// Generated from design/tokens.json; do not edit by hand.\n:root {\n"
    for name, value in tokens["layout"].items():
        sass_output += f"  --tp-{name.replace('_', '-')}: {value}px;\n"
    for mode in ("dark", "light"):
        for name, value in tokens[mode].items():
            sass_output += f"  --tp-{mode}-{name}: {value};\n"
    sass_output += "}\n"
    sass_path = ROOT / "web" / "src" / "app" / "_tokens.scss"
    sass_path.write_text(sass_output, encoding="utf-8")


if __name__ == "__main__":
    main()
