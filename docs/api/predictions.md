# API: Predictions, explanations and insights

Part of the [API reference](../api.md). Paths are under `/v2` unless a section says otherwise; `/v1` keeps the frozen v1.0.0 contract (ADR 014).

## POST /predict

Predicts home win (H), draw (D) or away win (A).

Request:

| Field | Type | Required | Description |
|---|---|---|---|
| `home_team` | string | yes | A name from `/teams`. |
| `away_team` | string | yes | A name from `/teams`. |
| `competition` | string | no | A league from `/competitions`. Defaults to the Premier League. Teams must belong to it. |
| `match_date` | date | no | Only matches before this date are used. Defaults to today. |
| `features` | object | no | Pre-computed feature vector. When omitted, the server computes all 42 model features from match history with the training feature pipeline. |

```json
{ "home_team": "Arsenal", "away_team": "Man City", "match_date": "2026-10-03" }
```

Response:

```json
{
  "competition": "Premier League",
  "home_team": "Arsenal",
  "away_team": "Man City",
  "predicted_result": "H",
  "probability_home": 0.410,
  "probability_draw": 0.251,
  "probability_away": 0.340,
  "confidence": 0.410,
  "draw_possible": false,
  "model_version": "20261007_154105"
}
```

`draw_possible` is true when `probability_draw` is at least 0.28, the
`DRAW_POSSIBLE_THRESHOLD` setting. About 3 in 10 matches are flagged, and those
end level more often than the rest. It does not change `predicted_result`
(ADR 011, [draw report](../reports/draw-handling.md)).

Errors:

| Status | `error` | When |
|---|---|---|
| 422 | `Unknown competition` | The league is not served. Includes `competition` and `supported`. |
| 422 | `Unknown team` | A team did not play in the league's latest season. Includes `team`. |
| 422 | `Missing feature columns` | Supplied `features` lack model columns. Includes `missing`. |
| 503 | `Model not available` | No model loaded. |
| 503 | `Match features not available` | `features` omitted and no match history loaded. |

## POST /explain

Same request and errors as `/predict`. Adds SHAP attributions in
`top_positive_features`, `top_negative_features` and `all_contributions`, plus
`model_version`, `feature_version`, `dataset_version` and
`explanation_timestamp`. Each item has:

| Field | Example | Description |
|---|---|---|
| `feature_name` | `home_elo_before` | Model feature identifier |
| `feature_value` | `1617.748` | Value used by the model, after imputation |
| `shap_value` | `0.337` | Push toward (positive) or away from the predicted outcome |
| `display_name` | `Arsenal team strength rating` | Fan-friendly label with team names filled in |
| `display_value` | `1618` | Fan-friendly value: counts ("9 of 10"), rates ("68%"), positions ("10th"), days ("7 days") |

Labels live in `ai/explainability/feature_labels.py`; every model feature has
one, and a test enforces it.

The request is the same as `/predict`, including the optional `competition`. The response echoes `competition`.

## POST /insights

The goals model's view of a fixture (ADR 009): the five most likely scores,
expected goals, goal markets, team strengths and plain-language reasons. The
server fits a Dixon-Coles model on its match history at startup, using matches
before that day. Probabilities are likelihoods, not betting advice. The headline
home/draw/away pick still comes from `POST /predict`.

Request:

```json
{ "home_team": "Arsenal", "away_team": "Chelsea", "competition": "Premier League" }
```

`competition` is optional and defaults to the Premier League. The server fits a
goals model for each served league.

Response (abridged):

```json
{
  "home_team": "Arsenal",
  "away_team": "Chelsea",
  "model_version": "dc-2026-09-28",
  "fitted_before": "2026-09-28",
  "expected_goals": { "home": 1.95, "away": 0.98 },
  "top_scores": [
    { "home": 1, "away": 1, "probability": 0.112 },
    { "home": 2, "away": 0, "probability": 0.102 }
  ],
  "markets": {
    "btts": 0.544, "over_1_5": 0.799, "over_2_5": 0.560, "over_3_5": 0.336,
    "home_clean_sheet": 0.376, "away_clean_sheet": 0.143
  },
  "outcome": { "home": 0.590, "draw": 0.235, "away": 0.175 },
  "strengths": {
    "home_attack": 1.23, "home_defence": 0.69,
    "away_attack": 1.13, "away_defence": 1.06
  },
  "reasons": [
    "Arsenal concede 31% fewer goals than an average side in this league",
    "Arsenal score 23% more goals than an average side in this league",
    "Chelsea score 13% more goals than an average side in this league"
  ]
}
```

`strengths` are multiples of a league-average side: attack above 1 scores
more, and defence below 1 concedes fewer. `home_clean_sheet` is the chance the
away side does not score.

Errors:

| Status | `error` | When |
|---|---|---|
| 422 | `Unknown team` | A team did not play in the latest season. Includes `team`. |
| 503 | `Insights not available` | The goals model could not be fitted at startup. |
