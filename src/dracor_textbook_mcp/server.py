"""MCP tools over the DraCor Textbook.

Author: Ingo Börner.

Why not just hand an agent the URL: the textbook is both the answer to a user's
question and the thing worth pointing them at. So retrieval is curated here -
what comes back, and in which order, is a decision rather than whatever a page
scrape yields.

The one rule that shapes the interface: **asking and judging are separate.**
A self-test whose questions arrive with `correct: true` beside them is not a
test, because the agent cannot help knowing the answer - it is in its context.
`get_question` therefore withholds the solution and `judge_answer` reveals it,
one question at a time. For the hands-on exercises this mirrors the book's own
design, where the reference solution sits in a dropdown.
"""

from __future__ import annotations

import os
import re
from typing import Any

from fastmcp import FastMCP

from .source import (
    DEFAULT_SITE,
    DEFAULT_SOURCE,
    Chapter,
    Fetcher,
    Question,
    TextbookError,
    anchor,
    figure_source_path,
    one_section,
    parse_assessment,
    parse_chapter_meta,
    is_glossary,
    parse_figures,
    parse_glossary,
    parse_toc,
    query_terms,
    rank_passages,
    sections,
    snippet,
    split_passages,
    term_forms,
    terms,
    to_prose,
)

SOURCE = os.environ.get("TEXTBOOK_SOURCE", DEFAULT_SOURCE)
SITE = os.environ.get("TEXTBOOK_SITE", DEFAULT_SITE).rstrip("/")

mcp = FastMCP(
    name="dracor-textbook",
    instructions=(
        "The DraCor Textbook: six chapters on programmable corpora, five of them with a self-test, "
        "and an appendix A on running the book as an interactive notebook. "
        "Use it for how-does-DraCor-work questions - what a programmable corpus is, how corpora are "
        "built, TEI encoding, the front-end, the API, the infrastructure - and link the reader to the "
        "chapter you used. Ask search_textbook in the words the person used; it ranks passages and "
        "reports which of your words the book never uses, so read `missing` before concluding that "
        "something is not covered. For \"what is X\" prefer glossary, which gives the authors' own "
        "definition and the chapter it stands in. The textbook is in English. "
        "It is teaching material written by named people, not a reference database: "
        "say which chapter an answer comes from, and mind a chapter marked draft. For the current "
        "state of a corpus or a play, this is the wrong source - ask the DraCor API instead. "
        "To run a self-test with somebody, call start_assessment, then get_question and judge_answer "
        "one question at a time; the solutions are deliberately not in get_question's answer."
    ),
)

_fetch = Fetcher(SOURCE)


# ------------------------------------------------------------------- helpers


def _chapters() -> list[Chapter]:
    return parse_toc(_fetch.text("_toc.yml"))


def _find(chapters: list[Chapter], wanted: str) -> Chapter:
    """A chapter by its designation, slug or a piece of its title.

    Forgiving on purpose: an agent that has just read a table of contents will
    say "05", "5", "api" or the full slug, and none of those is wrong. The
    appendix is designated "A", so the comparison is case-insensitive - "a"
    used to fall through to the title search, where it matched every chapter
    with an "a" in it and was refused as ambiguous.
    """
    text = str(wanted or "").strip().lower()
    if not text:
        raise TextbookError("name a chapter: a number like 05, a letter like A, a slug, or a word from the title")
    key = text.lstrip("0") or "0"
    for chapter in chapters:
        designation = chapter.number.lower()
        if (designation.lstrip("0") or "0") == key or chapter.slug.lower() == text:
            return chapter
    hits = [c for c in chapters if text in c.slug.lower() or text in c.title.lower()]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise TextbookError(
            f"{wanted!r} matches several chapters: " + ", ".join(f"{c.number} {c.title}" for c in hits)
        )
    raise TextbookError(
        f"no chapter {wanted!r}. There are: " + ", ".join(f"{c.number} {c.title}" for c in chapters)
    )


def _link(path: str) -> str:
    """A source path turned into the address a reader is sent to.

    `docs/chapters/05-x.md` becomes `<site>/chapters/05-x.html`, which is how
    Jupyter Book serves it - verified against the live site rather than assumed.
    `SITE` is configuration, and that paid off: the textbook moved off GitHub
    Pages onto textbook.dracor.org (Ingo, 2.12.2026) and only the default
    changed. The path layout there is the same build and was checked again -
    chapters, appendix and assessment pages all answer, and all 38 anchors of
    chapter 5 still match the rendered page.
    """
    page = re.sub(r"\.md$", ".html", path.lstrip("/"))
    return f"{SITE}/{page}"


