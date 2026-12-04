# Codex Evidence Pack

This pack summarizes project lifecycle evidence available in the repository as of 2026-12-04. It is intended to make the work and its limits reviewable. It does not claim every PDFCraft feature is complete.

## Lifecycle stages

| Stage | Work and evidence | Current state |
|---|---|---|
| Repository and reference analysis | Read the project plan/status, pinned PDFCraft catalogue and implementation sources; keep the reference read-only. See `docs/PLAN.md`, `docs/STATUS.md`, `migration/manifest.json`, and `docs/WEB_FEATURE_PARITY.md`. | Ongoing; catalogue has 132 configured entries and TechnoPDF web coverage remains partial. |
| Native foundation and canvas | Python/PySide6 engine, document session, typed tools, rendering, selection/editing and Save As workflows. The status log records Qt integration tests, PDFium rendering, output inspection and source-hash checks. | MVP milestones remain open; see current plan/status for remaining native evidence. |
| Browser/API implementation | Angular/PDF.js client, loopback FastAPI adapter, shared typed executor and incremental browser workflows including page operations, text/image/shape/link, annotations, conversion and forms. | Optional web edition; not a complete clone or remote service. See parity inventory for per-entry support and refusals. |
| Verification and defect correction | Focused engine/API checks, Python gates, Angular production builds and recorded browser/Qt workflows. Some API/browser validation was blocked by a stale API process or Windows asyncio socket setup; those gaps are explicitly recorded. | Evidence varies by feature; consult dated status entries rather than extrapolating from one successful build. |
| Documentation handoff | README run instructions, repository contract, feature inventory and reusable audit skills describe the current support boundary and local test setup. | Updated with this evidence pack. |

## Models and capability use

The active agent runtime identifies this assistant as GPT-6. The project artifacts do not contain authoritative per-stage model telemetry, model version IDs, or a complete record of which model handled earlier lifecycle stages. Those historical IDs are therefore **not asserted** here. Codex capabilities evidenced in the repository include repository inspection/editing, shell-based builds and checks, browser/UI workflow validation, and automated test evidence recorded in the status log. The evidence does not establish that every capability was used for every stage.

For an externally audited model-use record, attach the Codex task/export metadata that identifies model/version and stage. Do not infer that information from commit authorship or code files.

## Reproducible checks

Use the current commands in `README.md` and `AGENTS.md`. The status log contains dated command results. A reviewer should rerun relevant gates in a provisioned environment and exercise the actual browser workflow against a freshly started API. The default local endpoints are `http://127.0.0.1:4200/` and `http://127.0.0.1:8817`; loopback mode does not require a token.

## Scoring rubric

The supplied rubric assigns 30 points to lifecycle coverage/depth, 25 to Codex capability fit, 20 to model/reasoning discipline, 15 to working result/engineering craft, and 10 to problem value/originality. This evidence pack improves auditability, but it does not itself earn completion credit: feature depth and verified workflows still have the largest evidence gaps. Model/reasoning scores cannot be substantiated from repository artifacts without the task's model telemetry.
