"""Tests for backend.app.services.season_router."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd
import pytest

from assistant.generation.generator import ToolCall
from backend.app.services.competitions import ServedCompetitions
from backend.app.services.season_router import (
    ABOUT_ME,
    FUTURE_SEASON_REPLY,
    PLAYER_REPLY,
    SeasonRouter,
)
from backend.app.services.season_service import SeasonService
from tests.backend.test_season_service import MATCHES, SCHEDULE

LEAGUES = ServedCompetitions(("Premier League", "Bundesliga"), "Premier League")
PL = {"competition": "Premier League"}


def _router(**overrides: object) -> SeasonRouter:
    fixtures = MagicMock()
    fixtures.schedule.return_value = SCHEDULE
    state = {
        "season_service": SeasonService(MATCHES, today=lambda: date(2026, 10, 8)),
        "fixtures_service": fixtures,
    }
    return SeasonRouter(SimpleNamespace(**{**state, **overrides}), LEAGUES)


def _calls(question: str) -> list[ToolCall]:
    route = _router().route(question)
    assert route is not None and route.reply is None
    return route.calls


@pytest.mark.parametrize(
    "question",
    ["Who will be the Premier League's top scorer?", "Who has the most assists?"],
)
def test_player_questions_get_a_fixed_reply(question: str) -> None:
    """Player questions are answered without the model: there is no player data."""
    route = _router().route(question)
    assert route is not None and route.reply == PLAYER_REPLY


def test_next_season_gets_a_fixed_reply() -> None:
    """A season that has not started is refused without the model."""
    route = _router().route("Who will win the Premier League next season?")
    expected = FUTURE_SEASON_REPLY.format(current="2026/27", season="2027/28")
    assert route is not None and route.reply == expected


@pytest.mark.parametrize(
    ("question", "date_arg"),
    [
        ("Who will top the Premier League after Boxing Day?", "2026-12-27"),
        ("Who tops the Premier League on Valentine's Day?", "2027-02-14"),
        ("Premier League table on 3 January", "2027-01-03"),
        ("Who is top of the Premier League at the end of November?", "2026-11-30"),
        ("Who will win the Premier League?", "end"),
        ("Which Premier League team will score the most goals?", "end"),
    ],
)
def test_table_questions_pick_the_date(question: str, date_arg: str) -> None:
    """Holidays, dates and season-end questions become a league_table date."""
    assert _calls(question) == [ToolCall("league_table", {**PL, "date": date_arg})]


def test_past_season_uses_the_final_table() -> None:
    """ "Who won in 2025/26" asks for that season's table, with no date."""
    calls = _calls("Who won the Premier League in 2025/26?")
    assert calls == [ToolCall("league_table", {**PL, "season": "2025/26"})]


def test_one_team_and_the_league_question_uses_its_league() -> None:
    """A team's name is enough to know which league's table to read."""
    calls = _calls("Will Arsenal win the league?")
    assert calls == [ToolCall("league_table", {**PL, "date": "end"})]


def test_derby_lists_meetings_and_predicts_the_next_one() -> None:
    """A named derby becomes head-to-head plus a prediction of the next meeting."""
    calls = _calls("Who wins the next Manchester derby?")
    assert calls == [
        ToolCall(
            "team_matches",
            {"team": "Man City", **PL, "limit": 1, "opponent": "Man United"},
        ),
        ToolCall(
            "predict_match",
            {"home_team": "Man City", "away_team": "Man United", **PL},
        ),
    ]


def test_full_club_names_are_recognised() -> None:
    """ "Manchester United" in a question is the data's "Man United"."""
    calls = _calls("When do Manchester United play Arsenal again?")
    assert calls[0] == ToolCall(
        "team_matches", {"team": "Man United", **PL, "opponent": "Arsenal"}
    )


def test_team_results_question() -> None:
    """One team and a results word lists that team's matches."""
    assert _calls("How did Arsenal do recently?") == [
        ToolCall("team_matches", {"team": "Arsenal", **PL})
    ]


def test_no_prediction_without_a_next_fixture() -> None:
    """With nothing left to play, only the results are fetched."""
    schedule = pd.DataFrame(columns=SCHEDULE.columns)
    fixtures = MagicMock()
    fixtures.schedule.return_value = schedule
    route = _router(fixtures_service=fixtures).route(
        "Will Arsenal win their next game?"
    )
    assert route is not None
    assert [call.name for call in route.calls] == ["team_matches"]


@pytest.mark.parametrize(
    "question",
    ["What was the model's test accuracy?", "Explain how SHAP values work."],
)
def test_platform_questions_go_to_the_model(question: str) -> None:
    """Questions about the platform itself are not routed."""
    assert _router().route(question) is None