EXERCISE_SECTION = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s*)?(?:Exercise|Aufgabe|Question|Frage|Self-Test|Self test|Assessment|Quiz)\b",
    re.I,
)


def _glossary() -> list[dict[str, Any]]:
    """Every defined term of the book, with the chapter that defines it.

    Five chapters carry a glossary and they overlap: "encoding", "LLM" and
    "Python" are defined in both chapter 2 and chapter 3, in the same words.
    Identical definitions are reported once, with every chapter that gives
    them, because "which chapter says this" is the question a reader has next.
    """
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for chapter in _chapters():
        prose = to_prose(_fetch.text(chapter.path))
        section = next((title for title, _ in split_passages(prose) if is_glossary(title)), "")
        for term, definition in parse_glossary(prose):
            key = (term.strip().lower(), definition)
            entry = seen.get(key)
            if entry:
                entry["chapters"].append(chapter.number)
                continue
            seen[key] = {
                "term": term,
                "definition": definition,
                "chapters": [chapter.number],
                "section": section,
                "link": (
                    f"{_link(chapter.path)}#{anchor(section)}"
                    if section and anchor(section)
                    else _link(chapter.path)
                ),
            }
    return list(seen.values())


def _questions(chapter: Chapter) -> list[Question]:
    if not chapter.assessment:
        raise TextbookError(f"chapter {chapter.number} has no self-test")
    return parse_assessment(_fetch.text(chapter.assessment))


def _one(chapter: Chapter, number: int, part: str = "question") -> Question:
    """One item of a self-test, by the number the page gives it.

    `part` picks the sequence, because a page may run two and number both from
    one: the API chapter's "Exercise 1" and its "Question 1" are different
    items with the same number.
    """
    wanted = str(part or "question").strip().lower().rstrip("s")
    if wanted not in ("question", "exercise"):
        raise TextbookError(f"part is 'question' or 'exercise', not {part!r}")
    items = _questions(chapter)
    for question in items:
        if question.number == int(number) and question.part == wanted:
            return question
    available = sorted(q.number for q in items if q.part == wanted)
    if not available:
        raise TextbookError(f"chapter {chapter.number}'s self-test has no {wanted}s")
    raise TextbookError(
        f"chapter {chapter.number}'s self-test has no {wanted} {number}; "
        f"it has {wanted} {available[0]} to {available[-1]}"
    )


# --------------------------------------------------------------------- tools


@mcp.tool
def textbook_contents() -> dict:
    """What the textbook contains, and in what state.

    The editorial order from the book's own table of contents, with each
    chapter's authors, version and review status, whether it is marked a draft,
    and whether it has a self-test. Start here.

    Status comes from two places that do not always agree and are reported
    separately: `review_status` is what the chapter's metadata block says, and
    `draft` is a warning in its body. A chapter can name a reviewer and still
    be a draft.
    """
    out = []
    for chapter in _chapters():
        meta = parse_chapter_meta(_fetch.text(chapter.path))
        out.append(
            {
                "chapter": chapter.number,
                "slug": chapter.slug,
                "title": chapter.title,
                "link": _link(chapter.path),
                "authors": list(meta.authors),
                "date": meta.date,
                "version": meta.version,
                "review_status": meta.review_status,
                "reviewer": meta.reviewer,
                "draft": meta.draft,
                "draft_note": meta.draft_note,
                "description": meta.description,
                "keywords": list(meta.keywords),
                "license": meta.license,
                "self_test": bool(chapter.assessment),
                "self_test_link": _link(chapter.assessment) if chapter.assessment else "",
            }
        )
    return {"textbook": "DraCor Textbook", "site": SITE, "chapters": out}


@mcp.tool
def chapter_sections(chapter: str) -> dict:
    """The headings of one chapter, each with the link that jumps straight to it.

    Use the section link, not the chapter link, when your answer is about one
    place in a chapter: it lands the reader on the paragraph instead of at the
    top of a long page.
    """
    found = _find(_chapters(), chapter)
    prose = to_prose(_fetch.text(found.path))
    page = _link(found.path)
    titles = sections(prose)
    return {
        "chapter": found.number,
        "title": found.title,
        "link": page,
        "sections": [
            {"title": title, "link": f"{page}#{anchor(title)}"} for title in titles if anchor(title)
        ],
    }


