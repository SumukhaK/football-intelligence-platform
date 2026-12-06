# Demo Video

A 2½-minute (2:27), narrated walk-through of the whole system, recorded on
22 October 2026 from `develop` at release v2.6.3. The assistant scene was
re-recorded on 4 December 2026 from `develop` with streamed answers (ADR 037),
which shipped as release v2.7.0.

**▶ [Watch the video](https://fip-ai.dev/demo.mp4)** (MP4, 1080p, about
4 MB, served with the [project website](../../site/README.md) from
`docs/site/demo.mp4`). English subtitles are burned into the video and also
provided as [`demo.srt`](demo.srt).

The 22 October cut, before streaming, and the 14 October recording are in the Git history of `docs/site/demo.mp4`
(PR #111). The earlier 3-minute recording of release v2.0.0 is still attached
to the [v2.0.0 release](https://github.com/SumukhaK/football-intelligence-platform/releases/tag/v2.0.0).

---

## Scenes

| Time | Scene | What you see |
|---|---|---|
| 0:00 | Title | What the project is, and the version recorded |
| 0:15 | Architecture | Data, Drishti and the goals model, FastAPI and the clients |
| 0:31 | App: Sign-in | Redeeming a one-time invite code, then the consent notice |
| 0:44 | App: My Team | The favourite team's next match, the pick and why on one outcome bar, the season outlook and the projected table |
| 1:02 | App: Fixtures and prediction | League tabs with the favourite team's match marked, then probabilities and the likeliest scores |
| 1:14 | App: Explanation | SHAP factors for and against the pick in plain football language |
| 1:21 | App: Assistant | Streamed answers: typing dots, then the words as the model writes them. "Where will my team finish?" answered for Arsenal, two follow-ups that use "they" and "their", and "About N questions left today" |
| 1:57 | App: Model information | Drishti, its version and its season metrics |
| 2:04 | Backend | The FastAPI `/docs` page: accounts, preferences, the assistant and the probes |
| 2:14 | Telemetry | One chat request's JSON log events: the tool call, two model calls, tokens, cost and the history turns carried |
| 2:23 | Close | Runs on a laptop, ready for Cloud Run |

---

## How It Was Made

- **Everything on screen is real.** The app scenes are screen recordings
  (`adb screenrecord`) from a Pixel 7 emulator running the `local` debug
  build against the local backend. The backend ran with the hosted settings
  switched on: invite-only sign-in, the Llama Guard check, daily token budgets
  and JSON logs, with the assistant on Cloudflare Workers AI
  (`gemma-4-26b-a4b-it`, thinking off) and its Workers AI index. The `/docs`
  page was captured with headless Microsoft Edge. The telemetry scene lists the
  real JSON log events the backend wrote for the last chat question, with its
  `X-Request-ID`, trimmed to their key fields.
- **Streaming re-record (4 December 2026).** The assistant scene was recorded
  again on a Pixel 6 Pro emulator against the local backend from `develop`,
  with streaming on and the same hosted settings. In that scene the waits are
  sped up and the streaming itself is slowed a little so the growing answer
  can be seen. The title card's version line and the second narrated sentence
  changed to say the video shows streamed answers; the rest of the video is
  the 22 October cut.
- **v2.7.0 label (6 December 2026).** The title card's version line, the
  second subtitle and its narration (the same `en-GB-RyanNeural` voice) were
  changed from "2.6.3 with streamed answers" to "2.7.0", the release the
  streamed build shipped as. Nothing else in the video changed; the README
  thumbnail and the site poster say v2.7.0 too.
- **Edits.** App recordings are sped up or slowed to match the narration, and
  the waits between questions in the assistant scene are cut. The Explanation
  scene is a still screenshot. The invite code shown belongs to a local demo
  account.
- **Narration.** An AI voice (`en-GB-RyanNeural` via `edge-tts`) reads the
  script. Each subtitle is one narrated sentence, timed to its audio.
- **Assembly.** ffmpeg (from the `imageio-ffmpeg` package) cut and joined the
  scenes and burned in the subtitles; title, diagram and telemetry cards and
  the README thumbnail were drawn with Pillow.
