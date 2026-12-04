# Shared Design System

**Status:** initial shell tokens and Angular implementation landed on 2026-12-04. The reference is restored at `docs/design-references/pdfcraft-twoup.png`. This is a document-first shell; complete visual parity is not claimed.

## Reference and layout

Use the supplied PDFCraft two-page screenshot as the primary composition reference. The pinned source shell is `references/pdfcraft/crates/ui-egui/src/chrome.rs`, with mode navigation, document strips and view rail in `chrome/mode_bar.rs`, `chrome/doc_tabs.rs`, and `chrome/view_rail.rs`. Current token measurements are approximate. Compare matched running screenshots before making pixel-parity claims.

Both clients should preserve a document-first shell:

1. Compact document header with Home, draggable document tabs and Open.
2. Compact Menu and workspace navigation row with command search.
3. Large canvas with single, continuous, two-up and two-up continuous layouts.
4. Small contextual left tool palette and narrow right inspector rail.
5. Collapsible panels and compact page/zoom controls.

Do not treat separate client frameworks as a reason to duplicate behavior or use unrelated visual patterns.

## Shared tokens and actions

`design/tokens.json` is the platform-neutral source for shell heights, rail width, page gap, control radius, and light/dark surfaces. `scripts/generate_design_tokens.py` generates the Python Qt tokens and Angular Sass variables. The running web shell and native Qt theme consume those generated values. Exact visual parity still requires matched screenshot measurement and comparison.

Define a shared action catalog from the web-allowed command schemas: stable command ID, label, icon name, workspace, tooltip, enabled/refusal state, destructive classification and confirmation requirements. Qt and Angular route the same IDs through their platform-specific clients to the shared executor.

Reuse only licensed SVG icons and carry their notices into both distributions. The current web shell copies the 17 SVG icons, license text and SHA-256 provenance already reviewed for the desktop package into `web/public/assets/icons`. Do not bundle ArtCraft brand marks as open-source assets.

## Interaction and accessibility

- Maintain keyboard navigation, visible focus, accessible names, and non-color status cues.
- Keep controls compact at 100%, 125%, 150% and high-DPI scale factors.
- Selection outlines and resize handles use engine bounds transformed through page rotation, CropBox, zoom and device-pixel ratio.
- A UI overlay is preview only. Show success only after the shared command returns and the document revision changes.
- Light/dark themes use the same semantic tokens; test readable contrast in both clients.

## Acceptance

The Angular shell was served on loopback and visually inspected in a browser on 2026-12-04; its loopback API connect/create/close workflow was verified against the running FastAPI service. The supplied screenshot was used for a visual structure check. The screenshot was not archived, exact dimensions were not matched, and this is not pixel parity evidence. PDF rendering, multipage layouts and browser editing remain later milestones. Mockups and static HTML are not implementation evidence.
