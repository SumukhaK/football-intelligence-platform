# Documentation

This directory contains all project documentation except code-level docstrings.

---

## Ownership

Maintained by the project architect. The implementation engineer updates documentation when architecture or behaviour changes, in the same commit as the change.

---

## Index

[Project website](site/README.md): pitch, preview, validation and publishing.

### Setup

| Document | Description |
|---|---|
| [Quick Start Guide](setup/quick-start.md) | Clone, install, run the full pipeline and build Android from scratch |

### Reference

| Document | Description |
|---|---|
| [API Reference](api.md) | Both API versions, every endpoint, request fields, responses, errors and the rate limit |
| [CLI Reference](reference/cli.md) | Every supported CLI command with options, examples, and expected output |
| [Observability](observability/README.md) | Telemetry contract (log lines, request IDs, events, traces), the [local Grafana stack](observability/local-stack.md) and the cloud metrics and alerts |
| [Repository Structure](repository-structure.md) | Every top-level directory: purpose, what belongs, what does not |

### Architecture

| Document | Description |
|---|---|
| [Architecture Impact](architecture-impact.md) | How Stages 1–7 built the architecture and what each stage enabled downstream (historical view) |
| [ADR Index](adr/README.md) | All Architectural Decision Records |

### Stage Reports

| Document | Stage | Status |
|---|---|---|
| [Stage 04 Summary](reports/stage-04-summary.md) | Data Acquisition Framework | ✅ Complete |
| [Stage 05 Summary](reports/stage-05-summary.md) | Real Dataset Ingestion | ✅ Complete |
| [Stage 06 Summary](reports/stage-06-summary.md) | Feature Engineering | ✅ Complete |
| [Stage 07 Summary](reports/stage-07-summary.md) | Model Training & Evaluation | ✅ Complete |
| [Stage 08 Summary](reports/stage-08-summary.md) | Explainable AI (SHAP) | ✅ Complete |
| [Stage 09 Summary](reports/stage-09-summary.md) | FastAPI Backend | ✅ Complete |
| [Stage 10 Summary](reports/stage-10-summary.md) | Football Intelligence Assistant | ✅ Complete |
| [Stage 11 Summary](reports/stage-11-summary.md) | Android Application | ✅ Complete |
| [Stage 12 Summary](reports/stage-12-summary.md) | End-to-End Integration | ✅ Complete |

### Plans

