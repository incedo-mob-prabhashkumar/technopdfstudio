# Proposed Desktop and Web Parity Matrix

**Status:** baseline plan. Web column is not implemented. The desktop column reflects the current P0–P3 project boundary, not a full PDFCraft parity claim.

| Workflow | Desktop | Proposed web | Shared contract / evidence gate |
|---|---|---|---|
| Open and view PDF | Existing PySide6/PDFium path | Upload bytes; PDF.js display | Same limits and page metadata; page count and render smoke |
| Multiple documents | Existing QTabWidget sessions | Angular tab strip, server-owned sessions | IDs remain opaque; switch/close state checks |
| Search | Existing text search path | Search through shared read service | Same text/page results |
| Page navigation and zoom | Existing controls; single-page view currently | PDF.js viewport modes | One-based public pages; compare page geometry and scale |
| Create blank/text/image PDF | Existing commands | Typed creation endpoints | Parse, render, extract and compare output |
| Merge/split/rotate/reorder/delete/extract/insert pages | Existing commands/dialogs | Allowlisted commands | Page tree/order/boxes and source preservation |
| Add text/image | Existing session commands | Typed commands plus overlay | New revision; reopen and inspect content |
| Drag supported text | In progress; native evidence still required | Overlay drag then typed move command | Bounds, revision, undo/redo, save/reopen |
| Select/move/resize/delete supported image | Bounded supported structures | Overlay drag/resize/delete | Refusal matrix and independent render |
| Undo/redo | Existing session history | Revision-checked endpoints | Same resulting content and order |
| Save/reopen | Safe Save As workflow | Download then re-upload or reopen bytes | Hash source, parse output, render and compare |
| Continuous/two-up layouts | Pending desktop UI work | W3 | Screenshot and navigation differential checks |

For each row, record separate service, executor, UI, browser/native E2E and independent-PDF evidence. A backend pass does not imply the workflow is reachable through either UI.