def test_no_history_means_no_routing() -> None:
    """Without match history the model handles everything, as before."""
    assert _router(season_service=None).route("Who won the league?") is None


def test_unknown_opponent_is_left_to_the_model() -> None:
    """With one side unrecognised, the router must not predict another match."""
    assert (
        _router().route("What does the model predict for Atlantis FC vs Arsenal?")
        is None
    )


NEXT_PREDICTION = ToolCall(
    "predict_match", {"home_team": "Man City", "away_team": "Arsenal", **PL}
)


@pytest.mark.parametrize(
    "question",
    [
        "What does the model say about Arsenal next match?",
        "Who is favourite in Arsenal's next game?",
    ],
)
def test_one_team_next_match_gets_that_fixture_predicted(question: str) -> None:
    """Issue #236: the next fixture is predicted, home side from the schedule."""
    assert _calls(question) == [
        ToolCall("team_matches", {"team": "Arsenal", **PL, "limit": 1}),
        NEXT_PREDICTION,
    ]


@pytest.mark.parametrize(
    "question",
    [
        "Explain the pick for Man City vs Arsenal",
        "Explain the pick for Arsenal vs Man City",
    ],
)
def test_the_pick_predicts_the_scheduled_fixture(question: str) -> None:
    """Issue #236: in either naming order, the home side is the schedule's."""
    assert _calls(question)[-1] == NEXT_PREDICTION


def test_next_match_without_a_prediction_lists_only_the_next_one() -> None:
    """ "When is the next match" gets one result and one fixture, not a list."""
    assert _calls("When is Arsenal's next match?") == [
        ToolCall("team_matches", {"team": "Arsenal", **PL, "limit": 1})
    ]


def test_who_do_they_play_next_gets_the_next_fixture() -> None:
    """Issue #236: "play next" is a next-match question, not left to the model."""
    assert _calls("Who does Arsenal play next?") == [
        ToolCall("team_matches", {"team": "Arsenal", **PL, "limit": 1})
    ]


@pytest.mark.parametrize(
    "question",
    [
        "How does the model work for Arsenal?",
        "What features does the model use for Arsenal?",
        "How accurate is the model on Arsenal games?",
        "How does the model rate Arsenal's attack?",
        "What are Arsenal's expected goals this season?",
        "Arsenal's favourite formation",
    ],
)
def test_model_and_pick_words_alone_go_to_the_model(question: str) -> None:
    """Without a coming match, these are platform or off-topic questions."""
    assert _router().route(question) is None


@pytest.mark.parametrize(
    "question",
    [
        "Explain the model's pick for Arsenal's last game",
        "Why did the model pick Arsenal last week?",
    ],
)
def test_a_past_pick_is_not_answered_with_the_next_prediction(question: str) -> None:
    """A question about a played match gets results, not the next fixture's odds."""
    assert [call.name for call in _calls(question)] == ["team_matches"]


def _as_fan(question: str, team: str = "Man United") -> str:
    """The question as the chat service sends it for a user with a favourite."""
    return f"{question}{ABOUT_ME}{team} in the Premier League.)"


def test_the_favourite_is_not_the_opponent_of_a_named_team() -> None:
    """Issue #236: a Man United fan asking about Arsenal gets Arsenal's next match."""
    route = _router().route(_as_fan("Who does Arsenal play next?"))
    assert route is not None
    assert route.calls == [
        ToolCall("team_matches", {"team": "Arsenal", **PL, "limit": 1})
    ]


def test_we_means_the_favourite_next_to_a_named_team() -> None:
    """ "Will we beat Arsenal?" is the fan's team against Arsenal."""
    route = _router().route(_as_fan("Will we beat Arsenal?"))
    assert route is not None
    assert route.calls[0] == ToolCall(
        "team_matches", {"team": "Arsenal", **PL, "limit": 1, "opponent": "Man United"}
    )


def test_with_no_team_named_the_favourite_is_the_team() -> None:
    """ "When do we play next?" asks about the fan's own team."""
    route = _router().route(_as_fan("When do we play next?"))
    assert route is not None
    assert route.calls == [
        ToolCall("team_matches", {"team": "Man United", **PL, "limit": 1})
    ]


@pytest.mark.parametrize(
    "question",
    ["Can you tell us who Arsenal play next?", "Let us know Arsenal's last results"],
)
def test_us_in_tell_us_is_not_the_favourite(question: str) -> None:
    """ "Tell us" is a figure of speech, not the fan's team as opponent."""
    route = _router().route(_as_fan(question))
    assert route is not None
    assert "opponent" not in route.calls[0].arguments


def test_a_derby_the_router_does_not_know_goes_to_the_model() -> None:
    """ "The derby" with no known pair must not predict the fan's next match."""
    assert _router().route(_as_fan("Who wins the derby?", "Man City")) is None
