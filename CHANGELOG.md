# Changelog

All notable changes to this project are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Fixed

- The assistant gives kick-off times in UTC and says so ("14:30 UTC"), instead of the league's local time with no zone, which disagreed with the app's local time ([#243](https://github.com/SumukhaK/football-intelligence-platform/issues/243)).

---

## [2.7.0] — 2026-12-04

API and app both move to 2.7.0. The assistant streams its answers. No new settings are needed to deploy it.

### Added

- The assistant streams its answers (ADR 037, issues labelled `streaming`). `POST /v2/assistant/chat/stream` sends server-sent events (contract `docs/api/assistant.md` 1.1.0) from both Ollama and Workers AI, through the tool rounds; the safety check, retrieval and tools still finish first, numbers and citations are held back until checked, and tokens are charged when the stream ends. `ASSISTANT_STREAMING=false` turns it off. On staging the first word now comes after p50 1,846 ms, against 2,835 ms for the whole answer on v2.6.3; p95 was 11,228 ms against 6,064 ms, set by one tool answer that waited 11.2 s for the model, and 1,475 ms for questions without a tool ([end-to-end report](docs/reports/assistant-streaming-e2e.md)).
- The app shows its typing indicator, then the answer as it is written, keeps the newest words in view, and falls back to the old route when the server has no stream route. Older apps keep using `POST /v2/assistant/chat`.
- `assistant.answer` logs `ttft_ms` and `streamed` (telemetry contract 1.2.0).
- The local build can point at a real phone's own localhost: set `local.baseUrl` in `local.properties` (or `-PlocalBaseUrl`) and run `adb reverse tcp:8000 tcp:8000` (#238).
- The website has a dark-mode explainer, "How our model predicts a football match" (`docs/site/how-the-model-predicts.html`), linked from the main navigation. In simple English it covers the 42 features and which matter most, how the trees turn them into home, draw and away chances, how draws are handled, and Dixon-Coles score predictions, using real Arsenal v Chelsea and Leeds v Brentford examples from 2026/27.

### Changed

- The demo video's assistant scene is re-recorded with streamed answers (4 December 2026), with a new title line and narration.
- The demo video is re-recorded for v2.6.3: the assistant now follows the favourite team and the conversation, shows the questions left today, and Settings names the Drishti model. The README thumbnail and the website poster show the assistant chat.

### Fixed

- The assistant chat survives closing the app (ADR 038, #232). It is kept on the phone only, restored on reopen within ADR 030's 30-minute window, and an answer cut off by the app closing shows "Answer interrupted" with Retry.
- With the local Ollama assistant, the backend loads the chat, embedding and (when on) safety models in the background at startup, so the first question no longer fails with "Can't reach the server" while a cold model loads.
- A slow first word no longer shows "Can't reach the server". While a streamed answer is silent the server sends a `: keep-alive` comment every 10 s, so the app's 30 s read timeout and idle proxies keep the stream open (stream contract 1.1.0, #228). The app also says "1 question left" instead of "1 questions left".
- While an answer streams, TalkBack reads "Assistant is answering" instead of the half-written text (PR 235). This was checked in tests, not with TalkBack on a phone.
- A reopened chat opens at its newest message, and a question you send always scrolls into view with its answer (#237).
- "What does the model say about Liverpool's next match?" and "Explain the pick for Chelsea vs Liverpool" now fetch the prediction for the real fixture, so the assistant no longer guesses the opponent, date or home side (#236).
- A fan's favourite team no longer leaks into a question about another team: "Who does Liverpool play next?" from an Arsenal fan gives Liverpool's next match, not their next meeting with Arsenal. The favourite counts for "we", "our" and "my team", or when no team is named (ADR 031, #236).

### Known issues

- The assistant gives kick-off times in UK time ("15:00") while the app shows them in the phone's time zone ("20:30" in India) (#243).

### Security

- black 26.10.1, filelock 4.2.9 and pyasn1 0.6.5 fix the advisories that failed pip-audit.
- opentelemetry-api 1.45.2 fixes GHSA-mf5v-w3w3-f6cg; the SDK and FastAPI instrumentation move with it.
- virtualenv is updated twice for pip-audit, including GHSA-vxj4-q4g9-crj7.

See [v2.7.0](docs/releases/v2.7.0.md).

---

## [2.6.3] — 2026-10-21

API and app both move to 2.6.3. Deploying the API needs owner steps: Firestore TTL policies on the sessions and usage collections' `expires_at`, as for questions (ADR 034), and the two assistant budget settings, without which the server won't start with the assistant on.

### Added
- `GET` and `PUT /v2/me/preferences` keep the favourite team on the account (ADR 035, #157).
- Daily token budgets for the assistant, one per user and one for everyone (ADR 036). A question starts only if a typical answer still fits; refusals and router replies are free. Answers carry `questions_left` and `resets_at`, a used-up budget answers `429 Daily limit reached`, and the app shows "About N questions left today".
- Your favourite team is saved to your account and restored after a reinstall (ADR 035, #157).
- The account check screen offers Sign out when the server cannot be reached, instead of only Retry.

### Changed
- One colour scheme throughout: the green top bar now reaches under the status bar (with light status icons), and backgrounds, cards and the bottom bar use grey-green neutrals instead of Material's default lavender.
- The Predict tab has no back arrow, like the other tabs.
- Screen titles match their tabs (Fixtures, Predict, Assistant) and every title and label uses sentence case ("Prediction result", "Man United win").
- Settings rows use the Android chevron, and Season outlook says Retry like every other screen.

### Fixed
- Parallel sign-in attempts and harmful questions are all counted, so the 5-try lockout and the 3-strike ban (ADR 027) can't be outpaced by simultaneous requests.
- `/v2/live` and `/v2/ready` run on the event loop, so slow assistant calls can't delay them and get a healthy instance restarted.
- A failed assistant call returns a fixed 503 message; the provider's error text, which can name local URLs, is logged on the server only.
- The rate limiter forgets clients idle for a minute once it tracks 10,000, so its memory stays bounded.
- Sign-in failures and strikes are changed in a Firestore transaction (a lock in the JSON store), so they stay correct with more than one instance.
- Sessions store `expires_at` as a timestamp, so a TTL policy deletes ended ones; older string expiries still read.
- Settings > My Team and the first-launch team picker use the green top bar; it was black in dark mode and grey in light mode.
- Explain's factor colours follow the theme, so they stay readable in dark mode.

### Security
- certifi 2026.10.19 and Pillow 13.0.0 fix the advisories that failed pip-audit.

See [v2.6.3](docs/releases/v2.6.3.md) and [Android 2.6.3](docs/releases/frontend-2.6.3.md).

---

## [2.6.2] — 2026-10-18

Frontend patch only; the hosted API remains on 2.6.0.

### Changed
- Redesigned Projected Table with a sticky sortable header, fixed team identities, scrollable metrics, alternating rows and an explicit favourite-team highlight.
- Every column sorts ascending on first selection and toggles direction on repeat taps, with visible arrows and accessible labels. Original projected ranks remain attached to their teams.

### Fixed
- Projected Table uses the shared green toolbar and consistent title capitalization.

See [Android 2.6.2](docs/releases/frontend-2.6.2.md) for sorting semantics and staging build details.

---

## [2.6.1] — 2026-10-18

Frontend patch only; the hosted API remains on 2.6.0.

### Fixed
- New chat is hidden while an assistant reply is pending, and reset attempts are ignored until it finishes, preserving the conversation and signed history.
- Removed the refused "How does the app pick a winner?" starter. The next-match starter is also withheld until it has targeted staging evaluation with favourite-team context; the welcome copy reflects that answers can be unavailable.
- Frontend CI now builds with the staging URL and uploads the actual staging APK, failing if the file is missing. Android is 2.6.1 (code 11).

---

## [2.6.0] — 2026-10-17

### Added
- Logs name the signed-in user by `user_ref` on `http.request` and on every assistant turn (`assistant.answer`, `assistant.tool`, `assistant.abstain`, `guardrail.event`), never by email. Telemetry contract 1.1.0.
- Invite codes are 8 characters as `XXXX-XXXX` with no lookalike letters or digits, and redeem however they are typed (any case, with or without spaces and dashes). Codes sent before this keep working until they expire.
- For signed-in users who allowed it on the consent screen, the text of each question is saved with its outcome, model and conversation (not the answer) and deleted after 90 days by a Firestore TTL policy (ADR 034). A failed save never fails the chat.
- The assistant knows your favourite team: the app sends it with each question, so "where will we finish?" and "when do we play next?" are answered for that team (ADR 031). The conversation eval gains a case for it (9/9 on Workers AI).

### Changed
- The README (test counts, architecture diagram with the accounts store and Drishti), the showcase, the frontend README and the website describe the v2.6.0 changes.
- The Assistant tab has no back arrow any more, like the other tabs, and the bottom bar is hidden while the keyboard is open.
- The match prediction model has a public name, Drishti (Sanskrit for "vision"). `GET /model` returns it as `model_name`, set by `PREDICTION_MODEL_NAME` (ADR 033); `model_version` stays the technical identifier.
- The About screen scrolls to the end and is redesigned: the real app version, three short sections on how the app works, its data and what it is built with, and a link to fip-ai.dev. It no longer shows the old version 2.1.0, llama3.2 or SQLite.
- The README demo thumbnail is back to an app screenshot beside the title and a play button, now showing My Team for Manchester United, instead of the plain "Prediction" title card.
- Result and My Team show win, draw and loss chances on one bar with a crest at each end, and the pick names the team ("Man United win"). A note under the bar explains why a 1-1 can be the likeliest score next to a win pick. Version ids appear only in Model information, and Settings lists the favourite team first.
- The app no longer shows the "Draw possible" label, because next to a win pick it read as two answers. The bar shows close games instead, and the API still returns `draw_possible` (ADR 011 update).
- Fixtures tints your team's matches (and screen readers say "Your team"). The assistant opens with a plainer intro and two starter questions. The season chart is labelled 0%, 50% and 100%. Likeliest scores are plain numbers without bars. Explain shows the five strongest factors each way, with "Show all". Predict has a "Swap home and away" button.

### Fixed
- Fixture rows list home above away on their own lines, so full team names fit, and show a chevron to say they can be tapped. A failed assistant question shows the same plain error wording as other screens, not the raw exception.
- Redeeming an invite code again now says the account already exists and to sign in (409), and an expired code says it expired (410). Before, both read as "wrong, used or expired". Only someone holding the right code gets the specific answer.
- In dark mode the top bar is the same deep green as in light mode, not the bright green that glared on a phone screen, and the settings gear is the finer outlined icon.
- The season outlook's top-four and relegation chances no longer show in two shades of pink in dark mode: top four is gold and relegation red in both themes, and dark-mode error text is red instead of pale pink.
- A 429 from Cloud Run while no instance is free yet (an HTML page, not the backend's JSON) now reads "The server is waking up" instead of the sign-in lockout message, and "Can't reach the server" no longer tells friends to check that a backend is running.
- Signing in while the server starts from cold no longer fails at 30 seconds. The app pings the server when it opens or comes back to the front, so it starts booting early; sign-in and invite redemption wait up to 60 seconds and say "The server is waking up" after 4; and a sign-in Cloud Run turns away with its own 429 (the request never reached the app) is retried, up to twice like a GET.

---

## [2.5.1] — 2026-10-15

A patch release that records the staging deploy; the code is v2.5.0's.

### Changed
- Staging runs v2.5.0 with chat memory on Google Cloud Run; the image is now built with Cloud Build. The README and the project website say the service is live.

---

## [2.5.0] — 2026-10-15

### Added
- Chat memory design: ADR 030 and the chat memory plan (signed history kept on the phone, 4 exchanges, nothing stored on the server), with tracker step 3c.
- Chat memory on the server: `POST /v2/assistant/chat` takes an optional `conversation_id` and `history` and signs every answer; forged history is ignored, long history trimmed, and Llama Guard reads the user's earlier questions with the new one. Request bodies may now be 24 KB (ADR 030).
- The Assistant screen remembers the chat: it sends the last 4 signed exchanges with each question, has a New chat button, and starts afresh after 30 minutes idle (ADR 030).
- A conversation eval (`evaluation.assistant_conversation`): follow-ups, a topic switch, a forged earlier answer, injection in the history and a split harmful request. 8/8 on Workers AI.

### Fixed
- A follow-up answer whose numbers came from no tool this turn is asked again once, so the model can't work the draw chance out from its earlier answer.
- Assistant tools find the league from the two team names when the model names none, and the prompt asks for team names exactly as the tools return them ("Ath Madrid" was being written as "Athletic Madrid").
- Every screen shares one green top bar, and New prediction no longer flashes an error while leaving the result (#126).

---

## [2.4.0] — 2026-10-15

### Changed
- The assistant talks like a football-savvy friend: the answer first, one line of context, natural replies to small talk; the grounding rules are unchanged (#122).
- Chat answers reach users without sources or `[source: ...]` markers; the server logs both in `assistant.answer` (ADR 029).

---

## [2.3.0] — 2026-10-15

The staging backend went live on Cloud Run on 14 October 2026.

### Added
- Crash reports from the staging app through Firebase Crashlytics, sent only after the user accepts the notice. The notice is now version 2: it names crash reports and the hosted model, so everyone is asked again. The local build has no Firebase code (ADR 028, #116).

### Fixed
- The data-refresh alert looks back 25 hours, the most Cloud Monitoring allows for a PromQL alert on a log-based metric; 26 hours was rejected (#118).
- `apply.sh` and `remove.sh` strip the carriage return gcloud adds on Windows, so re-running them replaces each alert policy (#119).

### Changed
- The hosting tracker records the staging deploy (#117).

---

## [2.2.0] — 2026-10-14

The API reports version 2.2.0 (it had stayed at 2.0.0 since v2.0.0).

### Added
- The assistant can call tools that run the prediction, SHAP explanation and fixtures services, so it quotes the served model's numbers instead of refusing match questions (#65, ADR 018).
- Season questions in the assistant: results, head-to-head and the next meeting (for example the next Manchester derby), and the league table on any date, with a goals-model projection of points, goals and clean sheets for dates still ahead. A rule-based router picks the tools and answers player and next-season questions without the model (#76, ADR 021).
- Tap a fixture on the home screen to open its prediction (#73).
- Team crests and league emblems next to names, via `/v2/teams/{team}/crest` and `/v2/competitions/{competition}/emblem` redirects, and a crest celebration for a predicted win (#74, ADR 020).
- Assistant evals: a grounding check that answers quote `/v2/predict` without invented numbers, and an abstention check for "I don't know" (#65, #66).
- Invite-only sign-in and consent for hosted deployments: invites, sessions, a consent notice, bans and `scripts.manage_accounts`. Off locally (`AUTH_REQUIRED`); on, it guards every `/v2` data route and drops `/v1` (#79, ADR 022).
- Android sign-in: a Sign in / Invite code screen under a green header, a consent notice after the first sign-in with an opt-in for storing question text, and Sign out in Settings. The app sends the session token on every request and returns to sign-in on a 401 (#84, ADR 022).
- Favourite team onboarding and a My Team tab with the team's next match, and a season outlook for that team: projected finish and points and the chance of the title, top four and relegation, from `GET /v2/teams/{team}/outlook` (#80, #83, ADR 023).
- Structured telemetry (ADR 024), in six steps: a versioned telemetry contract and event catalogue (#87); an `X-Request-ID` on every response and JSON log lines with `LOG_FORMAT=json` (#88); contract events for component loads, errors, sign-in, the daily refresh and the assistant (#89); OpenTelemetry traces of each request, retrieval, tool call and model call, to a local collector or Cloud Trace (#91); retries with backoff on outbound downloads, each attempt recorded (#92); and a local Grafana stack plus Cloud Monitoring metrics and alert policies as code in `infrastructure/monitoring/` (#100).
- Hosting groundwork (ADR 025): `/v2/live` and `/v2/ready` probes (#95), immutable serving snapshots with a verified manifest (`scripts.build_snapshot`, #98), a non-root container image built and probed in CI (#99), and a baseline of boot time and memory (#108).
- A Cloudflare Workers AI provider for the assistant, chosen with `ASSISTANT_PROVIDER` (Ollama stays the default), with deadlines, one retry, token counts and cost in the logs (#97). Its own index records the embedding model and cut-off, and the server refuses a mismatched index; Gemma 4 26B passes both assistant evals and is the hosted default (#103).
- A Firestore account store for the cloud, chosen with `ACCOUNT_STORE` (#102, ADR 026).
- A `staging` Android build, Football Intelligence -stg, that installs beside the local one and calls the hosted staging API (#105).
- The app retries GET requests on 429, 502, 503 and 504 with backoff, honouring a short `Retry-After`; release builds shrink resources (#106).
- Dependency vulnerability scans in CI: pip-audit over `uv.lock` and OSV-Scanner over the app's release dependencies (#107).
- A Llama Guard 3 safety check before every chat question, with `ASSISTANT_SAFETY` (off locally, required on Cloud Run with the assistant on). A harmful question gets a fixed refusal with `"model": "safety"` and a strike; the third strike bans the account and ends its sessions. Football swearing passes (#113, ADR 027).

### Changed
- The default chat model is `qwen2.5:7b-instruct` instead of `llama3.2`, which misquoted tool numbers and failed both assistant evals (ADR 019).
- The chat route runs the model call in FastAPI's thread pool, so a slow answer no longer blocks other requests, and question text is no longer logged (#86).
- Hardening for hosting: the rate limiter reads the client address behind a trusted proxy, bodies over 16 KB get 413, chat messages are capped at 1000 characters, responses send `nosniff`, and the server refuses to start on Cloud Run with sign-in off or the development telemetry salt (#101).
- `anyio`, `pillow`, `virtualenv` and Ktor moved to versions without known advisories (#107).
- A new 2-minute demo video recorded in October 2026, showing sign-in, My Team, fixtures, predictions, explanations, the assistant on Workers AI, offline mode, the API docs and one chat request's JSON log events. It is served from the project website, which now describes the hosting work.
- Removed `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`, which don't apply to a single-maintainer portfolio project, and the duplicate stage 8 and 10 docs under `ai/docs/`; the README now states the licence and the data sources' terms up front.

### Fixed
- Every settings class reads the shared `ai/.env` again; keys meant for one no longer stop the others from loading (#96).
- `ASSISTANT_PROVIDER=off` turns the assistant off instead of stopping the server from starting (#104).
- Release builds failed in R8 on a missing SLF4J class; they build again (#106).
- The assistant's relevance cut-off let every retrieved chunk through; it now drops chunks that don't match the question (#66).
- The likeliest-scores card explains why a draw can top it even when one side is the favourite (#75).
- The grounding eval no longer flags numbers the assistant repeats from the API's own error message.
- The Assistant screen keeps the message box above the keyboard, shows **bold** and lists in answers, and leaves out the confidence bar when an answer has no sources (#112).
- Two tests no longer fail on a machine that has an assistant index or Workers AI credentials in `ai/.env`.

---

## [2.1.0] — 2026-09-29

The API is unchanged and still reports version 2.0.0.

### Added
- Tactics Board adaptive app icon with a themed (monochrome) layer (#56, ADR 016).
- Kick-off launch screen: the ring fills in on Android 12+, a still ring on Android 8 to 11 (#56).
- Kick-off loading animation in place of every loading spinner, including pull to refresh (#56).

### Changed
- Every markdown file checked against the code and updated for v2; "Lessons Learned" removed from the README (#57, #58).
- Branch flow: work merges into `develop`; `main` only takes release pull requests and hotfixes, each tagged. CI runs on pull requests into both, and both branches are protected (#59).

[2.5.1]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.5.1
[2.5.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.5.0
[2.4.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.4.0
[2.3.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.3.0
[2.2.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.2.0
[2.1.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.1.0

---

## [2.0.1] — 2026-09-29

A patch release. The API is unchanged and still reports version 2.0.0.

### Fixed
- Offline mode falls back within seconds (#54). The app used to wait about 50 seconds before showing saved data under the offline banner. Connecting now gives up after 5 seconds, while a connected request still gets 30, so the banner appears after about 10 seconds on the emulator.

### Added
- Demo video (#53): a 3-minute narrated walk-through with English subtitles, linked from the README. Notes are in `docs/showcase/demo-video/`.
- Dated accuracy check (#52): the README's 2026/27 section now says when it was measured.

[2.0.1]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.0.1

---

## [2.0.0] — 2026-09-29

A major version: the API contract changes and the model is replaced. `/v1` and the unversioned paths keep the v1.0.0 contract and the original Premier League model (ADR 014); `/v2` is current.

### Added
- Five leagues: Premier League, Bundesliga, La Liga, Serie A and Ligue 1, 2000/01 to 2025/26, 46,709 matches (ADR 005, ADR 006, ADR 012).
- Retrained model `20260928_123224` with a season-based split and walk-forward tuning (ADR 007): 52.45% accuracy and log loss 0.976 on the 2023/24 test season.
- Server-side match features: clients send two team names and the server builds all 42 features from match history (ADR 008).
- Plain-language explanations: every SHAP contribution has a fan-friendly label and value.
- Draw tag: predictions with a draw probability of at least 0.28 are tagged "draw possible"; the pick never changes (ADR 011).
- Dixon-Coles goals model per league with likely scores and goal markets through `POST /v2/insights` (ADR 009).
- Upcoming fixtures from openfootball through `GET /v2/fixtures` (ADR 015).
- Daily refresh of results and fixtures inside the backend, without a restart (ADR 013).
- Versioned API (`/v1` frozen, `/v2` current), new `GET /competitions` and `GET /teams`, and a rate limit of 120 requests a minute per client (ADR 014).
- App: Fixtures home with one tab per league, bottom navigation (Fixtures, Predict, Assistant, Settings), league picker, likely scores, offline cache with a banner, pull to refresh and plain-language errors.
- `ai/.env.example` listing every backend setting.

### Documentation
- ADRs 005 to 015.
- `docs/api.md` covering both API versions.
- `docs/releases/v2.0.0.md` — release notes.
- Reports on the multi-league retraining, the 2026/27 live check, draw handling, the goals model and the Kaggle extras experiment.

[2.0.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.0.0

---

## [1.0.0] — 2026-07-01

### Added

#### Stage 11 — Compose Multiplatform Android Application
- 8-screen Android app: Home, Match Prediction, Prediction Result, Explain Prediction, AI Assistant Chat, Model Information, Settings, About.
- MVVM architecture: Composables in `commonMain`, ViewModels in `androidMain`, repositories returning `NetworkResult<T>`.
- Ktor 2.3.12 HTTP client covering all 5 backend endpoints.
- Koin 3.5.6 dependency injection; AndroidX Navigation Compose 2.8.3 routing.
- `FootballTheme` with Material 3 light/dark colour scheme.
- 9 repository unit tests across 4 feature modules (JUnit 5 + MockK).
- `buildNeutralFeatures()` providing 44 neutral values for demo predictions (documented limitation).

#### Stage 12 — End-to-End Integration & Production Readiness
- 36 integration tests in `ai/tests/integration/` covering all 5 API endpoints with real model artifacts.
- Prediction pipeline integration tests: model load, structured output, probability sanity, latency (<500 ms).
- Explainability pipeline integration tests: SHAP values finite, positive/negative attribution verification, latency (<3 s).
- API integration tests: health, model info, predict, explain, and assistant graceful-503 without Ollama.
- Error recovery tests: 503 on missing model, 422 on bad input, 404/405 on wrong routes.
- Full pytest suite: 462 tests passing (426 unit + 36 integration).
- Performance benchmarks documented: prediction <100 ms, explanation <2 s, health <50 ms.
- `docs/demo/stage-12-demo.md` — complete end-to-end demo guide with prerequisites, flows, and troubleshooting.
- `docs/reports/stage-12-summary.md` — production readiness assessment.
- `docs/releases/v1.0.0.md` — final release notes.
- `docs/releases/v1.0.0-readiness.md` — final release readiness report.

### Documentation
- `docs/reports/stage-11-summary.md` — Android application stage report.
- `docs/reports/stage-12-summary.md` — end-to-end integration stage report.
- `docs/demo/stage-11-demo.md` — Android application demo guide.
- `docs/demo/stage-12-demo.md` — end-to-end integration demo guide.
- Demo index updated to include Stages 11 and 12.
- Docs index updated to include Stages 11 and 12 reports, demos, and release.
- `CHANGELOG.md` updated with [1.0.0] entries for Stages 11–12.
- `docs/showcase/` — project showcase, timeline, portfolio summary, 50-question interview guide, demo scripts (5/10/20-minute), and screenshot capture checklist.
- README.md rewritten as a recruiter/contributor-facing project showcase: tagline, key capabilities, architecture diagrams for every pipeline, lessons learned, and an explicit out-of-scope section.

[1.0.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v1.0.0

---

## [0.2.0] — 2026-06-30

### Added

#### Stage 8 — Explainable AI (SHAP)
- `explainability/` package: `SHAPExplainer`, `ExplainerCache`, `ExplainabilityPipeline`, `ExplanationService`.
- `shap.TreeExplainer` over the XGBoost booster with multi-class output normalisation to `(n_samples, n_features, n_classes)`.
- `ExplainerCache` — class-level dict keyed by model version; avoids rebuilding the explainer per request.
- `LocalExplanation` and `GlobalSummary` — frozen Pydantic models with predictions, probabilities, per-feature SHAP contributions, top-positive/negative features, and version metadata.
- Generated artifacts: `global_summary.json`, `local_explanations.json`, `summary_plot.png`, `feature_importance.png`, `waterfall/` (10 samples × 3 classes), `force/` (10 samples × 3 classes), `dependence/` (top 5 features).
- CLI: `uv run python -m explainability.pipeline` — runs on 380 matches, persists all artifacts to `ai/explanations/`.
- ADR 004: SHAP TreeExplainer chosen over XGBoost native importance, LIME, and Captum.
- 54 new tests across 8 modules (320 total at stage completion).

#### Stage 9 — FastAPI Backend
- FastAPI application at `ai/backend/` (shares the `ai/` uv workspace and venv).
- Endpoints: `GET /health`, `GET /model`, `POST /predict`, `POST /explain`.
- `pydantic-settings` config (`BackendSettings`) with `model_path` and `registry_path`.
- FastAPI lifespan loads `PredictionService` and `ExplanationService` once at startup into `app.state`.
- `Depends` dependency injection — no global state, no singletons.
- Structured exception handling: `ModelNotAvailableError` → 503, `FeatureMissingError` → 422, unexpected → 500.
- Request logging middleware recording method, path, status, and duration.
- OpenAPI schema auto-generated; Swagger UI at `/docs`, ReDoc at `/redoc`.
- 43 backend tests across 7 files (363 total at stage completion).
- Start command: `uv run uvicorn backend.app.main:app --reload`

#### Stage 10 — Football Intelligence Assistant
- `assistant/` package with 8 sub-packages: `ingestion`, `chunking`, `embeddings`, `retrieval`, `prompting`, `generation`, `services`, plus `pipeline.py` facade.
- `DocumentLoader` ingesting `.md` and `.json` knowledge files into `Document` objects.
- `TextChunker` splitting documents into overlapping chunks with stable SHA-1 IDs.
- `OllamaEmbedder` calling the Ollama embedding API (default: `nomic-embed-text`).
- `VectorStore` backed by numpy arrays, persisted to disk; cosine similarity retrieval.
- `OllamaGenerator` calling the Ollama chat API (default: `llama3.2`).
- `AssistantService` orchestrating embed → retrieve → prompt → generate pipeline.
- System prompt instructs the assistant to answer only from retrieved context, cite sources as `[source: <filename>]`, and admit when it lacks information.
- Low-relevance chunks (< 0.50 cosine similarity) filtered before context assembly.
- `AssistantPipeline` facade: `build_index()`, `load_index()`, `query()` — CLI-runnable with `--rebuild` flag.
- Backend integration: `POST /assistant/chat` endpoint, `ChatService` adapter, `AssistantNotAvailableError` → 503, graceful startup when Ollama is absent.
- `assistant_available` field on `/health` response.
- 52 new assistant + backend tests; all Ollama calls mocked (426 total passing).
- Index build command: `uv run python -m assistant.pipeline --rebuild`

### Documentation
- `docs/reports/stage-08-summary.md` — SHAP explainability stage report.
- `docs/reports/stage-09-summary.md` — FastAPI backend stage report.
- `docs/reports/stage-10-summary.md` — Football intelligence assistant stage report.
- `docs/demo/stage-08-demo.md` — SHAP explainability demo guide.
- `docs/demo/stage-09-demo.md` — FastAPI backend demo guide.
- `docs/demo/stage-10-demo.md` — AI assistant demo guide.
- `docs/adr/004-shap-for-explainability.md` — ADR for SHAP selection.
- `docs/releases/v0.2.0.md` — Release notes.
- `docs/releases/v0.2.0-readiness.md` — Release readiness report.
- README Mermaid diagram updated to show completed Stages 8–10 and planned Stage 11.
- ADR index updated to include ADR 004.

[0.2.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v0.2.0

---

## [0.1.0] — 2026-06-30

### Added

#### Stage 1 — Repository Foundation
- Repository directory structure, root configuration files, and `.gitignore`.
- GitHub issue templates (bug report, task, ADR request), PR template, and CODEOWNERS.
- CI workflow skeleton with GitHub Actions.
- Project instructions in `.claude/CLAUDE.md`.
- Documentation hierarchy under `docs/` including ADR policy and index.
- Playbook structure under `playbook/` for prompt templates.
- AI workspace and dataset directory skeletons.

#### Stage 2 — Compose Foundation
- Compose Multiplatform Android-first Gradle project with 14 modules (`app`, 7 core, 6 feature).
- Feature modules: `feature-home`, `feature-prediction`, `feature-match`, `feature-team`, `feature-assistant`, `feature-settings`.
- Core modules: `core-ui`, `core-design-system`, `core-navigation`, `core-model`, `core-network`, `core-common`, `core-testing`.
- MVVM architecture with sealed `UiState` classes and `StateFlow`-backed ViewModels.
- Material 3 design system tokens and theme.
- Ktor HTTP client configured in `core-network`.
- Spotless formatting and Detekt static analysis.

#### Stage 3 — AI Workspace
- Standalone Python 3.12 project under `ai/` managed with uv.
- Pydantic match schema (`schemas/match.py`) with 40+ validated fields.
- Schema validation test suite.
- Shared `exceptions.py` and `types.py` modules.
- Black, Ruff, MyPy, and pytest toolchain configured in `pyproject.toml`.

#### Stage 4 — Data Acquisition Framework
- `DatasetDownloader` orchestrating HTTP fetch → parse → normalise → validate → store.
- `HttpTransport` protocol with injectable `FakeTransport` for offline testing.
- Three provider implementations: `FootballDataProvider`, `FBrefProvider`, `UnderstatProvider`.
- `DatasetStorage` for raw bytes, Parquet DataFrames, and metadata JSON.
- `MetadataBuilder` producing `DatasetMetadata` with source provenance and version tags.
- 104 tests covering all providers, storage, and pipeline orchestration.

#### Stage 5 — Real Dataset Ingestion
- Premier League 2023/24 ingested from football-data.co.uk: 380 matches.
- Schema validation enforcing 9 completeness and quality rules via `DatasetValidator`.
- Versioned raw Parquet storage at `datasets/raw/`.
- `DatasetMetadata` with column counts, row counts, and source URL.
- CLI script `scripts/ingest_football_data.py` for pipeline execution.

#### Stage 6 — Feature Engineering
- `FeatureRegistry` with 9 registered composable feature generators.
- Features: `RollingFormFeature`, `GoalStatisticsFeature`, `HomeAdvantageFeature`, `AwayFormFeature`, `RestDaysFeature`, `HeadToHeadFeature`, `LeaguePositionFeature`, `EloRatingFeature`, `StrengthOfScheduleFeature`.
- `FeatureEngineeringPipeline` producing a 42-column feature matrix.
- Feature matrix saved as `datasets/features/feature_matrix.parquet`.
- `FeatureMetadata` with per-feature descriptions and generation report.
- 142 tests across all feature generators, pipeline, and registry.

#### Stage 7 — Model Training & Evaluation
- XGBoost multi-class classifier (`multi:softprob`) for Home/Draw/Away prediction.
- Chronological 70/15/15 train/validation/test split (`TrainValTestSplitter`).
- Early stopping on validation log loss.
- `TimeSeriesSplit` cross-validation (5 folds) via `CrossValidator`.
- Evaluation metrics: accuracy, F1 weighted, log loss, ROC AUC OvR.
- Training run artifacts persisted to `models/runs/<timestamp>/`.
- `models/latest/` symlinked to the most recent successful run.
- Auto-generated `model_card.md` for every training run.
- JSON-backed `ModelRegistry` with git commit traceability and framework version pinning.
- Evaluation report at `models/evaluation/evaluation_report.json`.
- `MatchPredictor` inference wrapper loading model and returning `MatchPrediction`.
- 3 ADRs accepted: XGBoost choice, joblib serialisation, chronological split.
- 48 new tests; 266 total tests passing.

[0.1.0]: https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v0.1.0
