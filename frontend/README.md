# frontend — Compose Multiplatform Android Application

Android client for the Football Intelligence Platform. Built with Compose Multiplatform (KMP), targeting Android API 26+.

## Stack

| Tool | Version | Role |
|---|---|---|
| Kotlin Multiplatform | 2.0.20 | Shared source across Android targets |
| Compose Multiplatform | 1.7.0 | Shared UI in `commonMain` |
| Ktor | 2.3.12 | HTTP client for FastAPI backend |
| Koin | 3.5.6 | Dependency injection |
| AndroidX Navigation Compose | 2.8.3 | Route-based navigation |
| AndroidX ViewModel | 2.8.3 | Lifecycle-scoped state holders |
| Kotlinx Serialization | 1.7.1 | JSON serialisation for API DTOs |
| Napier | 2.7.1 | KMP-compatible logging |
| Coil | 2.7.0 | Team crest and league emblem images |
| JUnit 5 + MockK + Turbine | — | Unit testing |

## Module Structure

```
app/                   — Application entry point, NavHost, bottom bar, Koin assembly
feature-home/          — Fixtures by league (the first screen; tap one to predict it) and the backend status card
feature-prediction/    — Prediction, Result, and Explain screens
feature-assistant/     — AI Assistant chat screen
feature-settings/      — Settings, Model Information, and About screens
feature-team/          — Favourite team picker (first launch and Settings) and the My Team tab
feature-auth/          — Sign in, invite code and consent screens, and the saved session token (ADR 022)
core-network/          — Ktor API service, auth API and session, offline response cache, HTTP client factory
core-model/            — Domain models and network result types
core-design-system/    — Material 3 theme and colour palette
core-navigation/       — Screen routes sealed class
core-ui/               — Shared UI components (loading, errors, offline banner, pull to refresh, team crests)
core-common/           — Dispatchers and date/time formatting
core-testing/, feature-match/ — empty, nothing depends on them
```

The app opens on sign-in (ADR 022): a green header over a sheet with two
tabs, Sign in and Invite code, which can be tapped or swiped. Invite code sets
a password with the one-time code from the owner, such as `K7QM-3XWD` (case,
spaces and dashes don't matter). The session token is kept in
private SharedPreferences (app backup is off, so it never leaves the device)
and sent as `Authorization: Bearer <token>` on every request. After sign-in the
app calls `GET /v2/me`; if the current notice still needs accepting it shows
the notice from the server with a "Store my question text" switch (off by
default). Any request answered 401 forgets the token and returns to sign-in,
and Settings has a Sign out entry. After consent, the account preference check
must succeed before entering the app; network and server failures offer retry.

When the server confirms no favourite exists, the app asks for a league and team on
one screen with two steps: a grid of league emblems, then the league's crests.
The chosen emblem morphs into the team step's header (a shared element
transition) and back. The choice is saved to the existing account store through
`/v2/me/preferences` before leaving the picker (ADR 035). It survives a new
install or app upgrade because the server is authoritative. SharedPreferences
caches only confirmed values under the signed-in account; old unscoped keys
are discarded. Fixtures opens on the favourite league's tab, listed first. A bottom bar
switches between Fixtures, Predict,
My Team and Assistant; a settings icon at the top right of each opens Settings.
The bar hides while the keyboard is open, so the chat gets the room, and the
Assistant has no back arrow, like the other tabs.
The Assistant remembers the chat (ADR 030): with each question it sends its
last 4 signed exchanges, so "and the draw?" follows on. New chat in its top bar
is available after the reply completes; reset attempts while sending are ignored.
New chat, or 30 minutes without a question, starts a fresh conversation.
Starter suggestions are withheld pending evaluation on the staging model and index.
My Team shows the favourite team's next match: kick-off, the win/draw/loss pick
with its top three reasons, the three likeliest scores and the clean-sheet
chance. A match leaves the card two hours after kick-off. Below it, Season outlook shows the projected
finish from `GET /v2/teams/{team}/outlook` (ADR 023): position and points,
the title, top-four and relegation chances, a chart of those chances
through the season (each point used only results known then) and attack and
defence strengths. Tapping it opens Projected Table with the favourite team
highlighted, fixed team identities and horizontally scrollable metrics.
Tap any heading to sort ascending, then tap it again to toggle direction.
Now and Proj sort the displayed points; projected rank stays attached to
each team. See [Android 2.6.2](../docs/releases/frontend-2.6.2.md) and
[Android 2.6.3](../docs/releases/frontend-2.6.3.md).
Settings shows the
saved team in one My team row; it reopens the picker with the saved league and
team checked and, once a team is saved, restarts the app so every screen loads
the new team. Every
API response is saved in the app's cache directory; when the server can't be
reached, screens show the saved data under an offline banner, and pulling down
on a screen fetches fresh data.

## Running Locally

