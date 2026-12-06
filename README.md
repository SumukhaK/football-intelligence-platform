# Football Intelligence Platform

**[Explore the project website](https://fip-ai.dev/)** · [Website source and publishing guide](docs/site/README.md)

**An AI-first football analytics platform — from raw match data to an explainable, grounded, mobile-native prediction experience.**

[![CI](https://img.shields.io/badge/CI-passing-brightgreen)](.github/workflows) [![Tests](https://img.shields.io/badge/tests-1922-brightgreen)](docs/reports/) [![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![Python](https://img.shields.io/badge/python-3.12-blue)](ai/pyproject.toml) [![Kotlin](https://img.shields.io/badge/kotlin-Compose%20Multiplatform-purple)](frontend/)

Licensed under the [MIT License](LICENSE). Match data, fixtures and crests come from third parties under their own terms; see [Data sources and licences](#data-sources-and-licences).

[![Watch the demo](docs/showcase/demo-video/thumbnail.png)](https://fip-ai.dev/demo.mp4)

**▶ [Watch the 2½-minute walkthrough of v2.7.0](https://fip-ai.dev/demo.mp4)** (recorded 22 October 2026, assistant scene re-recorded 4 December 2026 with streamed answers): narrated, with English subtitles. It shows the assistant writing its answer as the model goes, following your favourite team and the conversation, its daily question budget, and the Drishti prediction model. Scenes and the subtitle file are in [docs/showcase/demo-video](docs/showcase/demo-video/README.md).

---

## Project Overview

The Football Intelligence Platform ingests 26 seasons of match data from Europe's top five leagues (Premier League, Bundesliga, La Liga, Serie A and Ligue 1). It trains an XGBoost model, Drishti, to predict match outcomes, explains every prediction with SHAP, and adds likely scorelines and goal markets from a Dixon-Coles goals model. It surfaces all of this through a retrieval-augmented AI assistant and a native Android client.

It is a complete, working system — not a notebook or a prototype. Twelve build stages take it from an empty repository to a tested, documented, end-to-end product: ingestion → validation → feature engineering → model training → explainability → a FastAPI backend → a locally-grounded RAG assistant → a Compose Multiplatform Android app → full integration testing.

**1,922 tests: 1,605 Python and 317 Android. Every prediction carries a SHAP explanation. The assistant never invents facts. The server refreshes results and fixtures daily without a restart, and the app keeps working offline with the last data it saw.** It is also hosted: since 14 October 2026 a private, invite-only staging service runs on Google Cloud Run, with the assistant on Cloudflare Workers AI, short-term chat memory, a safety check and alerts. Since v2.6.3 the favourite team is saved to the account (ADR 035) and daily token budgets cap what the assistant can cost (ADR 036). Since v2.7.0 the assistant streams its answers word by word (ADR 037) and the chat survives closing the app (ADR 038). The cloud features are all off by default, so the local setup is unchanged.

---

## Why This Project Exists

Most ML portfolio projects stop at a Jupyter notebook with an accuracy score. This one was built to answer a harder question: **what does it take to ship a model as a real, usable, explainable product?**

That means:

- A model that doesn't just predict — it explains *why*, on every single request, via SHAP.
- An AI assistant that doesn't hallucinate — every answer is grounded in retrieved data with citations, or it says it doesn't know.
- A mobile client that talks to real infrastructure, not mock data — the same FastAPI backend, the same model, the same explanations.
- A pipeline that is reproducible from a single command, with no manual notebook steps and no cloud dependency.
- Engineering discipline applied throughout: typed code, 84% Python test coverage behind a 70% CI gate, ADRs for every structural decision, and a clean layered architecture in both the Python and Kotlin codebases.

This project demonstrates AI engineering as a discipline: not just "can I train a model," but "can I build, explain, serve, test, and ship one."

---

## Key Capabilities

| Capability | Description |
|---|---|
| **Match outcome prediction** | XGBoost classifier predicting Home Win / Draw / Away Win for all five leagues, with a `draw_possible` flag in the API for tight games (ADR 011) |
| **Scorelines and goal markets** | Time-weighted Dixon-Coles goals model per league: five most likely scores, expected goals, both teams to score, over/under lines and clean sheets (ADR 009) |
| **Per-prediction explainability** | SHAP `TreeExplainer` attaches feature-level attribution to every prediction, shown in plain football language ("Arsenal win rate at home · 68%") |
| **Grounded AI assistant** | RAG pipeline (numpy vector store; Ollama locally, Cloudflare Workers AI when hosted, ADR 025) answers football questions using only retrieved platform data, with source citations, and calls the API's own prediction, explanation and fixtures services as tools for match questions (ADR 018); season questions (tables on any date with a goals-model projection, results, the next derby) go through a rule-based router to internal season tools (ADR 021), and "we" means the user's favourite team (ADR 031) |
| **Production-shaped backend** | Versioned FastAPI (`/v1` frozen, `/v2` current, ADR 014), server-side match features, upcoming fixtures, a daily in-process data refresh (ADR 013), a per-client rate limit that reads the real client address behind a proxy, request size limits, invite-only sign-in with consent for hosted deployments (ADR 022) using `XXXX-XXXX` invite codes without look-alike characters, opted-in question text kept for 90 days (ADR 034), the favourite team kept on the account (ADR 035), daily per-user and global token budgets for the assistant (ADR 036), liveness and readiness probes, structured errors, OpenAPI docs. The chat route runs the model call in a worker thread, so a slow answer never blocks other requests |
| **Native Android client** | Compose Multiplatform app with invite-only sign-in and a consent notice, that opens on upcoming fixtures by league (tap one to predict it), with team crests, bottom navigation, a league picker, offline mode with saved data, pull to refresh, MVVM, StateFlow, Koin DI and previews for every screen |
| **Full reproducibility** | Entire pipeline (ingest → features → train → explain) runs in under 15 seconds from one CLI command |
| **Observability** | JSON logs to one versioned telemetry contract (1.2.0), a request ID on every request and log line, a hashed `user_ref` (never the email) on requests and assistant turns of signed-in users, OpenTelemetry traces across retrieval, tool calls and generation, retries with backoff on every outbound download, a local Grafana stack, Cloud Monitoring metrics and alerts kept as code (ADR 024), and a separate [observability console](#observability-console) |
| **Hosting-ready** | A non-root container image built from a verified artifact snapshot, `/v2/live` and `/v2/ready` probes, a Firestore account store, and a server that refuses unsafe cloud defaults (ADR 025, ADR 026). CI builds and probes the image and scans Python and Gradle dependencies |
| **End-to-end test coverage** | 1,605 Python tests (including 36 integration tests against the real model, most of which skip on a machine without one) and 317 Android tests (ViewModels written test-first, repositories, network, cache, retries, loader) |
| **No cloud needed locally** | Runs entirely on a laptop: no managed database, no cloud LLM, no hosted vector store. The cloud pieces are opt-in settings |

---

## Architecture Diagram

```mermaid
flowchart TD
    A["⚽ Match results\nfootball-data.co.uk · 5 leagues · daily"] --> B
    FX["📅 Fixtures\nopenfootball · season schedules · daily"] --> FS

    subgraph AI["AI Workspace (ai/)"]
        B["Ingestion Pipeline\nDatasetDownloader · IngestionPipeline\nschema validation · versioned storage"] --> C
        C["Canonical Dataset\ndatasets/processed/\nProcessedMatch · 46,709 matches\ntop 5 leagues · 2000/01–2025/26"] --> D
        D["Feature Engineering\n9 feature generators · FeatureRegistry\nKahn topology sort · leakage prevention"] --> E
        E["Feature Matrix\n42 pre-match features · 46,709 rows"] --> F
        F["Model Training · Drishti\nXGBoost · season-based split\nearly stopping · season walk-forward CV\nserved model refit on all seasons"] --> G
        G["Evaluation\naccuracy · F1 · log-loss · ROC AUC"] --> H
        H["Model Registry\nmodels/registry.json\ngit commit traceability"]
        F --> I["Model Artifacts\nmodels/latest/model.joblib"]
        FS["Fixtures Dataset\nteam names mapped · validated"]
    end

    I --> J["Explainability\nSHAP TreeExplainer · ExplanationService"]
    C --> NG["Goals Model\nDixon-Coles per league · fitted at startup"]
    J --> K["FastAPI Backend\n/v2: predict · explain · insights · fixtures · teams\n/v1: original Premier League model\nrate limited"]
    NG --> K
    FS --> K
    K <--> AS["Accounts Store\nFirestore hosted · JSON locally\naccounts · invites · opted-in questions (90-day TTL)"]
    K --> L["AI Assistant\nRAG · numpy vector store\nOllama locally · Workers AI hosted\ntools: predict · explain · fixtures\nsigned short-term chat memory · favourite-team context"]
    K --> M["Android App\nCompose Multiplatform · MVVM · Ktor · Koin\noffline cache · pull to refresh"]

    classDef source fill:#E3F2FD,stroke:#1E88E5,color:#0D2A4A
    classDef data fill:#E8F5E9,stroke:#43A047,color:#12351A
    classDef model fill:#F3E5F5,stroke:#8E24AA,color:#3A1245
    classDef serve fill:#FFF3E0,stroke:#FB8C00,color:#4A2A00
    classDef client fill:#E0F7FA,stroke:#00ACC1,color:#003B44
    class A,FX source
    class B,C,D,E,FS,AS data
    class F,G,H,I,J,NG model
    class K,L serve
    class M client
    style AI fill:#FAFAFA,stroke:#9E9E9E,color:#212121
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **ML / Data** | Python 3.12, XGBoost 3.3, scikit-learn 1.9, SciPy (goals model), pandas, NumPy, PyArrow |
| **Explainability** | SHAP 0.52 (`TreeExplainer`), Matplotlib |
| **AI Assistant** | Ollama locally (`qwen2.5:7b-instruct`, `nomic-embed-text`); Cloudflare Workers AI hosted (`gemma-4-26b-a4b-it`, `qwen3-embedding-0.6b`); numpy vector store, custom RAG pipeline |
| **Backend** | FastAPI, Pydantic v2, `pydantic-settings`, uvicorn, OpenTelemetry |
| **Hosting** | Docker, Cloud Build, Google Cloud Run, Firestore, Secret Manager, Cloud Logging, Trace and Monitoring (invite-only staging live since 14 October 2026; on v2.7.0 since 6 December 2026, paused until a demo) |
| **Mobile** | Kotlin, Compose Multiplatform, Ktor client, Koin DI, AndroidX Navigation Compose, Material 3 |
| **Tooling** | uv (Python dependency management), Gradle 8.8, Ruff, Black, MyPy, Detekt, Spotless, ShellCheck |
| **Testing** | pytest (1,605 tests), JUnit 5, MockK, Ktor MockEngine (317 tests) |
| **CI/CD** | GitHub Actions: lint, types, tests, container build and probe, pip-audit and OSV-Scanner |

---

## Repository Structure

```
.github/            # CI workflows, issue templates, PR template, CODEOWNERS
.claude/            # AI agent project instructions (architecture rules, coding standards)
docs/               # ADRs, stage reports, demo guides, release notes, showcase docs
playbook/           # Reserved for prompt template docs (prompts live in ai/assistant/prompting/)
frontend/           # Compose Multiplatform Android application (15 Gradle modules)
backend/            # Placeholder: the backend lives in ai/backend/
ai/                 # Python workspace: ingestion → features → training → explainability → RAG → API
datasets/           # Raw, processed, and feature-engineered football data (versioned, not committed)
scripts/            # Setup and automation scripts
tools/              # Shared CLI utilities
infrastructure/     # Cloud metrics and alert policies as code (ADR 024)
Dockerfile          # The API image for Cloud Run (ADR 025)
```

---

## AI Pipeline Overview

The `ai/` workspace is a single Python project (managed with [uv](https://github.com/astral-sh/uv)) that owns the entire ML lifecycle:

```mermaid
flowchart LR
    A[Raw CSV\nfootball-data.co.uk] --> B[DatasetValidator\n9 quality rules]
    B --> C[ProcessedMatch\n46,709 matches, 5 leagues]
    C --> D[FeatureRegistry\n9 generators, Kahn sort]
    D --> E[Feature Matrix\n42 features × 46,709 rows]
    E --> F[XGBoost Training\nseason-based split]
    F --> G[Model Registry\nJSON + git commit]

    classDef source fill:#E3F2FD,stroke:#1E88E5,color:#0D2A4A
    classDef data fill:#E8F5E9,stroke:#43A047,color:#12351A
    classDef model fill:#F3E5F5,stroke:#8E24AA,color:#3A1245
    class A source
    class B,C,D,E data
    class F,G model
```

Every transformation is a reproducible script — never a notebook. Raw data is immutable; nothing downstream ever overwrites a source file.

## Application Architecture

The system follows Clean Architecture with strict, one-directional layer dependencies:

| Layer | Responsibility |
|---|---|
| Domain | Entities, value objects, business rules |
| Application | Use cases, service interfaces, DTOs |
| Infrastructure | Database, external APIs, file I/O, ML models |
| Presentation | FastAPI routes, Compose UI, ViewModels |

The AI layer is decoupled from the backend — the backend calls into AI services through a clean interface and never touches model internals directly. The Android frontend uses MVVM: ViewModels own state as `StateFlow`; Composables are pure functions of state.

## Model Training Pipeline

```mermaid
flowchart TD
    A[Feature Matrix\n42 features, 46,709 matches] --> B[Season Split\ntrain 2000/01–2021/22 · val 2022/23 · test 2023/24]
    B --> C[XGBoost multi:softprob\nearly stopping]
    C --> D[Season walk-forward CV\n5 folds]
    D --> E[Evaluation\nlog loss · RPS · accuracy · Bet365 benchmark]
    E --> R[Serving refit\nsame recipe, all seasons to 2025/26\n168 trees, backtested on 2026/27]
    R --> F[Model Registry\nversioned, git-traced]
    F --> G[models/latest/\nmodel.joblib + model_card.md]

    classDef data fill:#E8F5E9,stroke:#43A047,color:#12351A
    classDef model fill:#F3E5F5,stroke:#8E24AA,color:#3A1245
    classDef serve fill:#FFF3E0,stroke:#FB8C00,color:#4A2A00
    class A,B data
    class C,D,E,R,F model
    class G serve
```

Whole seasons are assigned to train, validation and test, so the model never trains on the future; see [ADR 007](docs/adr/007-season-based-split-and-evaluation.md). 2024/25 and 2025/26 are held back as an out-of-time check. Hyperparameters are chosen by season cross-validation on training seasons only (`training.tuning`). Result on the 2023/24 test season across all five leagues: **52.5% accuracy, log loss 0.976** on a 3-class problem (random baseline: 33.3%; bookmakers 55.0% and 0.955). Details: [model comparison report](docs/reports/multi-league-retraining-comparison.md).

**Two models, two jobs (ADR 017).** Those test figures come from the frozen-split model `20260928_123224`, trained on 2000/01–2021/22 only, so its test and holdout seasons stay unseen. The model the API serves, `20261007_154105`, is a refit of the same recipe on every season from 2000/01 to 2025/26 (46,709 matches): the same 42 pinned features and settings, a fixed 168 trees (the frozen run's best iteration) and no early stopping. It has no held-out season of its own, so it was checked on the 2026/27 matches played so far before it replaced the frozen model on 7 October 2026 (see [the refit report](docs/reports/refit-all-seasons.md)). The frozen model stays in `models/runs/` as the reporting model and the rollback.

## Explainability Pipeline

```mermaid
flowchart TD
    A[Trained XGBoost Model] --> B[shap.TreeExplainer]
    B --> C[Per-prediction SHAP values\n42 features × 3 classes]
    C --> D[LocalExplanation\ntop positive/negative features]
    C --> E[GlobalSummary\nbeeswarm · waterfall · force · dependence]
    D --> F[POST /v2/explain API response]

    classDef data fill:#E8F5E9,stroke:#43A047,color:#12351A
    classDef model fill:#F3E5F5,stroke:#8E24AA,color:#3A1245
    classDef serve fill:#FFF3E0,stroke:#FB8C00,color:#4A2A00
    class A,B,C model
    class D,E data
    class F serve
```

Every prediction is explainable — not as an afterthought, but as a first-class API response. See [ADR 004](docs/adr/004-shap-for-explainability.md) for why SHAP was chosen over LIME, native XGBoost importance, and Captum.

## Football Intelligence Assistant

```mermaid
flowchart LR
    A[Knowledge Base\nmodel cards, docs, reports] --> B[DocumentLoader]
    B --> C[TextChunker]
    C --> D[Embedder\nnomic-embed-text locally\nqwen3-embedding hosted]
    D --> E[numpy VectorStore\ncosine similarity]
    F[User Question] --> G[Retriever\ntop-k chunks]
    E --> G
    G --> H[System Prompt\nsource-only answering]
    H --> I[Generator\nqwen2.5 7B locally\nGemma 4 26B hosted]
    I <--> T[Tools\npredict_match · explain_match · upcoming_fixtures\nsame services as /v2]
    I --> J[Answer + Citations]

    classDef source fill:#E3F2FD,stroke:#1E88E5,color:#0D2A4A
    classDef data fill:#E8F5E9,stroke:#43A047,color:#12351A
    classDef model fill:#F3E5F5,stroke:#8E24AA,color:#3A1245
    classDef serve fill:#FFF3E0,stroke:#FB8C00,color:#4A2A00
    classDef client fill:#E0F7FA,stroke:#00ACC1,color:#003B44
    class A,F source
    class B,C,D,E,G data
    class H,I model
    class T serve
    class J client
```

The assistant is instructed, by system prompt, to answer **only** from retrieved context or tool results. Chunks scoring below the index's cut-off (0.81 for the local index, 0.77 for the hosted one) are dropped before generation, so an off-topic question reaches the model with no context and gets the prompt's fixed "I don't have enough information" reply. If the model provider is down, out of quota or too slow, `POST /assistant/chat` returns a structured `503` and predictions keep working.

**Two providers (ADR 025).** `ASSISTANT_PROVIDER` picks `ollama` (the default), `workers_ai` (Cloudflare Workers AI, for the hosted API) or `off`. Each index records the embedding model it was built with and its cut-off in `index.json`, and the server refuses an index built with a different model than its embedder, so local and hosted vectors are never mixed. Hosted calls have a deadline, retry once, and log their token counts and cost.

**Tool calling (ADR 018).** For a match prediction, its explanation or a league's upcoming fixtures, the model calls `predict_match`, `explain_match` or `upcoming_fixtures`. These run the same services as `/v2/predict`, `/v2/explain` and `/v2/fixtures`, in-process, so the assistant quotes exactly what the API returns from the live model, cited as `[source: tool <name>]`. The chat model must support tool calling; both defaults do.

**Streamed answers (ADR 037).** `POST /v2/assistant/chat/stream` sends the answer as server-sent events while the model writes it, and the app shows typing dots, then the growing answer. The safety check, retrieval and tool calls still finish before the first word, numbers and citations are held back until they are checked, and the tokens are charged when the stream ends. `ASSISTANT_STREAMING=false` turns the route off, and the app then falls back to `POST /v2/assistant/chat`, which older apps keep using. On staging the first word now arrives after a median of 1.8 s, against 2.8 s for the whole answer before; the slowest answers still wait for slow model calls ([end-to-end report](docs/reports/assistant-streaming-e2e.md)). While a slow model is still thinking, the server sends a keep-alive comment every 10 s so the app doesn't time out. The chat is kept on the phone when the app closes and restored on reopen; an answer cut off by closing shows "Answer interrupted" with Retry (ADR 038).

**Season tools and router (ADR 021).** Two internal tools answer season questions: `team_matches` (results, head-to-head and the next meeting this season) and `league_table` (the table on any date; for a date still ahead, each remaining fixture is simulated 10,000 times with the goals model to give expected points, goals and clean sheets and the chance of finishing first, top four or bottom three). A rule-based router reads every question first, and reads a fan's favourite team apart from the question, so it only counts for "we", "our", "my team" or when no team is named: player and next-season questions get a fixed reply without the model, and table, results and derby questions get their tool calls decided in code, so the 7B model only writes the answer. Season eval (`evaluation.assistant_season`): **7 of 7**, against 3 of 7 without the router.

**Evaluation** (run locally on 7 October 2026 with `qwen2.5:7b-instruct`; both need Ollama and the trained model, so CI runs only their scoring tests):

- **Tool calling** (`evaluation.assistant_grounding`): **11 of 11** correct, against 1 of 11 without tools. That is ten upcoming fixtures across the five leagues, where the answer must quote the probability `/v2/predict` gives and no number the API didn't return, plus a team that doesn't exist, where it must not invent numbers.
- **Saying "I don't know"** (`evaluation.assistant_abstention`): **20 of 20**: 10 of 10 off-topic questions refused with the exact phrase and 10 of 10 answerable ones answered. This 7B model also scored 20 of 20 with the old, ineffective cut-off; the 0.81 cut-off matters most for smaller models.
- **Hosted model** (run 11 October 2026 against Workers AI with the hosted index; [report](docs/reports/hosted-assistant-evals.md)): Gemma 4 26B with its reasoning off scored **11 of 11** and **20 of 20**, answering in about 3 s (14 s at most) for about $0.00015 an answer. Qwen3 30B and GLM 4.7 Flash each added one unsupported number.
- **Choosing the model (ADR 019):** `llama3.2` (3B, the previous default) scored 5 of 11 and 15 of 20, misquoting probabilities and refusing answerable questions; `qwen2.5:14b-instruct` matched the 7B model. The 7B model is the default as the smallest that passes both.

## Android Application

```mermaid
flowchart TD
    A[Compose Screens\ncommonMain, stateless] --> B[ViewModels\nandroidMain, StateFlow]
    B --> C[Repositories\nNetworkResult&lt;T&gt;]
    C --> X[CachingFootballApiService\nsaves responses · replays offline]
    X --> D[KtorFootballApiService]
    D -- "HTTP /v2" --> E[FastAPI Backend]

    classDef data fill:#E8F5E9,stroke:#43A047,color:#12351A
    classDef serve fill:#FFF3E0,stroke:#FB8C00,color:#4A2A00
    classDef client fill:#E0F7FA,stroke:#00ACC1,color:#003B44
    class A,B client
    class C,X,D data
    class E serve
```

The app opens on upcoming fixtures, grouped by day, with one tab per league and the Premier League first; kick-off times are in the phone's time zone. Tapping a fixture opens its prediction. Team crests and league emblems come from football-data.org through the API's redirects (ADR 020). On first launch the app asks for a favourite league and team. A bottom bar switches between Fixtures, Predict, My Team and Assistant (it hides while the keyboard is open, so the chat gets the room), with Settings behind a top-right icon. My Team shows the favourite team's next match with its pick, top three reasons, likeliest scores and clean-sheet chance. Prediction starts with a league picker filled from `GET /v2/competitions`, and the result shows win, draw and loss chances on one bar, and the goals model's likely scores and goal markets. Every answer is saved: without a connection the app shows the last data it had under an offline banner, and pulling down fetches fresh data. Errors are explained in plain language. See [frontend/README.md](frontend/README.md) for the full module graph.

## Backend Services

FastAPI serves two API versions (ADR 014), documented automatically via OpenAPI and in [docs/api.md](docs/api.md). `/v2` is current:

| Endpoint | Method | Purpose |
|---|---|---|
| `/v2/health` | GET | Service status, latest result date and last data refresh |
| `/v2/live`, `/v2/ready` | GET | Probes for the hosting platform: alive, and every component predictions need loaded (ADR 025) |
| `/v2/model` | GET | Model version, training metadata, evaluation metrics |
| `/v2/competitions` | GET | The five served leagues and how current each one is |
| `/v2/teams` | GET | A league's current teams (`?competition=`) |
| `/v2/fixtures` | GET | A league's upcoming fixtures from today on (ADR 015) |
| `/v2/predict` | POST | Win/draw/loss prediction; the server computes features from history (ADR 008) |
| `/v2/explain` | POST | Prediction plus SHAP attribution in plain football language |
| `/v2/insights` | POST | Likely scores, expected goals and goal markets from the goals model |
| `/v2/assistant/chat` | POST | RAG-grounded football Q&A, with tools and a season router |
| `/v2/assistant/chat/stream` | POST | The same answer streamed as server-sent events (ADR 037) |
| `/v2/teams/{team}/crest`, `/v2/competitions/{competition}/emblem` | GET | Redirect to the crest or emblem image (ADR 020) |
| `/v2/auth/*`, `/v2/me` | POST/GET | Invite-only sign-in and consent (ADR 022) |

With `AUTH_REQUIRED=true` (staging and production), every `/v2` data route needs a signed-in user who has accepted the consent notice, and `/v1` is not mounted; health, docs, sign-in and crest images stay open. It is off by default, so local development needs no account.

`/v1` and the unversioned paths keep the v1.0.0 contract: the original Premier League model and the original response fields, so older clients keep working. Requests name a league with an optional `competition` and default to the Premier League (ADR 012). Each client may make 120 requests a minute before a `429` (`RATE_LIMIT_PER_MINUTE`). Dependency injection happens once at FastAPI lifespan startup, and the daily refresh swaps in new results and fixtures without a restart (ADR 013). Structured errors: `503` (service unavailable), `429` (rate limit), `413`/`411` (request body too large or without a length), `401`/`403` (not signed in, consent required, blocked), `422` (unknown league or team, validation), `500` (unexpected, logged).

Every response carries an `X-Request-ID`, and with `LOG_FORMAT=json` every log line is one JSON object in the [telemetry contract](docs/observability/telemetry-contract.md)'s format with that ID. `TRACE_EXPORTER=otlp` or `gcp` adds OpenTelemetry traces of each request, including retrieval, each tool call and each model call (ADR 024).

---

## Getting Started

Everything runs on a laptop with Python 3.12 ([uv](https://github.com/astral-sh/uv)) and JDK 17:

```sh
cd ai && uv sync --extra dev && uv run uvicorn backend.app.main:app --reload   # API on :8000
cd frontend && ./gradlew assembleLocalDebug                                     # Android app
```

The [Quick Start Guide](docs/setup/quick-start.md) covers the rest: downloading the five leagues, training and refitting the model, building the assistant index (Ollama or Workers AI), the container image, local traces, signing in to the app and running the tests.

---

## Observability Console

The [Football Dashboard Console](https://github.com/SumukhaK/football-dashboard) is a separate, read-only web console for the hosted backend. It reads the telemetry this API already sends to Google Cloud (the [telemetry contract](docs/observability/telemetry-contract.md)) and shows traffic, latency and errors, a span waterfall per request, the assistant's answer paths, tool calls, tokens and cost, data freshness, sign-ins and lockouts, and the Android app's crashes. It also runs locally against sample data or the backend's own log file, with no Google Cloud account.

---

## Project Documentation

| Document | Purpose |
|---|---|
| [Documentation Index](docs/README.md) | Full documentation map |
| [ADR Index](docs/adr/README.md) | All 36 architectural decision records |
| [Stage Reports](docs/reports/) | Detailed report for every build stage (1–12) |
| [Demo Scripts](docs/demo/README.md) | Per-stage manual verification guides |
| [Showcase Demo](docs/showcase/demo-script.md) | 5, 10 and 20-minute demo scripts and a [screenshot checklist](docs/showcase/screenshots/README.md) |
| [CLI Reference](docs/reference/cli.md) | All pipeline commands |
| [Quick Start Guide](docs/setup/quick-start.md) | Fastest path to a running system |
| [Troubleshooting](docs/troubleshooting.md) | Common issues and fixes |
| [AI Layer](ai/README.md) | Python workspace structure |
| [Backend](backend/README.md) | Backend service notes |
| [Frontend](frontend/README.md) | Android module structure |
| [API Reference](docs/api.md) | Every endpoint, both API versions, errors and rate limit |
| [Project Showcase](docs/showcase/project-showcase.md) | Full technical write-up for this project |
| [Portfolio Summary](docs/showcase/portfolio-summary.md) | Two-page recruiter-facing summary |
| [Interview Guide](docs/showcase/interview-guide.md) | 50 likely interview questions with answers |
| [Hosting Plan](docs/plans/hosting-plans.md) and [Tracker](docs/plans/hosting-execution-tracker.md) | How the API is being hosted, and what is done |
| [Observability](docs/observability/README.md) | Telemetry contract, local stack, metrics and alerts |
| [Football Dashboard Console](https://github.com/SumukhaK/football-dashboard) | Separate repository: the read-only observability console for the hosted backend |

---

## Release History

| Version | Date | Highlights |
|---|---|---|
| [v2.7.0](docs/releases/v2.7.0.md) | 2026-12-04 | Streamed assistant answers, the chat kept when the app closes, keep-alive for slow answers, next-match fixes |
| [v2.6.3](docs/releases/v2.6.3.md) | 2026-10-21 | Favourite team saved to the account, daily assistant token budgets, account hardening, session cleanup, UX review polish in the app |
| [v2.6.0](docs/releases/v2.6.0.md) | 2026-10-17 | Fixes from the staging beta, easy invite codes, the favourite team in chat, opted-in question text, the Drishti model name |
| [v2.5.1](docs/releases/v2.5.1.md) | 2026-10-15 | Staging live on v2.5.x; README and website updated |
| [v2.5.0](docs/releases/v2.5.0.md) | 2026-10-15 | Short-term chat memory with signed history, a conversation eval |
| [v2.4.0](docs/releases/v2.4.0.md) | 2026-10-15 | A conversational assistant; its sources are logged, not shown |
| [v2.3.0](docs/releases/v2.3.0.md) | 2026-10-15 | Staging live on Cloud Run, crash reports from the staging app, consent notice version 2 |
| [v2.2.0](docs/releases/v2.2.0.md) | 2026-10-14 | Assistant tools and season router, crests, accounts and consent, telemetry, Cloud Run hosting, a safety check |
| [v2.1.0](docs/releases/v2.1.0.md) | 2026-09-29 | App icon, Kick-off launch screen and loader, develop and main branch flow |
| [v2.0.1](docs/releases/v2.0.1.md) | 2026-09-29 | Offline fallback within seconds, demo video |
| [v2.0.0](docs/releases/v2.0.0.md) | 2026-09-29 | Five leagues, versioned API, fixtures, goals model, offline app, daily refresh |
| [v1.0.0](docs/releases/v1.0.0.md) | 2026-07-01 | Android app, end-to-end integration tests, performance benchmarks, production readiness |
| [v0.2.0](docs/releases/v0.2.0.md) | 2026-06-30 | SHAP explainability, FastAPI backend, RAG assistant |
| [v0.1.0](docs/releases/v0.1.0.md) | 2026-06-30 | Data pipeline, feature engineering, XGBoost training |

Android patches between releases have their own notes: [2.6.1](docs/releases/frontend-2.6.1.md), [2.6.2](docs/releases/frontend-2.6.2.md) and [2.6.3](docs/releases/frontend-2.6.3.md). The [changelog](CHANGELOG.md) lists every change.

---

## Release metrics

Staging (`football-api-staging`, Cloud Run, asia-south1). Read on **22 October 2026 at 02:23 UTC** from Cloud Logging.

| Metric | v2.6.0 | v2.6.3 |
|---|---:|---:|
| Time on staging (UTC) | 16 Oct 20:16 – 21 Oct 13:07 | 21 Oct 15:43 – 19:59 |
| Requests (excluding health probes) | 217 | 71 |
| p95 latency (excluding health probes) | 3,731 ms | 9,086 ms |
| p50 latency (excluding health probes) | 11 ms | 48 ms |
| Server errors (5xx) | 0 | 0 |
| Server crashes | 0 | 0 |
| Assistant time to first answer, p50 / p95 (answers) | 1,503 / 2,303 ms (2) | 2,835 / 6,064 ms (7) |
| Workers AI call time, p95 (calls) | 4,823 ms (4) | 9,235 ms (20) |

Workers AI time to first token: **p50 486 ms, p95 1,280 ms** (18 streamed calls on 22 October 2026, same model for both versions).

Streamed answers (v2.7.0's streaming code, before its later fixes), staging revision `00007` on 4 December 2026, from the server's `assistant.answer` logs: time to first word **p50 1,846 ms, p95 11,228 ms** (12 answers); without a tool p50 1,312 ms and p95 1,475 ms (6), with one p50 2,741 ms (6). p95 is the slowest answer: one tool answer waited 11.2 s for the model. Details in the [end-to-end report](docs/reports/assistant-streaming-e2e.md).

Samples are small, so p95 moves a lot between versions. v2.6.3's higher p95 comes mostly from traffic mix: assistant chats were 11% of its requests against 1% on v2.6.0, and the p95 request is itself a chat. Health probes (`/v2/live`, `/v2/ready`, `/v2/health`) are left out; with them, requests are 687 and 218. Crashes count unhandled 500s (`app.crash`) and container restarts. v2.6.3 doesn't stream answers, so its time to first answer is the full answer time. Time to first token comes from a separate streaming benchmark against the same model (`gemma-4-26b-a4b-it`, thinking off), sent from a PC in India rather than from Cloud Run, with short prompts, so it is a best case.

---

## License

The code is under the MIT License; see [LICENSE](LICENSE).

## Data Sources and Licences

The datasets and images are not part of the MIT licence and keep their owners' terms. The project uses them for a personal, non-commercial portfolio.

- [football-data.co.uk](https://www.football-data.co.uk/) for Premier League, Bundesliga, La Liga, Serie A and Ligue 1 results, 2000/01 onwards.
- [openfootball](https://github.com/openfootball/football.json) for public-domain season schedules used for upcoming fixtures.
- Kaggle datasets by armin2080, enricocattaneo and adrianjuliusaluoch, used to test xG, FIFA ratings and Champions League rest days ([report](docs/reports/kaggle-extras.md)).
- Team crests and league emblems are linked from [football-data.org](https://www.football-data.org/) (ADR 020); they are trademarks of their clubs and leagues and are not stored in this repository.

## Acknowledgements

- [Ollama](https://ollama.com) for local LLM serving (`qwen2.5:7b-instruct`, `nomic-embed-text`), and [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/) for the hosted models.
- [SHAP](https://github.com/shap/shap) for the `TreeExplainer` implementation underpinning all explainability features.
- [XGBoost](https://xgboost.readthedocs.io/), [JetBrains Compose Multiplatform](https://www.jetbrains.com/lp/compose-multiplatform/), and [FastAPI](https://fastapi.tiangolo.com/) as the core frameworks this project is built on.

---

## 2026/27 Season So Far: How Accurate Is the Model?

We asked the models to predict every 2026/27 league match played up to 20 September 2026 across the five leagues (250 matches), without feeding them the real results. Each match was predicted using only the results of matches played before it, and the prediction was then compared with what actually happened. Neither model had seen any 2026/27 match.

- **Live model `20261007_154105`** (served since 7 October 2026): trained on every season from 2000/01 to 2025/26.
- **Previous model `20260928_123224`**: trained on 2000/01–2021/22 only. It is still the model the 2023/24 test figures above come from.

**The bookmaker we compare against** is Bet365, using its pre-match odds from football-data.co.uk (columns `B365H`, `B365D`, `B365A`). football-data.co.uk collects these before kick-off, on Friday afternoons for weekend games and Tuesday afternoons for midweek games; they are not closing odds. The bookmaker's margin is removed by scaling the three implied probabilities so they add up to 1. The odds are scored on exactly the same 250 matches and are only a benchmark: they are never a model input.

Accuracy is the share of matches where the most likely outcome was the actual result.

| Competition | Matches | Live model (refit) | Previous model | Bet365 |
|---|---|---|---|---|
| Serie A | 50 | 31 (62.0%) | 31 (62.0%) | 28 (56.0%) |
| Ligue 1 | 45 | 25 (55.6%) | 25 (55.6%) | 22 (48.9%) |
| Bundesliga | 36 | 18 (50.0%) | 18 (50.0%) | 19 (52.8%) |
| La Liga | 69 | 34 (49.3%) | 34 (49.3%) | 38 (55.1%) |
| Premier League | 50 | 22 (44.0%) | 23 (46.0%) | 22 (44.0%) |
| **Overall** | **250** | **130 (52.0%)** | **131 (52.4%)** | **129 (51.6%)** |

Log loss, where lower is better: live model 0.976, previous model 0.975, Bet365 0.981.

**How sure can we be?** With only 250 matches, every figure has a wide margin. The ranges below are 95% bootstrap ranges: the matches were resampled 2,000 times and the comparison redone on each sample.

- **Live model against Bet365: level.** Its accuracy is 0.4 points higher, but the range runs from 2.8 points lower to 3.6 points higher. Its log loss is 0.005 lower, with a range from 0.026 lower to 0.016 higher. Both ranges include zero, so neither side is ahead.
- **Live model against the previous model: level.** Only 3 of the 250 picks differ; the log loss difference is between −0.005 and +0.007.
- **Previous model against an Elo-only baseline: clearly better.** A forecast from team strength ratings alone gets 48.8% right. The previous model's accuracy is 3.7 points higher (range +0.8 to +6.8) and its log loss 0.030 lower (range 0.010 to 0.051 lower), so the other features add real information.
- **Previous model's own ranges:** accuracy 52.4% (46.4% to 58.8%), log loss 0.975 (0.930 to 1.020). Bet365: 51.6% (45.6% to 57.6%).

Per-league samples are small, so league-to-league differences are not reliable yet. Full write-ups: [refit report](docs/reports/refit-all-seasons.md) and [2026/27 live check](docs/reports/in-season-2026-27.md).
