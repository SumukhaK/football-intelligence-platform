# API: Leagues, teams and fixtures

Part of the [API reference](../api.md). Paths are under `/v2` unless a section says otherwise; `/v1` keeps the frozen v1.0.0 contract (ADR 014).

## GET /competitions

The leagues the API serves (ADR 012): the Premier League, Bundesliga, La Liga,
Serie A and Ligue 1. Each comes with its latest season, team count, latest
result date and whether scoreline insights are available. Leagues without
loaded history are left out. Returns 503 when match history is not loaded.

```json
{
  "default": "Premier League",
  "competitions": [
    {
      "name": "Bundesliga",
      "season": "2026/27",
      "team_count": 18,
      "matches_through": "2026-09-20",
      "insights_available": true
    }
  ]
}
```

## GET /teams

Teams of a league's latest season. These are the names `/predict`, `/explain`
and `/insights` accept for that league. Pass `?competition=Bundesliga` to
choose the league; the default is the Premier League. An unknown league returns
422 `Unknown competition`.

```json
{
  "competition": "Premier League",
  "season": "2026/27",
  "teams": ["Arsenal", "Aston Villa", "..."]
}
```

Returns 503 when match history is not loaded.

## GET /teams/{team}/crest

Redirects (307) to the team's crest PNG on `crests.football-data.org`
(ADR 020). `team` is a name as `/teams` or `/fixtures` returns it, URL-encoded
(`/v2/teams/Nott'm%20Forest/crest`). A team without a known crest returns 404:

```json
{ "error": "No crest", "detail": "No crest is known for 'Atlantis'." }
```

## GET /teams/{team}/outlook

A team's projected season finish and how its chances have moved (ADR 023).
Pass `?competition=` for the league (default the Premier League). `team` is a
name from `/teams`.

The current projection plays every remaining fixture 10,000 times with the
league's goals model, the one `/insights` uses, and adds the simulated points
to today's table. `history` starts with one point before the first match,
then adds one per week of the season with matches. Each point uses only the
results before its date, and a goals model refitted on those results, so no
later information leaks in. History points use 2,000 simulations. A league's
history is computed on its first request and then cached.

```json
{
  "competition": "Premier League",
  "season": "2026/27",
  "team": "Arsenal",
  "as_of": "2026-10-08",
  "model_version": "dc-2026-10-08",
  "fitted_before": "2026-10-08",
  "simulations": 10000,
  "history_simulations": 2000,
  "projection": {
    "team": "Arsenal",
    "current_points": 13,
    "expected_points": 74.2,
    "most_likely_position": 2,
    "chance_first": 0.231,
    "chance_top_four": 0.792,
    "chance_bottom_three": 0.0
  },
  "strengths": { "attack": 1.23, "defence": 0.69 },
  "table": [ { "team": "Man City", "...": "..." } ],
  "history": [
    {
      "as_of": "2026-08-14",
      "played": 0,
      "most_likely_position": 3,
      "chance_first": 0.18,
      "chance_top_four": 0.71,
      "chance_bottom_three": 0.0
    }
  ]
}
```

- `table` holds every team's projection, highest expected points first.
- `strengths` are multiples of a league-average side, as in `/insights`. An
  attack above 1 scores more than average; a defence below 1 concedes fewer.
- `played` is the team's matches up to that point's `as_of`.
- `chance_bottom_three` is the relegation zone as three places. Some leagues
  relegate fewer directly or add a play-off.

Errors:

| Status | `error` | When |
|---|---|---|
| 422 | `Unknown competition` | The league is not served. |
| 422 | `Unknown team` | The team is not in the league this season. |
| 503 | `Season outlook not available` | No match history is loaded. |
| 503 | `Insights not available` | The league has no fitted goals model. |
| 503 | `Fixtures not available` | No fixtures dataset is loaded yet. |

## GET /competitions/{competition}/emblem

Redirects (307) to the league's emblem PNG on `crests.football-data.org`
(ADR 020). `competition` is a name as `/competitions` returns it, URL-encoded
(`/v2/competitions/Serie%20A/emblem`). A league without a known emblem returns
the same 404 `No crest` body as `/teams/{team}/crest`.

## GET /fixtures

A league's scheduled matches from today on, earliest first (ADR 015). Pass
`?competition=` to choose the league (default the Premier League) and
`?limit=` for how many to return (default 50, at most 400). Team names are the
ones `/predict` accepts. `kickoff` carries the league's UTC offset and is null
until the league confirms the time; `match_date` is always set.

```json
{
  "competition": "Premier League",
  "fixtures": [
    {
      "match_date": "2026-10-10",
      "kickoff": "2026-10-10T12:30:00+01:00",
      "home_team": "Arsenal",
      "away_team": "Leeds",
      "round": "Matchday 6"
    }
  ],
  "updated_at": "2026-09-29T07:06:38Z"
}
```

Schedules come from openfootball and are downloaded with the daily refresh,
or by hand with `uv run python -m scripts.refresh_fixtures --confirm`.
Returns 422 `Unknown competition` for an unserved league and 503
`Fixtures not available` before the first download.