1. Start the FastAPI backend (see [`backend/README.md`](../backend/README.md)). It must be reachable on `localhost:8000`.
   Sign-in works the same whether `AUTH_REQUIRED` is on or off. Create an invite to sign in with, then use the
   printed code on the Invite code tab:
   ```bash
   cd ai
   uv run python -m scripts.manage_accounts invite --email you@example.com
   ```

2. Launch an Android emulator (API 26+). The app calls API v2 at `http://10.0.2.2:8000/v2` (emulator localhost alias).
   For a real phone over USB, see [On a real phone](#on-a-real-phone).

3. Build and install:
   ```bash
   cd frontend
   ./gradlew assembleLocalDebug
   adb install app/build/outputs/apk/local/debug/app-local-debug.apk
   ```

## Running Tests

```bash
./gradlew testDebugUnitTest
./gradlew spotlessCheck detekt
```

Repository and network tests live in `src/commonTest/`. ViewModel and
date-formatting tests live in `src/androidUnitTest/`, next to the `androidMain`
code they cover.

## Architecture

The app follows MVVM with strict layer separation:

- **Composables** (`commonMain`) — receive `UiState` and callbacks, contain no logic
- **ViewModels** (`androidMain`) — own `StateFlow<UiState>`, use `viewModelScope`
- **Repositories** (`commonMain`) — suspend functions returning `NetworkResult<T>`
- **API Service** (`commonMain`) — `FootballApiService` interface, `KtorFootballApiService` impl

UI state is a sealed class per screen with `Loading`, `Success`, and `Error` variants.

Screen text lives in each module's `src/commonMain/composeResources/values/strings.xml`
and is read with `stringResource(Res.string.key)`. The app name and bottom bar
labels are the exception: they live in `app/src/main/res/values/strings.xml`. Every screen has previews in its
module's `androidMain` source set, wrapped in `PreviewSurface` (ADR 010).

## Backend Base URL

The app has two flavors, each with its own base URL:

| Flavor | App | Base URL |
|---|---|---|
| `local` | Football Intelligence (`com.footballintelligence.app`) | `http://10.0.2.2:8000`, the API on your PC as seen from the emulator |
| `staging` | Football Intelligence -stg (`com.footballintelligence.app.stg`, version `-stg`) | The hosted staging API (ADR 025) |

They install side by side. The staging address is not in Git: put it in
`frontend/local.properties`, then build:

```properties
staging.baseUrl=https://<staging service URL>
```

```bash
./gradlew assembleStagingDebug
```

A staging build without an `https://` address fails straight away instead
of producing an app that can't reach anything. `-PstagingBaseUrl=...` works
too; CI passes a placeholder so `assembleDebug` builds both flavors.

The staging build sends crash reports to Firebase Crashlytics once the user
has accepted the notice (ADR 028). It needs the owner's Firebase config at
`app/src/staging/google-services.json`, which is kept out of Git; without it
the build still works and sends nothing. The `local` build has no Firebase code.

### On a real phone

10.0.2.2 only exists inside the emulator. On a phone plugged in over USB,
forward the port and point the `local` build at the phone's own localhost:

```bash
adb reverse tcp:8000 tcp:8000
```

```properties
# frontend/local.properties
local.baseUrl=http://127.0.0.1:8000
```

Then build `assembleLocalDebug` as above. `-PlocalBaseUrl=...` works too. The
debug build already allows plain HTTP to `127.0.0.1` and `localhost`.

The rest of the network settings are in `core-network/src/commonMain/.../NetworkConfig.kt`:

```kotlin
data class NetworkConfig(
    val baseUrl: String = "http://10.0.2.2:8000",
    val apiVersion: String = "v2",
    val timeoutMs: Long = 30_000L,
    val connectTimeoutMs: Long = 5_000L,
    val signInTimeoutMs: Long = 60_000L,
    val chatStreamTimeoutMs: Long = 90_000L,
)
```

The short connect timeout makes an unreachable server fall back to saved data
quickly; `timeoutMs` bounds a request once connected. `crestUrl(team)` and
`emblemUrl(competition)` build the crest and emblem image URLs from the same
base URL (ADR 020).

Streamed assistant answers (ADR 037) come from `FootballApiService.chatStream`,
which reads `POST /v2/assistant/chat/stream` line by line with `SseParser`.
`chatStreamTimeoutMs` bounds the whole stream, because Ktor counts it in the
request timeout. The stream URL is kept out of the client's body logging (it
would delay the request and write the answer to logcat), and it is never
cached. Like any POST it is retried only after Cloud Run's own 429 (no server
instance free yet, so the question never reached the app), never after the
stream has started. A `404` means the server has no stream route, and the app
uses `POST /v2/assistant/chat` instead.

For a physical phone, see [On a real phone](#on-a-real-phone). Over Wi-Fi with your
machine's LAN IP instead, set `local.baseUrl` to it and also add that IP as a `<domain>` in
`app/src/debug/res/xml/network_security_config.xml`, which only allows plain HTTP to
10.0.2.2, localhost and 127.0.0.1.
