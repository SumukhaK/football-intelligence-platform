# API: Health and model

Part of the [API reference](../api.md). Paths are under `/v2` unless a section says otherwise; `/v1` keeps the frozen v1.0.0 contract (ADR 014).

## GET /health

Service status.

```json
{
  "status": "ok",
  "model_loaded": true,
  "explainability_available": true,
  "assistant_available": false,
  "fixture_features_available": true,
  "insights_available": true,
  "matches_through": "2026-09-20",
  "last_refresh_at": "2026-09-29T07:01:31+05:30",
  "last_refresh_error": null,
  "version": "2.7.0"
}
```

`matches_through` is the date of the latest result the server holds.
`last_refresh_at` and `last_refresh_error` describe the most recent daily
refresh (ADR 013); both are null until one has run.

`fixture_features_available` is true when match history is loaded, so
requests may omit `features` (ADR 008). `insights_available` is true when the
goals model was fitted at startup, so `POST /insights` works.

## GET /v2/live and GET /v2/ready

Probes for the hosting platform (ADR 025). Both exist only under `/v2`, stay
open when `AUTH_REQUIRED` is on, and are never rate limited.

`/v2/live` answers `{"status": "alive"}` whenever the process serves requests.

`/v2/ready` answers `{"status": "ready"}` when every component predictions
need loaded at startup: the prediction model, the explainer, the match
history, the goals models, the fixtures and the season outlook. Otherwise it
answers 503:

```json
{"error": "Not ready", "detail": "Components not loaded: prediction_model"}
```

Neither probe calls the assistant's model provider, so a provider outage
never marks the API unready. `/health` stays the place for diagnostics.

## GET /model

Registry entry of the served model: `model_name`, `model_version`,
`dataset_version`, `training_timestamp`, `git_commit` and `metrics`.
`model_name` is the model's public name, `Drishti` by default
(`PREDICTION_MODEL_NAME`, ADR 033); `model_version` stays the technical
identifier. Returns 503 when no
model is registered. A model trained with a test season reports its test
metrics (`accuracy`, `log_loss`, ...). The served refit (ADR 017) has no test
season, so it reports its scores on the current season so far, named by season
(`accuracy_2026_27`, `log_loss_2026_27`, `rps_2026_27`, `brier_2026_27`).
