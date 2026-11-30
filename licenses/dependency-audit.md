# Day 1 dependency license metadata review

`dependency-audit.csv` enumerates the exact versions in `uv.lock`. License values for packages installed in this Windows environment came from their installed distribution metadata. Three locked packages were platform-conditional and were not installed here; their versioned PyPI project metadata was checked directly:

- `httpx2-jsfetch==1.0`: BSD-3-Clause — https://pypi.org/project/httpx2-jsfetch/1.0/
- `jeepney==0.9.0`: MIT — https://pypi.org/project/jeepney/0.9.0/
- `SecretStorage==3.5.0`: BSD-3-Clause — https://pypi.org/project/SecretStorage/3.5.0/

No locked distribution had missing license metadata after these lookups. The PySide6 6.12 Windows distributions declare `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`; the intended use is the LGPL option with the required Qt notices and compatible relinking/replacement terms. PySide6 currently brings Qt WebEngine transitively even though the product has no browser frontend and does not use it. Deep Agents currently brings Anthropic SDK packages transitively; application provider construction must remain allowlisted to OpenAI and Google Gemini.

This is a package metadata inventory, not the release license audit. Before distribution, inspect actual bundled Qt/PDFium native binaries, confirm LGPL compliance and applicable notices, reconcile the lockfile audit after every dependency update, and check fonts/icons/other assets independently. Unknown or custom terms require review; GPL/AGPL expressions are blocked unless a reviewed license alternative is selected and documented.
