# Functional gap analysis
## Immediate recovery gaps

1. P0 native Save As/reopen is verified for page rotation, and representative P1/P2/P3 workflows are recorded in `docs/E2E_TEST_REPORT.md`. Native evidence remains incomplete for newer P3 canvas selection, source-authored text replacement, image delete/rotate/replace, and gesture-based image transforms.
2. The audit in `docs/IMPLEMENTED_FEATURE_AUDIT.md` is the feature-level source of truth for service, executor, UI, automated, and native links. Older native evidence does not prove every supported matrix entry.
3. Native workflows still need reproducible screenshots, exact inputs/actions, output hashes, independent parser/render validation, and source-preservation checks for each claimed path.
4. The project is not release-ready: P3 has open support and native-evidence gaps; P4-P8 have not started; dependency refresh and pinned Rust differential checks remain incomplete as recorded in `STATUS.md`.

## Functional feature gaps

- **Creation:** blank PDF/page operations, bounded text/image PDF creation, and text/image insertion are implemented in P1/P2. Text supports Base-14 Helvetica WinAnsi; images support bounded PNG/JPEG. Broader fonts, scripts, and creation parity remain absent.
- **Content editing:** added text replacement and constrained source-authored WinAnsi single-line replacement are implemented. A supported image draw can be selected, moved, resized, rotated, replaced, or deleted. General text blocks/styles, arbitrary objects, broader geometry/font support, and native Windows evidence for the new selection/edit workflows remain open in P3.
- **Annotations/marks:** no annotations, comments, highlights, stamps, watermark, header/footer, page number or crop/resize tool.
- **Forms:** no field reading, filling, authoring, appearances, validation or calculation support.
- **Signatures:** visual and cryptographic signing absent. Existing signed structures are rejected during rewrite. No incremental save/validation/certificate workflow exists.
- **Redaction/security/optimization:** no safe content-removing redaction, sanitizer, optimizer or encryption writer. These require explicit hostile-input and independent verification phases.
- **Organization:** upstream bookmarks, attachments, labels, page boxes, transitions and templates are not implemented.
- **Conversion/product breadth:** no Office-to-PDF or semantic Office/web export, OCR, compare, print, measurement, accessibility, preflight, XFA or broad batch workflows.

## Dependency and complexity risks

- Editing and creation depend on exact PDF content syntax, inherited resources, fonts, glyph shaping, transforms, clipping and object sharing. `pypdf`/`pikepdf` presence alone does not provide PDFCraft's behaviors.
- Forms and XFA are separate complex document models. PDF JavaScript must remain disabled unless a separately reviewed sandbox/policy is approved.
- Digital signing needs incremental writes and signature-byte-range validation; generic full-file rewrites invalidate signatures. Visual marks are not cryptographic signatures.
- Redaction must remove underlying text/images/annotations and prove the marked region is clean. A drawing overlay is not redaction.
- Font assets require per-font license/provenance review; native and transitive package licensing remains a release gate.
- LibreOffice conversion is external software with its own security and availability profile. Do not advertise it as guaranteed or fully sandboxed.
- Porting all upstream features at once is not feasible within one milestone. The proposed phases isolate foundations and dangerous operations.

## Complexity estimate

Relative engineering effort (1 = small, 5 = very large), assuming one engineer and source-guided tests; not calendar promises:

| Workstream | Effort | Reason |
|---|---:|---|
| Recovery, shared executor path, native Save As E2E | 2 | Existing functionality; UI integration and evidence gaps |
| Basic creation (blank/pages/text/images) | 3 | New service/UI, validation, layout and undo/save behavior |
| Interactive canvas plus add/move/resize text/images | 4 | Coordinate transforms, selection, content serialization, UI state |
| Existing text editing and fonts | 5 | Encodings, shaping, clipping, shared streams and safe refusal behavior |
| Annotations and page marks | 3 | PDF annotation semantics, appearances, viewer interoperability, geometry |
| AcroForms fill/edit | 4 | Field trees, values, appearances, calculations, field type coverage |
| Visual Fill & Sign | 2 | Image/text capture and persistent marks; clearly non-cryptographic |
| Cryptographic signing and validation | 5 | Incremental writes, PKI, certificate UI, trust, timestamps and no-rewrite invariants |
| Redaction and sanitization | 5 | Content interpreter, object reachability, hostile files and proof of removal |
| Optimization/conversion/OCR/print/accessibility | 3–5 each | Distinct algorithms, dependencies, output semantics and UI; estimate per scope |
