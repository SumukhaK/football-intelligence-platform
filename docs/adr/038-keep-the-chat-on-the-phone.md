# ADR 038 — Keep the Assistant Chat on the Phone

**Status:** Accepted (4 December 2026)

Extends ADR 030 (chat memory) and ADR 037 (streamed answers). Keeps ADR 034
(question text stored on the server only with consent) as it is.

## Context

The conversation lived only in `AssistantViewModel`'s memory. On a Pixel 7,
closing the app while an answer was loading or streaming, then reopening it,
showed an empty chat: the question, the partial answer and every earlier
message were gone (issue #232).

## Decision

- The app keeps the conversation **on the phone only**, in its own private
  `SharedPreferences` file (`assistant_chat`), as JSON (`SavedChat`: the
  conversation id, the last question's time and the messages). App backup is
  off, so it never leaves the phone. Nothing new is sent to or stored on the
  server.
- It is saved when a question is sent, when an answer finishes or fails, and
  when the app goes to the background (`ON_STOP`), which catches an answer
  still arriving. It is not written on every streamed word.
- On reopen the chat comes back only if its last question is under 30 minutes
  old, the same idle reset as ADR 030, and keeps the same conversation id, so
  the history sent with the next question matches the screen.
- An answer that was still arriving is shown with its text and marked
  **Answer interrupted**. A question with no answer at all gets an empty
  interrupted reply. The latest one has **Retry**, which asks the question
  again in its place. Interrupted answers are never sent back as history.
- The saved chat is filed under a SHA-256 hash of the session token. After
  sign-out or a different sign-in it is deleted at once, and a save from the
  old session (an answer finishing after sign-out) is dropped; the token
  itself is never written.
- Only the last 100 messages are kept, far more than the 4 exchanges sent as
  history.
- **New chat** deletes it.

## Consequences

- Closing the app no longer loses the conversation or the question.
- The server still finishes and charges an answer the app never shows. Letting
  the app pick that answer up would need the server to store answer text,
  which conflicts with ADR 034's default; not done.
- An answer cut off by the system killing the app *without* `ON_STOP` (a
  crash) is restored from the last save: the question survives, but the
  partial text may not.
