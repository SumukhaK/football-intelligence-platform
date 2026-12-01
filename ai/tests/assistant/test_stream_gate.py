"""Tests for assistant.services.stream_gate (issue #182, ADR 029, ADR 030)."""

from __future__ import annotations

import pytest

from assistant.grounding import ungrounded_numbers
from assistant.prompting.templates import strip_citations
from assistant.services.stream_gate import GateStep, StreamGate

_TOOL = '{"probabilities": {"H": 0.4712, "D": 0.26, "A": 0.27}, "rank": 3}'
_FOLLOW_UP = ["And the draw?", _TOOL]


def _run(pieces: list[str], sources: list[str] | None) -> tuple[str, list[str]]:
    """Feed every piece and finish; return what was released and any verdict."""
    gate = StreamGate(sources)
    released, ungrounded = "", list[str]()
    for piece in pieces:
        step = gate.feed(piece)
        released += step.release
        ungrounded = ungrounded or step.ungrounded
    if not ungrounded:
        step = gate.finish()
        released += step.release
        ungrounded = step.ungrounded
    return released, ungrounded


@pytest.mark.parametrize(
    ("pieces", "sources", "expected"),
    [
        (["Arsenal are ", "favourites."], None, "Arsenal are favourites."),
        (
            ["Arsenal win [sou", "rce: tool pre", "dict_match] often."],
            None,
            "Arsenal win often.",
        ),
        (["Arsenal win.", " [source: tool predict_match]"], None, "Arsenal win."),
        (["See [1] and ", "[note] here."], None, "See [1] and [note] here."),
        (["They won 47", "."], None, "They won 47."),
        (["A chance of 0.", "47 today."], None, "A chance of 0.47 today."),
        (["Lyon lead Ligue ", "1 again."], _FOLLOW_UP, "Lyon lead Ligue 1 again."),
        (["A ", "47", "% chance."], _FOLLOW_UP, "A 47% chance."),
        (["  Leading space ", "is held."], None, "Leading space is held."),
        (["An open [source: never closed"], None, "An open [source: never closed"),
    ],
)
def test_grounded_text_is_released_without_citations(
    pieces: list[str], sources: list[str] | None, expected: str
) -> None:
    """A grounded answer comes out exactly as strip_citations would leave it."""
    released, ungrounded = _run(pieces, sources)
    assert ungrounded == []
    assert released == expected


def test_an_ungrounded_follow_up_number_is_never_released() -> None:
    """A follow-up number no tool returned stops the gate before it goes out."""
    gate = StreamGate(_FOLLOW_UP)
    first = gate.feed("The draw is ")
    second = gate.feed("33")
    third = gate.feed("% likely.")
    assert first == GateStep("The draw is", [])
    assert second == GateStep("", [])
    assert third.release == ""
    assert third.ungrounded == ["33"]
    assert gate.feed(" More text.").release == ""
    assert gate.finish().release == ""


def test_the_same_number_on_a_first_question_is_released() -> None:
    """With sources=None numbers are not checked, as today's recheck."""
    released, ungrounded = _run(["The draw is ", "33", "% likely."], None)
    assert ungrounded == []
    assert released == "The draw is 33% likely."


def test_a_number_inside_a_citation_is_checked_like_the_recheck() -> None:
    """The recheck reads the raw answer, citations included; so does the gate."""
    released, ungrounded = _run(["Likely. [source: 2019 report]"], _FOLLOW_UP)
    assert ungrounded == ungrounded_numbers("Likely. [source: 2019 report]", _FOLLOW_UP)
    assert "2019" not in released


_SAMPLES: list[tuple[str, list[str] | None]] = [
    ("Arsenal are favourites at 47% [source: tool predict_match].", _FOLLOW_UP),
    ("Arsenal are favourites at 47% [source: tool predict_match].", None),
    ("The draw is 26% and the away win 27%.", _FOLLOW_UP),
    ("The draw is 33% likely.", _FOLLOW_UP),
    ("PSG top Ligue 1 with a 0.47 chance.", _FOLLOW_UP),
    ("They finished 3rd [source: table.md] and then 12th.", _FOLLOW_UP),
    ("They finished 3rd [source: table.md] and then 12th.", None),
    ("See [1] and [note], not [source: a.md] [source: b.md].", None),
    ("  Leading and trailing spaces.  ", None),
    ("It ended 47.", _FOLLOW_UP),
    ("Unclosed [source: tool predict_match with 47", None),
    ("A 47.1% chance, then 0.4712 exactly [source: tool x].", _FOLLOW_UP),
    ("Version 1.6.2 out", ["1.6"]),
]


def _splits(answer: str) -> list[list[str]]:
    two = [[answer[:i], answer[i:]] for i in range(len(answer) + 1)]
    return [*two, list(answer)]


@pytest.mark.parametrize(("answer", "sources"), _SAMPLES)
def test_every_split_agrees_with_the_non_streaming_checks(
    answer: str, sources: list[str] | None
) -> None:
    """Every way of splitting gives the same text and the same verdict."""
    expected_bad = [] if sources is None else ungrounded_numbers(answer, sources)
    for pieces in _splits(answer):
        released, ungrounded = _run(pieces, sources)
        assert bool(ungrounded) == bool(expected_bad), pieces
        if expected_bad:
            assert ungrounded_numbers(released, sources or []) == [], pieces
        else:
            assert released == strip_citations(answer), pieces


def test_an_unclosed_bracket_that_is_not_a_citation_is_released() -> None:
    """Only a bracket that is or may become [source: is held back."""
    assert StreamGate(None).feed("See [note").release == "See [note"
    assert StreamGate(None).feed("See [sou").release == "See"
