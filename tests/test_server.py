"""The property the whole interface is built on: asking does not reveal.

These call the tools with the fetcher pointed at the fixtures, so no network is
involved and the assertions are about the shape of what an agent receives.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dracor_textbook_mcp import server as srv
from dracor_textbook_mcp.source import TextbookError

FIXTURES = Path(__file__).parent / "fixtures"

NAMES = {
    "_toc.yml": "_toc.yml",
    "chapters/05-api-working-with-dracor-programmatically.md": "chapter-05.md",
    "chapters/02-corpus-building-in-dracor.md": "chapter-02.md",
    "assessment/05-api-working-with-dracor-assessment.md": "assessment-05.md",
    "assessment/02-corpus-building-in-dracor-assessment.md": "assessment-02-grouped.md",
    "assessment/06-infrastructure-assessment.md": "assessment-05-two-parts.md",
    "assessment/03-tei-encoding-assessment.md": "assessment-06-hidden.md",
}


class Local:
    """Stands in for the fetcher: the four files we keep as fixtures."""

    def text(self, path: str) -> str:
        path = path.lstrip("/")
        name = NAMES.get(path)
        if name is None:
            # Chapters we keep no fixture for get a stub, so that a tool which
            # reads the whole book (search) can be tested offline. Self-tests
            # get nothing: an unmapped assessment path must fail loudly rather
            # than quietly answer from somewhere else.
            if path.startswith(("chapters/", "appendix/")):
                return "# A chapter\n\n## 1. Overview\n\nNothing of interest here.\n"
            raise TextbookError(f"not a fixture: {path}")
        return (FIXTURES / name).read_text("utf-8")

    def forget(self) -> int:
        return 0


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(srv, "_fetch", Local())


def call(tool, **kwargs):
    return getattr(tool, "fn", tool)(**kwargs)


def test_asking_a_question_does_not_reveal_the_answer():
    """The reason the interface is split in two. If a question arrived with
    `correct` beside it, the agent could not help knowing the answer - it would
    be in its context - and the self-test would be theatre."""
    question = call(srv.get_question, chapter="05", number=1)
    blob = json.dumps(question, ensure_ascii=False).lower()

    assert "correct" not in blob
    assert "feedback" not in blob
    assert len(question["options"]) == 4
    assert [o["label"] for o in question["options"]] == ["A", "B", "C", "D"]
    assert question["question"].startswith("In the DraCor context")


def test_an_exercise_is_handed_over_without_its_solution():
    question = call(srv.get_question, chapter="05", number=7)
    assert question["kind"] == "exercise"
    assert "TODO" in question["question"]
    # The word appears in the note that explains the split; what must not be
    # there is the solution itself.
    handed_over = json.dumps(question)
    assert "requests.get(url" not in handed_over
    assert "Number of corpora" not in handed_over
    assert "reference_solution" not in handed_over

    judged = call(srv.judge_answer, chapter="05", number=7)
    assert "requests.get" in judged["reference_solution"]
    assert judged["reference_output"]
    assert "not the only right answer" in judged["note"]


def test_judging_says_what_the_authors_said():
    wrong = call(srv.judge_answer, chapter="05", number=1, choice="A")
    assert wrong["correct"] is False
    assert wrong["correct_options"] == ["B"]
    assert "Swagger UI documentation" in wrong["feedback_on_their_answer"][0]["text"]

    right = call(srv.judge_answer, chapter="05", number=1, choice="b")
    assert right["correct"] is True, "the label is read case-insensitively"
    assert right["why"], "and the reasoning comes along"


def test_an_option_that_does_not_exist_is_refused():
    with pytest.raises(TextbookError, match="no option Z"):
        call(srv.judge_answer, chapter="05", number=1, choice="Z")
    with pytest.raises(TextbookError):
        call(srv.judge_answer, chapter="05", number=1, choice="")


def test_a_chapter_is_found_by_number_slug_or_word():
    for wanted in ("05", "5", "api", "chapters/05-api-working-with-dracor-programmatically"[9:]):
        found = call(srv.chapter_sections, chapter=wanted)
        assert found["chapter"] == "05"
    with pytest.raises(TextbookError, match="no chapter"):
        call(srv.chapter_sections, chapter="42")


def test_every_answer_carries_the_link_to_cite():
    """The textbook is also the thing worth pointing a reader at, so no answer
    comes back without the address of what it came from."""
    for result in (
        call(srv.chapter_sections, chapter="05"),
        call(srv.read_chapter, chapter="05", section="What is an API?"),
        call(srv.start_assessment, chapter="05"),
        call(srv.get_question, chapter="05", number=1),
    ):
        assert result["link"].startswith("https://")
        assert ".html" in result["link"]

    # A section is cited at the section, not at the top of a long page.
    part = call(srv.read_chapter, chapter="05", section="What is an API?")
    assert part["link"].endswith(".html#what-is-an-api")
    assert part["section"] == "4.1. What Is an API?", "the heading as the chapter writes it"

    # And every heading comes with the link that jumps to it.
    listed = call(srv.chapter_sections, chapter="05")["sections"]
    assert len(listed) == 38
    assert all("#" in s["link"] for s in listed)


def test_the_site_address_is_configuration_not_a_constant(monkeypatch):
    """The textbook is expected to move off GitHub Pages onto dracor.org. Then
    one variable changes and every link keeps its shape."""
    monkeypatch.setattr(srv, "SITE", "https://dracor.org/textbook")
    link = call(srv.chapter_sections, chapter="05")["link"]
    assert link == "https://dracor.org/textbook/chapters/05-api-working-with-dracor-programmatically.html"


def test_reading_a_chapter_says_where_it_stands():
    """`draft` used to be reported here and is gone with the marker it read.
    What remains is the chapter's own review status, so an answer built on the
    text can say how settled it is."""
    assert call(srv.read_chapter, chapter="02")["review_status"] == "in progress"
    assert call(srv.read_chapter, chapter="05")["review_status"] == "Revised"
    for number in ("02", "05"):
        assert "draft" not in call(srv.read_chapter, chapter=number)
        assert "version" not in call(srv.textbook_contents)["chapters"][0]


def test_figures_come_with_their_caption_and_a_usable_url():
    figures = call(srv.chapter_figures, chapter="05")
    assert figures["count"] == 8
    one = next(i for i in figures["figures"] if i["name"] == "swaggerui-corpora-endpoint.png")
    assert one["alt"] and one["caption"]
    assert one["url"].endswith("/images/api/swaggerui-corpora-endpoint.png")


def test_the_appendix_can_be_asked_for_by_its_letter():
    """"A" is how the book designates it. Lower case too, because an agent
    types what it reads and reads "A." in a title: "a" used to fall through to
    the title search, match every chapter containing an "a", and be refused as
    ambiguous."""
    for wanted in ("A", "a"):
        found = srv._find(srv._chapters(), wanted)
        assert found.slug == "running-the-textbook-as-an-interactive-notebook"


def test_a_grouped_self_test_arrives_with_its_questions():
    """What `start_assessment` reports is what an agent believes. For chapters
    2 and 3 it reported zero questions on a page with twenty-one."""
    started = call(srv.start_assessment, chapter="02")
    assert started["questions"] == 3
    assert started["kinds"] == {"multiple_choice": 2, "many_choice": 1}
    asked = call(srv.get_question, chapter="02", number=3)
    assert "Exercise 2" in asked["note"]
    assert "correct" not in json.dumps(asked), "a question must not carry its answer"


def test_an_exercise_is_reached_by_the_number_the_page_prints():
    """Two sequences numbered from one each: "Exercise 1" and "Question 1" are
    different items with the same number. A single running number would have
    made the page's "Exercise 1" into the agent's number 3, so that the agent
    and the person with the page open would be naming different things."""
    started = call(srv.start_assessment, chapter="06")
    assert started["questions"] == 2
    assert started["exercises"] == 2
    assert started["labels"] == ["Question 1", "Question 2", "Exercise 1", "Exercise 2"]
    assert "part='exercise'" in started["how_to_run_it"]

    asked = call(srv.get_question, chapter="06", number=1, part="exercise")
    assert asked["label"] == "Exercise 1"
    assert asked["part"] == "exercise"
    assert "front-end URL" in asked["question"]

    same_number = call(srv.get_question, chapter="06", number=1)
    assert same_number["label"] == "Question 1"
    assert same_number["question"] != asked["question"]


def test_asking_for_a_part_that_is_not_there_says_what_is():
    """An empty self-test and a wrong number are different mistakes, and a
    plural or a capital is not a mistake at all."""
    with pytest.raises(TextbookError) as exc:
        call(srv.get_question, chapter="06", number=9, part="exercise")
    assert "exercise 1 to 2" in str(exc.value)

    with pytest.raises(TextbookError) as exc:
        call(srv.get_question, chapter="06", number=1, part="riddle")
    assert "'question' or 'exercise'" in str(exc.value)

    for spelling in ("Exercises", "EXERCISE", " exercise "):
        assert call(srv.get_question, chapter="06", number=1, part=spelling)["label"] == "Exercise 1"


def test_judging_an_exercise_without_a_solution_says_so():
    """Rather than returning an empty `reference_solution` and a note that
    implies there is one."""
    judged = call(srv.judge_answer, chapter="06", number=1, part="exercise")
    assert judged["reference_solution"] == ""
    assert "no reference solution" in judged["note"]
    assert "correct" not in judged, "there is nothing to be right about here"


def test_no_tool_hands_over_a_hidden_answer():
    """At the interface, not only in the parser: whatever an agent can call,
    the answer key must not come out of it before judging."""
    leaks = (
        "correct_mapping",
        "DragDropQuiz",
        "create_answer_box",
        "remove-input",
        "Example answer",
        "sort_values",
    )
    started = call(srv.start_assessment, chapter="03")
    assert started["questions"] == 2
    assert started["exercises"] == 1
    for part, count in (("question", started["questions"]), ("exercise", started["exercises"])):
        for number in range(1, count + 1):
            asked = json.dumps(call(srv.get_question, chapter="03", number=number, part=part))
            for leak in leaks:
                assert leak not in asked, f"{part} {number} leaks {leak!r}"

    # And on judging it does come out, which is the whole arrangement.
    judged = call(srv.judge_answer, chapter="03", number=1, part="exercise")
    assert "sort_values" in judged["reference_solution"]


def test_the_glossary_is_a_tool_of_its_own():
    """Preferred over search for "what is X": the authors' own wording, short
    enough to quote, with the link to the chapter that defines it."""
    exact = call(srv.glossary, term="corpus")
    assert exact["match"] == "exact"
    assert exact["entries"][0]["definition"].startswith("A corpus is a text collection")
    assert exact["entries"][0]["link"].endswith("#glossary-entries")

    partial = call(srv.glossary, term="encod")
    assert partial["match"] == "partial"

    everything = call(srv.glossary)
    assert everything["count"] == len(everything["entries"]) == len(everything["terms"])
    assert everything["terms"] == sorted(everything["terms"])

    with pytest.raises(TextbookError) as exc:
        call(srv.glossary, term="xanadu")
    assert "no glossary entry" in str(exc.value)
    assert "Corpus" in str(exc.value), "and it says what there is instead"


def test_a_search_offers_the_definition_next_to_the_passages():
    """Matched as sets of words: "what does HTR mean" has to find the entry
    even though the question is not the term."""
    found = call(srv.search_textbook, query="what does HTR mean")
    assert [entry["term"] for entry in found["definitions"]] == ["HTR"]


def test_exercise_sections_are_not_searched():
    """They set tasks instead of explaining, and some carry their solution in a
    dropdown. A question about EzDrama was answered with "Exercise 3:
    Semi-Automatic Encoding with EzDrama" rather than with the section that
    explains it."""
    found = call(srv.search_textbook, query="imported in-house corpora")
    sections = [hit["section"] for hit in found["hits"]]
    assert not any(section.startswith("Exercise") for section in sections), sections
    for hit in found["hits"]:
        assert "French Drama Corpus was imported" not in hit["snippet"], "nor their solutions"


def test_a_word_the_book_never_uses_is_named():
    """So that an agent does not read an empty result as "the textbook has
    nothing to say" and then answer from its own memory."""
    found = call(srv.search_textbook, query="corpus xanadu")
    assert found["missing"] == ["xanadu"]
    assert found["searched_for"] == ["corpus", "xanadu"]
    assert found["count"] >= 1, "the known word still finds its passages"