@mcp.tool
def read_chapter(chapter: str, section: str = "") -> dict:
    """One chapter, or one section of it, as readable Markdown.

    Jupyter Book directives are unwrapped and cell tags dropped, so what comes
    back is prose and code rather than markup. `section` takes a heading, exactly
    or as a fragment; without it you get the whole chapter, which can be long -
    `chapter_sections` first is usually the better move.

    Always quote the `link` when you use this in an answer. The text is teaching
    material by named authors, and a chapter marked draft may still change.
    """
    found = _find(_chapters(), chapter)
    raw = _fetch.text(found.path)
    meta = parse_chapter_meta(raw)
    prose = to_prose(raw)
    answer: dict[str, Any] = {
        "chapter": found.number,
        "title": found.title,
        "link": _link(found.path),
        "authors": list(meta.authors),
        "draft": meta.draft,
    }
    if section:
        part = one_section(prose, section)
        if part is None:
            raise TextbookError(
                f"chapter {found.number} has no section {section!r}. It has: " + ", ".join(sections(prose))
            )
        # The heading as the chapter writes it, so the fragment matches the page
        # rather than the words the caller happened to type.
        heading = next(
            (s for s in sections(prose) if s.strip().lower() == section.strip().lower()),
            next((s for s in sections(prose) if section.strip().lower() in s.strip().lower()), section),
        )
        answer["section"] = heading
        answer["link"] = f"{_link(found.path)}#{anchor(heading)}"
        answer["text"] = part
    else:
        answer["text"] = prose
    answer["characters"] = len(answer["text"])
    return answer


@mcp.tool
def search_textbook(query: str, limit: int = 8) -> dict:
    """Where in the textbook something is discussed, best passages first.

    Ask it the way a person asked you - several words, no quoting, no operators.
    Each word is searched for separately and the passages are ranked, so
    "how are plays encoded in TEI" finds the encoding chapter even though that
    sentence appears nowhere in the book.

    A hit is one section of one chapter, with its heading, a snippet and a link
    that jumps to that heading. Read it with `read_chapter(chapter, section)` -
    the `section` in the answer is exactly what that expects.

    **Read `missing` before you conclude anything.** It lists the words of the
    query that occur nowhere in the book. Few hits with nothing missing means
    the book is thin on the subject; a word in `missing` usually means it is
    called something else here - try the glossary in chapter 6, or
    `textbook_contents()`. An empty result is not evidence that the textbook
    has nothing to say, and must not be reported as if it were.

    The self-tests are deliberately not searched: their pages carry the
    questions and their solutions, and finding those here would hand over what
    `get_question` is careful to withhold.
    """
    needle = str(query or "").strip()
    if len(needle) < 3:
        raise TextbookError("give at least three characters to search for")
    wanted = query_terms(needle)
    if not wanted:
        raise TextbookError(f"nothing to search for in {needle!r}")

    passages: list[tuple[str, str, str]] = []
    where: list[Chapter] = []
    for chapter in _chapters():
        prose = to_prose(_fetch.text(chapter.path))
        for heading, body in split_passages(prose):
            # Exercise sections are skipped, as the self-test pages are: they
            # set tasks instead of explaining, some carry their solution in a
            # dropdown, and a question about EzDrama was answered with
            # "Exercise 3: Semi-Automatic Encoding with EzDrama" rather than
            # with the section that explains it (Ingo, 4.12.2026). Six such
            # sections exist, in chapters 2 and 3.
            if EXERCISE_SECTION.match(heading or ""):
                continue
            passages.append((chapter.number, heading, body))
            where.append(chapter)

    scored = rank_passages(passages, needle)
    found: set[str] = set()
    for _score, index, matched in scored:
        found.update(matched)

    top = scored[: max(1, int(limit))]
    hits = []
    for score, index, matched in top:
        number, heading, body = passages[index]
        chapter = where[index]
        hits.append(
            {
                "chapter": number,
                "title": chapter.title,
                "section": heading,
                "matched": matched,
                "score": round(score, 3),
                "snippet": snippet(body, matched),
                "link": (
                    f"{_link(chapter.path)}#{anchor(heading)}"
                    if heading and anchor(heading)
                    else _link(chapter.path)
                ),
            }
        )
    # The book's own definition beats a ranked paragraph for "what is X", so it
    # is offered next to the hits rather than buried among them.
    # Matched as sets of words, not as strings: "what is a co-occurrence
    # network" must find the entry "Co-occurrence network", and tokenising
    # splits the hyphen on one side only.
    asked = set(terms(needle)) | set(wanted)
    definitions = [
        entry
        for entry in _glossary()
        if any(
            (words := set(terms(form))) and words <= asked
            for form in term_forms(entry["term"])
        )
    ]
    reply: dict[str, Any] = {
        "query": needle,
        "searched_for": wanted,
        "missing": [word for word in wanted if word not in found],
        "count": len(hits),
        "more": max(0, len(scored) - len(top)),
        "hits": hits,
    }
    if definitions:
        reply["definitions"] = definitions
    return reply


