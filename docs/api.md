# API Reference

FastAPI backend in `ai/backend/`. The OpenAPI docs are served at `/docs`, and
this page summarises the contract.

Errors return JSON `{ "error": "...", "detail": "..." }` with extra fields
where noted.

## Versions

The API has two versions (ADR 014). Every endpoint below is described as it
works in **v2**, under the `/v2` prefix, for example `POST /v2/predict`.

| Version | Paths | Model | Leagues |
|---|---|---|---|
| v2 (current) | `/v2/...` | Latest five-league model | All five (ADR 012) |
| v1 (frozen) | `/v1/...` and unversioned paths | Original model `20260630_132617` | Premier League only |

v1 keeps the release v1.0.0 contract so older clients keep working. It serves
`/health`, `/model`, `/teams`, `/predict`, `/explain` and `/assistant/chat`.
Its responses have no `competition` or `draw_possible` field, and its
explanations have no `display_name` or `display_value`. Naming any league
other than the Premier League returns 422 `Unknown competition`.
`/competitions`, `/fixtures`, `/insights` and `/teams/{team}/outlook` exist only in v2. The unversioned paths
behave exactly like `/v1` and are left out of the docs page.

## Rate limit

Each client address may make `RATE_LIMIT_PER_MINUTE` requests in any
one-minute window (default 120; `off` turns it off). Beyond that the server
answers 429 `{ "error": "Too many requests", "detail": "..." }` with a
`Retry-After` header in seconds. Health checks and the docs are never limited.

Behind a proxy, set `TRUSTED_PROXY_HOPS` to the number of proxies that append
to `X-Forwarded-For` (1 on Cloud Run). The limiter then counts the address the
outermost trusted proxy saw, so a client cannot dodge it by sending its own
`X-Forwarded-For`. With the default 0 the header is ignored.

## Request size

A request body may be at most `MAX_BODY_BYTES` (default 24576, enough for a question with its chat history, ADR 030). A larger
`Content-Length` gets 413 `Request too large`, and a chunked body with no
`Content-Length` gets 411 `Length required`. A chat `message` may be at most
1000 characters; a longer one gets 422. Every response carries
`X-Content-Type-Options: nosniff`.

## Request IDs

Every response, including 429 and 500 responses, carries an `X-Request-ID`
header. If the request sent `X-Request-ID` and its value is 8 to 64 characters
from `A-Z a-z 0-9 . _ -`, the same value is returned; otherwise the server
creates one (32 lowercase hex characters). The server's log lines for that
request carry the same ID, so quote it when reporting a problem
([telemetry contract](observability/telemetry-contract.md), ADR 024).

---

## Sign-in and consent

With `AUTH_REQUIRED=true` (staging and production), every `/v2` data route needs `Authorization: Bearer <token>` from a signed-in user who has accepted the current notice. `/v2/health`, `/docs`, `/redoc`, `/openapi.json`, the crest and emblem redirects (image loaders send no token) and the routes below stay open. `/v1` and unversioned paths are not mounted, because they would bypass sign-in. `AUTH_REQUIRED` is off by default, so local development needs no token (ADR 022).

Accounts are invite-only. The owner creates an invite with `uv run python -m scripts.manage_accounts invite --email <email>`.

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/v2/auth/redeem-invite` | `email`, `code` (as `XXXX-XXXX`; case, spaces and dashes are ignored), `password` (10+ characters) | `{ "token", "expires_at" }`. Creates the account, or resets its password with a new invite, and ends older sessions. |
| POST | `/v2/auth/login` | `email`, `password` | `{ "token", "expires_at" }`. Sessions last 30 days. |
| POST | `/v2/auth/logout` | none | 204; ends the session behind the token. |
| GET | `/v2/me` | none | `email`, `consent_required`, `consent_version`, `consent_text`, `store_questions` |
| POST | `/v2/me/consent` | `version`, `store_questions` (default false) | The updated `/v2/me` body. With `store_questions` true, each later chat question's text is kept for 90 days (not the answer, ADR 034); false stops it. |
| GET | `/v2/me/preferences` | none | `email`, `favourite: null` or `{league, team}`; [account preference contract](api-account-preferences.md) |
| PUT | `/v2/me/preferences` | `{favourite: {league, team}}` | Updated preferences for the authenticated account only (ADR 035) |

Errors:

| Status | `error` | When |
|---|---|---|
| 400 | `Invalid invite` | No invite for this email, or the code is wrong. |
| 409 | `Invite already used` | The right code, already redeemed: the account exists, so sign in. Only the code's holder gets this answer. |
| 410 | `Invite expired` | The right code, older than 7 days: ask for a new one. |
| 401 | `Not signed in` | No token, or an unknown, expired or revoked one. |
| 401 | `Invalid credentials` | Wrong email or password; the message never says which. |
| 403 | `Consent required` | The current notice has not been accepted, or `version` is not the current one. |
| 403 | `Account blocked` | The account is banned. |
| 422 | `Password too short` | Fewer than 10 characters. |
| 429 | `Too many attempts` | 5 failed sign-ins for the email within 15 minutes; it is locked for 15 minutes. |

---

## Endpoints

Each area has its own page:

| Page | Endpoints |
|---|---|
| [Health and model](api/health.md) | `GET /health`, `GET /v2/live`, `GET /v2/ready`, `GET /model` |
| [Leagues, teams and fixtures](api/leagues-and-teams.md) | `GET /competitions`, `GET /teams`, `GET /teams/{team}/crest`, `GET /teams/{team}/outlook`, `GET /competitions/{competition}/emblem`, `GET /fixtures` |
| [Predictions, explanations and insights](api/predictions.md) | `POST /predict`, `POST /explain`, `POST /insights` |
| [The assistant](api/assistant.md) | `POST /assistant/chat`, `POST /v2/assistant/chat/stream` (ADR 037) |
| [Keeping match history current](api/match-history.md) | The daily refresh of results and fixtures |