| Document | Description |
|---|---|
| [Hosting Plans](plans/hosting-plans.md) | Free-tier deployment, cold starts and step-by-step operations plan |
| [Hosting Execution Tracker](plans/hosting-execution-tracker.md) | Ordered deployment steps with status, exit checks and the evidence each step produces |
| [Accounts and Consent Plan](plans/accounts-and-consent-plan.md) | Invite-only accounts, sessions and consent for the assistant |
| [Assistant Guardrails Analysis](plans/assistant-guardrails-analysis.md) | Safety, scope routing, caching and limits for the hosted assistant |
| [Chat Memory Plan](plans/chat-memory-plan.md) | Short-term chat memory: signed history on the phone, limits, cost and safety rails |
| [Assistant Streaming Plan](plans/assistant-streaming/README.md) | Streaming assistant answers: plan, contract, tracker and one prompt per step |
| [Next Phase Plan](plans/next-phase-plan.md) | Testing gaps, draw handling, scoreline predictions: order, design, impact analysis |
| [Five Leagues Plan](plans/five-leagues-plan.md) | Serving all five leagues in the API and app |
| [Multi-League Retraining Plan](plans/multi-league-retraining-plan.md) | Goal, data profile and phased plan for retraining on top-5 league data |
| [Multi-League Model Comparison](reports/multi-league-retraining-comparison.md) | Candidate vs current model, bookmaker and priors, with the promotion verdict |
| [2026/27 Live Check](reports/in-season-2026-27.md) | Served model scored on 2026/27 matches played up to 20 September 2026 (checked 28 September) |
| [Draw Handling](reports/draw-handling.md) | Why draws are a tag, not a pick |
| [Refit on All Seasons](reports/refit-all-seasons.md) | Frozen-split model vs a refit on every season through 2025/26, on the same 250 matches of 2026/27 (ADR 017) |
| [Goals Model](reports/goals-model.md) | Dixon-Coles scoreline model and its evaluation |
| [Kaggle Extras](reports/kaggle-extras.md) | xG, FIFA ratings and Champions League rest days tested; none adopted |
| [Hosted Assistant Evals](reports/hosted-assistant-evals.md) | Workers AI models and index cut-off measured with both assistant evals |
| [Hosting Baseline](reports/hosting-baseline.md) | Checks, image size, boot time per component and memory of the API image |
| [UI/UX Review](reports/ui-ux-review.md) | App review against mobile design guidelines |
| [Assistant Streaming Spike](reports/assistant-streaming-spike.md) | Whether Ollama, Workers AI, Cloud Run and FastAPI can stream assistant answers (issue #175) |
| [Assistant Streaming Spike: Android](reports/assistant-streaming-spike-android.md) | Whether the app's Ktor client reads a stream line by line, and what `Logging` and `HttpTimeout` do to it (issue #176) |
| [Assistant Streaming Evals](reports/assistant-streaming-evals.md) | Grounding, abstention, season and conversation evals plain and streamed, on the local and hosted models, with time to the first word (issue #188) |

### Demos

| Document | Description |
|---|---|
| [Demo Index](demo/README.md) | Overview of all available demos |
| [Stage 5 Demo](demo/stage-05-demo.md) | Live data ingestion walkthrough |
| [Stage 6 Demo](demo/stage-06-demo.md) | Feature engineering walkthrough |
| [Stage 7 Demo](demo/stage-07-demo.md) | Model training and evaluation walkthrough |
| [Stage 8 Demo](demo/stage-08-demo.md) | SHAP explainability walkthrough |
| [Stage 9 Demo](demo/stage-09-demo.md) | FastAPI backend and REST API walkthrough |
| [Stage 10 Demo](demo/stage-10-demo.md) | AI assistant and RAG pipeline walkthrough |
| [Stage 11 Demo](demo/stage-11-demo.md) | Android application walkthrough |
| [Stage 12 Demo](demo/stage-12-demo.md) | End-to-end integration and validation walkthrough |

### Showcase

| Document | Description |
|---|---|
| [Project Showcase](showcase/project-showcase.md) | Full technical write-up: architecture, design decisions, AI engineering highlights |
| [Project Timeline](showcase/project-timeline.md) | Stage-by-stage build history with purpose, outcome, and deliverables |
| [Portfolio Summary](showcase/portfolio-summary.md) | Two-page recruiter-facing summary |
| [Interview Guide](showcase/interview-guide.md) | 50 likely interview questions with answers and trade-off reasoning |
| [Demo Script](showcase/demo-script.md) | 5/10/20-minute demo scripts with talking points and commands |
| [Screenshots](showcase/screenshots/README.md) | Screenshot capture checklist |
| [Demo Video](showcase/demo-video/README.md) | Demo video notes, captions and thumbnail |

### Troubleshooting

| Document | Description |
|---|---|
| [Troubleshooting Guide](troubleshooting.md) | Common issues and fixes for Python, uv, Android, the backend and CI |

### Releases

| Document | Description |
|---|---|
| [v2.1.0 Release Notes](releases/v2.1.0.md) | App icon, Kick-off launch screen and loader, branch flow |
| [v2.2.0 Release Notes](releases/v2.2.0.md) | Assistant tools, accounts, telemetry, hosting readiness, safety check |
| [v2.3.0 Release Notes](releases/v2.3.0.md) | Staging live on Cloud Run, crash reports in the staging app |
| [v2.4.0 Release Notes](releases/v2.4.0.md) | A conversational assistant; sources logged, not shown |
| [v2.5.0 Release Notes](releases/v2.5.0.md) | Chat memory with signed history; one top bar colour; no error flash |
| [v2.5.1 Release Notes](releases/v2.5.1.md) | Staging live on v2.5.x; README and website updated |
| [v2.6.0 Release Notes](releases/v2.6.0.md) | Beta fixes: cold starts, invite codes, favourite team in chat, opted-in question text, UI polish |
| [v2.6.3 Release Notes](releases/v2.6.3.md) | API and app 2.6.3: server-saved favourites, account hardening, session TTL, UX review polish |
| [Android 2.6.2](releases/frontend-2.6.2.md) | Projected Table redesign, consistent toolbar and sorting on every column |
| [Android 2.6.3](releases/frontend-2.6.3.md) | UX review polish: one colour scheme, green status bar, sentence case, sign out on the account check |
| [v2.7.0 Release Notes](releases/v2.7.0.md) | API and app 2.7.0: streamed answers, chat kept on the phone, keep-alive, next-match fixes |
| [v2.0.1 Release Notes](releases/v2.0.1.md) | Faster offline fallback in the app, demo video |
| [v2.0.0 Release Notes](releases/v2.0.0.md) | Five leagues, versioned API, fixtures, goals model, offline app |
| [v1.0.0 Release Notes](releases/v1.0.0.md) | Full release notes for the complete platform (Stages 1–12) |
| [v1.0.0 Readiness Report](releases/v1.0.0-readiness.md) | Final build, test, API, and CLI verification results |
| [v0.2.0 Release Notes](releases/v0.2.0.md) | Full release notes for Stages 1–10 |
| [v0.2.0 Readiness Report](releases/v0.2.0-readiness.md) | Build, test, API, and CLI verification results |
| [v0.1.0 Release Notes](releases/v0.1.0.md) | Full release notes for the first stable milestone |
| [v0.1.0 Readiness Report](releases/v0.1.0-readiness.md) | Build, test, and CLI verification results |

---

## Directory Structure

```
docs/
  adr/            # Architectural Decision Records
  demo/           # Stage-by-stage demo scripts for technical interviews
  design/         # Design concepts (app icon and launch screen, ADR 016)
  observability/  # Telemetry contract, event catalogue and local stack guide (ADR 024)
  plans/          # Plans for the work after Stage 12 (leagues, hosting, accounts, guardrails, chat memory, streaming)
  reference/      # CLI command reference
  releases/       # Release notes and readiness reports
  reports/        # Stage summaries, model/data experiment reports and hosting measurements
  roadmap/        # Future improvements that are agreed but not scheduled
  setup/          # Installation and quick-start guides
  showcase/       # Recruiter-facing showcase: portfolio summary, timeline, interview guide, demo scripts, demo video
  README.md       # This index
  api.md          # API reference
  architecture-impact.md   # How Stages 1–7 built on each other
  repository-structure.md  # Directory ownership guide
  troubleshooting.md       # Common issues and fixes
```

The directory also holds empty placeholder folders (`ai/`, `architecture/`, `backend/`, `constitution/`, `decisions/`, `frontend/`, `prompts/`, `testing/`) that contain only a `.gitkeep`.

---

## Rules

- Every document reflects the current state of the system. Outdated documents are updated, not left to drift.
- Documents that define a contract (API spec, data schema) are updated in the same commit as the implementation.
- ADRs are never deleted. Superseded ADRs are marked Deprecated and a new ADR is written.
- No design document should be written in isolation. Every document is associated with a stage or an ADR.