@mcp.tool
def glossary(term: str = "") -> dict:
    """The terms the textbook defines itself, with the chapter that defines them.

    Without `term`, every entry - 74 of them across five chapters, which is a
    short read and a good way to learn what this book calls things. With a
    `term`, the entries whose name matches: the abbreviation or the words
    behind it ("API" or "Application Programming Interface"), with or without
    the grammatical "(to)", and a partial name as a fallback.

    Prefer this over `search_textbook` for "what is X" and "what does X mean".
    It is the authors' own wording, short enough to quote, and it comes with
    the link to the chapter that defines it. Where a term is defined in two
    chapters in the same words, both are named.
    """
    entries = _glossary()
    wanted = str(term or "").strip().lower()
    if not wanted:
        return {
            "count": len(entries),
            "terms": sorted(entry["term"] for entry in entries),
            "entries": sorted(entries, key=lambda entry: entry["term"].lower()),
        }
    exact = [entry for entry in entries if wanted in term_forms(entry["term"])]
    if exact:
        return {"term": term, "count": len(exact), "entries": exact, "match": "exact"}
    partial = [
        entry
        for entry in entries
        if any(wanted in form for form in term_forms(entry["term"]))
    ]
    if partial:
        return {"term": term, "count": len(partial), "entries": partial, "match": "partial"}
    raise TextbookError(
        f"no glossary entry for {term!r}. The textbook defines: "
        + ", ".join(sorted(entry["term"] for entry in entries))
    )


@mcp.tool
def start_assessment(chapter: str) -> dict:
    """Begin a self-test with somebody: how many questions, and of what kind.

    No question text and no answers here - this is the overview you use to tell
    the person what they are in for. Then `get_question` one at a time, and
    `judge_answer` after each of their answers.

    A page may run two sequences, and then both counts are reported: the API
    chapter asks seven multiple-choice questions and sets three hands-on
    exercises, numbered from one again. An exercise has nothing to tick: you
    show the prompt, let them write code, and `judge_answer` hands you the
    reference solution to compare against. Pass `part="exercise"` to
    `get_question` to reach them.
    """
    found = _find(_chapters(), chapter)
    items = _questions(found)
    exercises = [q for q in items if q.part == "exercise"]
    questions = [q for q in items if q.part == "question"]
    reply = {
        "chapter": found.number,
        "title": found.title,
        "link": _link(found.assessment or found.path),
        "questions": len(questions),
        "kinds": {kind: sum(1 for q in questions if q.kind == kind) for kind in sorted({q.kind for q in questions})},
        "how_to_run_it": (
            "Ask one question at a time with get_question, wait for the person's answer, then call "
            "judge_answer. Do not look for the solutions anywhere else: withholding them is what makes "
            "this a test rather than a reading. Nothing is graded and nothing is stored."
        ),
    }
    if exercises:
        # Said explicitly rather than folded into one number, so that an agent
        # names the same thing the person sees on the page.
        reply["exercises"] = len(exercises)
        reply["labels"] = [q.label for q in items if q.label]
        reply["how_to_run_it"] += (
            f" This self-test has two parts: {len(questions)} questions and {len(exercises)} hands-on "
            f"exercises, each numbered from one. Pass part='exercise' for the exercises; the page calls "
            f"them {', '.join(q.label for q in exercises)}."
        )
    return reply


@mcp.tool
def get_question(chapter: str, number: int, part: str = "question") -> dict:
    """One question of a self-test, **without its solution**.

    Multiple choice comes with its options, labelled A, B, C … and in the book's
    order. An exercise comes with its prompt and self-check.

    What is deliberately missing is which option is right and the feedback - you
    get those from `judge_answer` once the person has answered. Ask the question
    as it stands; do not reword it into a hint.

    `number` is the number the page prints, and `part` says which of its two
    sequences it belongs to - "question" by default, "exercise" for the
    hands-on tasks that a chapter may set after its questions. `start_assessment`
    says whether there are any.
    """
    found = _find(_chapters(), chapter)
    question = _one(found, number, part)
    answer: dict[str, Any] = {
        "chapter": found.number,
        "number": question.number,
        "part": question.part,
        "kind": question.kind,
        "question": question.text,
        "link": _link(found.assessment or found.path),
    }
    if question.label:
        # What to call it out loud, so that "question three" means the same to
        # the agent and to the person with the page open.
        answer["label"] = question.label
    # A grouped question is not self-contained - "Polish Drama Corpus" is a
    # label, and the heading it sits under is what asks something about it. So
    # the note travels with every kind of question, not only with an exercise.
    if question.note:
        answer["note"] = question.note
    if question.answers:
        answer["options"] = [
            {"label": chr(ord("A") + index), "text": option.text}
            for index, option in enumerate(question.answers)
        ]
        answer["expects"] = "one option label" if question.kind == "multiple_choice" else "one or more labels"
    else:
        answer["expects"] = "code, or a description of what they would write"
    return answer


