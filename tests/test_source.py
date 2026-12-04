"""Tests against fixtures taken from the real textbook, not against the network.

Every trap in here was walked into while writing the parser, which is why each
test says what it would catch.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dracor_textbook_mcp.source import (
    figure_source_path,
    one_section,
    parse_assessment,
    parse_chapter_meta,
    parse_figures,
    parse_quiz_literals,
    parse_toc,
    sections,
    to_prose,
)

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text("utf-8")


# ------------------------------------------------------------------ contents


def test_the_order_comes_from_the_book_not_the_directory():
    """`_toc.yml` is where the editors say what belongs to the book, in which
    order, and which self-test belongs to which chapter. A directory listing
    knows none of that."""
    chapters = parse_toc(fixture("_toc.yml"))
    assert [c.number for c in chapters] == ["01", "02", "03", "04", "05", "06", "A"]
    assert chapters[0].assessment is None, "the preface has no self-test"
    assert sum(1 for c in chapters if c.assessment) == 5
    api = next(c for c in chapters if c.number == "05")
    assert api.path == "chapters/05-api-working-with-dracor-programmatically.md"
    assert api.assessment == "assessment/05-api-working-with-dracor-assessment.md"
    assert api.page.endswith(".html")


def test_the_appendix_is_designated_by_the_letter_the_book_gives_it():
    """An appendix has no number in its file name, so it used to get "" - and
    every tool that wants a chapter refused it, because "" is not a chapter.
    The editors do give it a designation, in the title ("A. Running the
    Textbook ..."), and that is what is read here rather than invented."""
    chapters = parse_toc(fixture("_toc.yml"))
    appendix = chapters[-1]
    assert appendix.number == "A"
    assert appendix.path == "appendix/running-the-textbook-as-an-interactive-notebook.md"
    assert appendix.assessment is None
    assert appendix.page == "appendix/running-the-textbook-as-an-interactive-notebook.html"


# -------------------------------------------------------------------- status


def test_authors_are_read_however_they_were_written():
    """Chapter 5 writes `author:`, chapter 2 writes `authors:` with two names in
    one semicolon-separated string. Picking one convention would silently drop a
    co-author."""
    five = parse_chapter_meta(fixture("chapter-05.md"))
    two = parse_chapter_meta(fixture("chapter-02.md"))
    assert five.authors == ("Ingo Börner",)
    assert two.authors == ("Daniil Skorinkin", "Julia Jennifer Beine")


def test_a_draft_and_a_review_status_are_two_statements():
    """They come from two places - a warning in the body and the metadata block -
    and a chapter can carry both. Merging them into one "status" would be an
    invention."""
    two = parse_chapter_meta(fixture("chapter-02.md"))
    assert two.draft is True
    assert "draft" in two.draft_note.lower()
    assert two.review_status == "in progress"

    five = parse_chapter_meta(fixture("chapter-05.md"))
    assert five.draft is False
    assert five.review_status == "Revised"
    assert five.reviewer == "Antonio Rojas Castro"
    assert five.version.startswith("0.2")


# ---------------------------------------------------------------- self-tests


def test_the_quiz_data_is_python_not_json():
    """`"correct": False`. A JSON parser returns nothing here and says nothing
    about it - which is how a first attempt found zero questions in a file with
    ten."""
    text = fixture("assessment-05.md")
    with pytest.raises(json.JSONDecodeError):
        json.loads(text[text.index("q1 = [") + 5 : text.index("display_quiz(q1")])
    assert len(parse_quiz_literals(text)) == 6


def test_a_nested_bracket_does_not_end_the_question():
    """Each question contains `"answers": [...]`, so a non-greedy `\\[.*?\\]`
    stops at the end of the answers rather than of the question."""
    literal = '''q1 = [{"question": "Which?", "type": "multiple_choice", "answers": [
        {"answer": "a [bracketed] one", "correct": False, "feedback": "no"},
        {"answer": "b", "correct": True, "feedback": "yes"}]}]
'''
    parsed = parse_quiz_literals(literal)
    assert len(parsed) == 1
    assert len(parsed[0]["answers"]) == 2, "a bracket inside an answer must not end the count"


def test_all_ten_questions_are_found_and_told_apart():
    """Six multiple choice and four hands-on exercises. Parsing only the quiz
    blocks finds six and leaves four unmentioned, which is worse than failing:
    a self-test would silently be 40 % shorter."""
    questions = parse_assessment(fixture("assessment-05.md"))
    assert [q.number for q in questions] == list(range(1, 11))
    assert sum(1 for q in questions if q.kind == "multiple_choice") == 6
    assert sum(1 for q in questions if q.kind == "exercise") == 4
    for q in questions:
        if q.kind == "multiple_choice":
            assert len(q.answers) == 4
            assert sum(1 for a in q.answers if a.correct) == 1
            assert all(a.feedback for a in q.answers), "the authors wrote feedback for every option"


def test_an_exercise_keeps_prompt_and_reference_apart():
    """On the page the reference solution sits in a dropdown, hidden until the
    reader asks. The parser keeps that separation so the server can too - and
    the outer fence is longer than the ```python inside it, which is why the
    pattern has to match the fence it opened with."""
    questions = parse_assessment(fixture("assessment-05.md"))
    seven = next(q for q in questions if q.number == 7)
    assert seven.kind == "exercise"
    assert "TODO" in seven.text, "the prompt is the version with the gaps"
    assert seven.reference, "the reference solution must be captured, not swallowed by the inner fence"
    assert "requests.get" in seven.reference
    assert "TODO" not in seven.reference
    assert seven.executed, "and what running it prints"


# ------------------------------------------------------------------- reading


def test_prose_keeps_the_code_and_drops_the_machinery():
    prose = to_prose(fixture("chapter-05.md"))
    assert not prose.startswith("---"), "front matter is gone"
    assert ":tags:" not in prose, "cell tags are gone"
    assert "{code-cell}" not in prose
    assert "```" in prose, "but the code is still there"
    assert len(sections(prose)) > 3


def test_one_section_stops_at_the_next_heading_of_its_level():
    prose = "# Title\n\nintro\n\n## One\n\nalpha\n\n### Deeper\n\nbeta\n\n## Two\n\ngamma\n"
    part = one_section(prose, "One")
    assert part is not None
    assert "alpha" in part and "beta" in part, "a deeper heading belongs to it"
    assert "gamma" not in part, "a sibling heading ends it"
    assert one_section(prose, "nothing like this") is None


# ------------------------------------------------------------------- figures


def test_a_figure_carries_what_the_authors_said_about_it():
    """A figure without its caption is a riddle, and the alt text is the
    description somebody wrote for a reader who cannot see it."""
    figures = parse_figures(fixture("chapter-05.md"))
    assert len(figures) == 8
    assert all(f.alt for f in figures), "every figure in this chapter has an alt text"
    one = next(f for f in figures if f.name == "swaggerui-corpora-endpoint.png")
    assert "Swagger UI" in one.alt
    assert one.caption.startswith("The `/corpora` endpoint")


def test_a_figure_path_is_resolved_against_the_chapter():
    """Chapters sit in `chapters/` and write `../images/...`; the fetcher wants
    the path from the docs root."""
    assert (
        figure_source_path("chapters/05-api.md", "../images/api/x.png") == "images/api/x.png"
    )
    assert figure_source_path("chapters/05-api.md", "./pic.png") == "chapters/pic.png"


def test_the_anchors_match_the_rendered_page_exactly():
    """A link that looks right and does not jump is worse than no link, so the
    rule is checked against the ids the published page actually carries
    (`chapter-05-anchors.txt`, taken from it). Two mistakes it catches:

    * the headings are numbered ("4. Theoretical Background") and Jupyter Book
      drops the number from the fragment — keeping it matched nothing at all;
    * a `#` at the start of a line inside a code fence is a Python comment, and
      chapter 5 has 29 of them. Counting those as headings produced 67 sections
      where the page has 38, and 29 anchors pointing nowhere.
    """
    from dracor_textbook_mcp.source import anchor

    prose = to_prose(fixture("chapter-05.md"))
    computed = [anchor(title) for title in sections(prose) if anchor(title)]
    published = [line for line in fixture("chapter-05-anchors.txt").split() if line]

    assert len(published) == 38
    assert sorted(computed) == sorted(published), "every anchor, and no invented ones"


def test_a_python_comment_is_not_a_heading():
    prose = to_prose("""---
title: x
---

# Real heading

```{code-cell} ipython3
# Request JSON (the default)
import requests
```

## Another real one
""")
    assert sections(prose) == ["Real heading", "Another real one"]


def test_unwrapping_a_directive_keeps_the_fences_balanced():
    """It used to replace the opening fence and leave the closing one, so every
    fence after it was out of step."""
    prose = to_prose("""---
title: x
---

# One

````{admonition} Reference solution
:class: tip, dropdown
```python
x = 1
```
````

## Two
""")
    assert sections(prose) == ["One", "Two"], "the heading after the admonition survives"
    assert prose.count("```") % 2 == 0, "and the code fences are paired"


# ------------------------------------------------- a self-test without headings


def test_a_self_test_without_question_headings_is_still_read():
    """Chapters 2 and 3 number nothing: they group their quizzes under
    `## Exercise 1: ...`, many blocks to a heading. Walking by heading found
    two questions where the page asks twenty-one, and matching the word
    "Question" found none at all - both chapters reported an empty self-test
    until 2.12.2026, and reported it as `questions: 0` rather than as a
    failure, so nothing pointed at it."""
    questions = parse_assessment(fixture("assessment-02-grouped.md"))
    assert [q.number for q in questions] == [1, 2, 3]
    assert [q.text for q in questions] == [
        "French Drama Corpus",
        "Polish Drama Corpus",
        "Polish Drama Corpus",
    ]
    assert [q.kind for q in questions] == ["multiple_choice", "multiple_choice", "many_choice"]


def test_a_grouped_question_carries_the_heading_it_sits_under():
    """On its own, "Polish Drama Corpus" is not a question. What turns it into
    one is the heading above it and the sentence under that, so both travel
    with it - and the cell's own machinery (the fence, `:tags:`, the import
    every cell repeats) does not."""
    questions = parse_assessment(fixture("assessment-02-grouped.md"))
    first, last = questions[0], questions[-1]
    assert first.note.startswith("Exercise 1: Imported and In-House Corpora - ")
    assert "built in-house" in first.note
    assert last.note.startswith("Exercise 2: Selection Criteria in Corpus Building - ")
    assert "primary selection criterion" in last.note
    for question in questions:
        assert "display_quiz" not in question.note
        assert ":tags:" not in question.note
        assert "```" not in question.note


def test_two_questions_with_the_same_text_stay_two():
    """The same corpus is asked about under both headings, and the answer
    differs: imported-or-in-house in exercise 1, selection criterion in
    exercise 2. Merging them by their text would drop a real question and
    answer the remaining one wrongly half the time."""
    questions = parse_assessment(fixture("assessment-02-grouped.md"))
    polish = [q for q in questions if q.text == "Polish Drama Corpus"]
    assert len(polish) == 2
    assert [a.text for a in polish[0].answers] == ["imported", "in-house", "mixed"]
    assert [a.text for a in polish[1].answers][0] == "language focus"
    assert polish[0].note != polish[1].note


def test_headings_still_win_where_the_page_has_them():
    """The fallback must not take over a page that numbers its questions: the
    API chapter mixes six multiple-choice questions with four hands-on
    exercises, and only the heading walk sees the exercises at all."""
    questions = parse_assessment(fixture("assessment-05.md"))
    assert [q.number for q in questions] == list(range(1, 11))
    assert sum(1 for q in questions if q.kind == "exercise") == 4


# --------------------------------------------- a self-test that runs two parts


def test_both_sequences_of_a_self_test_are_read():
    """The API chapter asks `## Question 1` to 7 and then sets `## Exercise 1`
    to 3 - hands-on tasks, numbered from one again. Walking only the first word
    lost all three of them: `start_assessment` reported seven questions on a
    page that sets ten things to do."""
    items = parse_assessment(fixture("assessment-05-two-parts.md"))
    assert [(q.part, q.number) for q in items] == [
        ("question", 1),
        ("question", 2),
        ("exercise", 1),
        ("exercise", 2),
    ]
    assert [q.label for q in items] == ["Question 1", "Question 2", "Exercise 1", "Exercise 2"]


def test_a_chunk_ends_at_the_next_heading_of_either_sequence():
    """Question 2 must not swallow Exercise 1. If the walk only knew about
    `## Question N`, the last question would run to the end of the page and
    arrive with two exercises inside it."""
    items = parse_assessment(fixture("assessment-05-two-parts.md"))
    second = next(q for q in items if q.part == "question" and q.number == 2)
    assert "Exercise 1" not in second.text
    assert "front-end URL" not in second.text
    first_exercise = next(q for q in items if q.part == "exercise" and q.number == 1)
    assert "Exercise 2" not in first_exercise.text
    assert "status code" in first_exercise.text, "the follow-up question belongs to the exercise"


def test_an_exercise_without_a_reference_solution_does_not_promise_one():
    """These three are "run this, then change it and see". The note used to say
    the reference solution is revealed on judging, which would have an agent
    announce something that then arrives empty."""
    items = parse_assessment(fixture("assessment-05-two-parts.md"))
    for exercise in (q for q in items if q.part == "exercise"):
        assert exercise.reference == ""
        assert "no reference solution" in exercise.note
    with_solution = parse_assessment(fixture("assessment-05.md"))
    solved = [q for q in with_solution if q.reference]
    assert solved, "the October page did carry reference solutions"
    assert "revealed on judging" in solved[0].note


# ------------------------------------------------- what the page keeps folded


LEAKS = (
    "correct_mapping",
    "display_quiz",
    "DragDropQuiz",
    "create_matching_quiz",
    "create_answer_box",
    "remove-input",
    "Example answer",
)


def test_a_question_never_carries_what_the_page_hides():
    """The property the whole interface exists for, tested for every shape and
    not only for multiple choice.

    It was broken and shipped: the drag-and-drop question of chapter 6 has no
    `q = [...]` literal, so it fell into the exercise branch, whose prompt was
    the whole section - including the cell with `correct_mapping`, the complete
    answer key. Chapter 4's free-text question arrived with its sample answer.
    Version 0.1.0 on the public endpoint did this from 29 October until it was
    found on 4 December 2026, and the test that was supposed to catch it only
    ever looked at questions with options."""
    for item in parse_assessment(fixture("assessment-06-hidden.md")):
        for leak in LEAKS:
            assert leak not in item.text, f"{item.label} leaks {leak!r}"
            assert leak not in item.note, f"{item.label}'s note leaks {leak!r}"


def test_what_is_hidden_is_kept_as_the_solution():
    """Removed from the question, not thrown away: a dropdown is the book's own
    answer and belongs in `judge_answer`. Both fence characters occur -
    `:::{dropdown}` in the API chapter, an `{admonition}` with
    `:class: tip dropdown` in the front-end chapter - and the titles vary, so
    the class is matched and not the title."""
    items = parse_assessment(fixture("assessment-06-hidden.md"))
    answer_box = next(q for q in items if q.number == 2 and q.part == "question")
    assert "Calderón Drama Corpus" in answer_box.reference
    assert "Example answer" in answer_box.reference, "the title says what kind of answer it is"
    assert "revealed on judging" in answer_box.note

    exercise = next(q for q in items if q.part == "exercise")
    assert "sort_values" in exercise.reference
    assert "Run it, then sort it" in exercise.text, "the task itself stays"


def test_a_visible_code_cell_stays_with_its_task():
    """Only cells the page does not render are removed. "Run this code and
    change it" is an exercise whose code is the exercise - stripping every cell
    would leave the person with nothing to run."""
    exercise = next(q for q in parse_assessment(fixture("assessment-06-hidden.md")) if q.part == "exercise")
    assert "import pandas" in exercise.text
    assert "plays.shape" in exercise.text


def test_the_question_that_remains_is_still_a_question():
    """Closing the leak must not empty the question. What the reader sees above
    the hidden cell is the question, and that is what has to arrive."""
    items = parse_assessment(fixture("assessment-06-hidden.md"))
    matching = next(q for q in items if q.number == 1 and q.part == "question")
    assert "Match each component of the DraCor system" in matching.text
    assert len(matching.text.split()) >= 8