@mcp.tool
def judge_answer(chapter: str, number: int, choice: str = "", part: str = "question") -> dict:
    """What the book says about the answer the person gave.

    For multiple choice, `choice` is the label they picked ("B", or "A,C" for
    several): you get whether it is right, the book's feedback on exactly that
    option, and the feedback on the correct one. For an exercise, leave `choice`
    empty and you get the reference solution and the output it produces.

    The feedback is the authors' wording and worth passing on nearly as it
    stands - it explains *why*, which is the part a person remembers. Do not
    turn it into a verdict on them: nothing here is graded.
    """
    found = _find(_chapters(), chapter)
    question = _one(found, number, part)
    base: dict[str, Any] = {
        "chapter": found.number,
        "number": question.number,
        "part": question.part,
        "kind": question.kind,
        "link": _link(found.assessment or found.path),
    }
    if question.label:
        base["label"] = question.label

    if not question.answers:
        if not question.reference:
            return {
                **base,
                "reference_solution": "",
                "reference_output": question.executed,
                "note": (
                    "This exercise has no reference solution in the book - it asks the person to run "
                    "something and see what happens. So there is nothing to compare against: talk about "
                    "what they observed, and send them to the chapter if it did not match."
                ),
            }
        return {
            **base,
            "reference_solution": question.reference,
            "reference_output": question.executed,
            "note": (
                "A reference, not the only right answer: different working code is fine. Compare the "
                "approach, and say what differs rather than marking it wrong."
            ),
        }

    labels = [chr(ord("A") + index) for index in range(len(question.answers))]
    picked = {part.strip().upper()[:1] for part in re.split(r"[,\s/]+", str(choice)) if part.strip()}
    unknown = picked - set(labels)
    if unknown:
        raise TextbookError(f"no option {', '.join(sorted(unknown))} here; this question has {', '.join(labels)}")
    if not picked:
        raise TextbookError("say which option they picked, for example 'B'")

    correct = {labels[index] for index, option in enumerate(question.answers) if option.correct}
    return {
        **base,
        "picked": sorted(picked),
        "correct": sorted(picked) == sorted(correct),
        "feedback_on_their_answer": [
            {"label": labels[index], "text": question.answers[index].feedback}
            for index in range(len(question.answers))
            if labels[index] in picked and question.answers[index].feedback
        ],
        "correct_options": sorted(correct),
        "why": [
            {"label": labels[index], "text": question.answers[index].feedback}
            for index in range(len(question.answers))
            if labels[index] in correct and question.answers[index].feedback
        ],
    }


@mcp.tool
def chapter_figures(chapter: str) -> dict:
    """The figures of a chapter, with what the authors wrote about them.

    Each one comes with the `alt` text describing what is in it, the caption
    explaining why it is there, and a direct URL to the image file.

    **Link it, do not describe it away.** Post the `url` with the caption and a
    sentence inviting the reader to look - "have a look at this figure" - and say
    which chapter it is from. A chat client shows a preview, so the link is the
    picture. The caption is the authors' wording and worth passing on; a figure
    posted without it is a riddle.
    """
    found = _find(_chapters(), chapter)
    raw = _fetch.text(found.path)
    out = []
    for figure in parse_figures(raw):
        out.append(
            {
                "name": figure.name,
                "alt": figure.alt,
                "caption": figure.caption,
                "url": f"{SOURCE}/{figure_source_path(found.path, figure.path)}",
            }
        )
    return {
        "chapter": found.number,
        "title": found.title,
        "link": _link(found.path),
        "figures": out,
        "count": len(out),
    }


@mcp.tool
def refresh() -> dict:
    """Read the textbook again, rather than from the last quarter of an hour."""
    return {"forgotten": _fetch.forget(), "source": SOURCE}


def main() -> None:
    transport = os.environ.get("TEXTBOOK_MCP_TRANSPORT", "stdio").lower()
    if transport in ("http", "streamable-http"):
        mcp.run(
            transport="http",
            host=os.environ.get("TEXTBOOK_MCP_HOST", "0.0.0.0"),
            port=int(os.environ.get("TEXTBOOK_MCP_PORT", "8080")),
        )
    else:
        mcp.run()


if __name__ == "__main__":
    main()
