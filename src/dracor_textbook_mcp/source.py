"""Reading the DraCor Textbook: fetching, and making sense of what comes back.

The textbook is a Jupyter Book in `dracor-org/dracor-textbook`. Nothing here
knows about MCP - this module turns the repository into plain data, and
`server.py` decides what an agent may see of it.

Two addresses, deliberately separate:

* **source** is where the content is read from (raw GitHub today).
* **site** is where a reader is sent (GitHub Pages today, dracor.org later).

They are configuration, not constants, because the textbook is expected to move
off GitHub Pages. A move is then one environment variable, and every link an
agent has ever produced keeps the same shape.
"""

from __future__ import annotations

import ast
import re
import unicodedata
import time
from dataclasses import dataclass, field
from typing import Any

import requests
import yaml

DEFAULT_SOURCE = "https://raw.githubusercontent.com/dracor-org/dracor-textbook/main/docs"
DEFAULT_SITE = "https://textbook.dracor.org"

TIMEOUT = 20
CACHE_SECONDS = 900


class TextbookError(RuntimeError):
    """The textbook could not be read. Says which address failed."""


# --------------------------------------------------------------------- fetching


class Fetcher:
    """Raw files, cached for a while.

    A textbook changes when somebody commits, which is rarely, so a short cache
    keeps a walk through ten questions from becoming ten requests to GitHub.
    `forget()` is what the refresh tool calls.
    """

    def __init__(self, source: str = DEFAULT_SOURCE, cache_seconds: int = CACHE_SECONDS) -> None:
        self.source = source.rstrip("/")
        self.cache_seconds = cache_seconds
        self._cache: dict[str, tuple[float, str]] = {}

    def forget(self) -> int:
        count = len(self._cache)
        self._cache.clear()
        return count

    def text(self, path: str) -> str:
        path = path.lstrip("/")
        hit = self._cache.get(path)
        now = time.monotonic()
        if hit and now - hit[0] < self.cache_seconds:
            return hit[1]
        url = f"{self.source}/{path}"
        try:
            response = requests.get(url, timeout=TIMEOUT)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise TextbookError(f"could not read {url}: {type(exc).__name__}") from exc
        response.encoding = response.encoding or "utf-8"
        self._cache[path] = (now, response.text)
        return response.text


# ----------------------------------------------------------------------- model


@dataclass
class Chapter:
    number: str  # "05" from the file name, or "A" for an appendix - see parse_toc
    slug: str  # "05-api-working-with-dracor-programmatically"
    path: str  # "chapters/05-api-...md"
    title: str  # from the table of contents, which is the editorial title
    assessment: str | None = None  # path of the self-test, when there is one

    @property
    def page(self) -> str:
        return re.sub(r"\.md$", ".html", self.path)


@dataclass
class ChapterMeta:
    """What the chapter says about itself, from both of its two places.

    The front matter and the "Chapter metadata" admonition do not agree on
    everything and are not merged into one field here: the admonition carries a
    review status and a reviewer that the front matter does not have, and a
    chapter may additionally be flagged as a draft by a warning in its body.
    Reporting all three separately is the point - a single "status" would be an
    invention.
    """

    title: str = ""
    authors: tuple[str, ...] = ()
    date: str = ""
    description: str = ""
    keywords: tuple[str, ...] = ()
    license: str = ""
    version: str = ""
    review_status: str = ""
    reviewer: str = ""
    draft: bool = False
    draft_note: str = ""


@dataclass
class Answer:
    text: str
    correct: bool
    feedback: str = ""


@dataclass
class Question:
    number: int  # the number the page itself gives it, within its own sequence
    kind: str  # "multiple_choice", "many_choice", "numeric", "exercise"
    text: str
    answers: list[Answer] = field(default_factory=list)
    note: str = ""
    reference: str = ""  # an exercise's reference solution, revealed on judging
    executed: str = ""  # and what running it prints
    # Which of the page's two sequences this belongs to, and what the page
    # calls it. The API chapter numbers "Question 1" to "Question 7" and then
    # starts again at "Exercise 1", so a single running number would disagree
    # with the page a person is looking at: its "Exercise 1" would be the
    # agent's number 8 (Ingo, 4.12.2026).
    part: str = "question"  # "question" or "exercise"
    label: str = ""  # "Question 3", "Exercise 1", or "" where the page gives none


# ---------------------------------------------------------------------- parsing


APPENDIX_LETTER = re.compile(r"^\s*(?P<letter>[A-Z])\.\s")


def _designation(slug: str, title: str) -> str:
    """How the book itself refers to this chapter: "05", or "A" for an appendix.

    The number comes from the file name, which is what orders the book. An
    appendix has none there, but the editors still give it a designation, in
    the title: "A. Running the Textbook as an Interactive Notebook". Taking
    the letter from there is reading the book's own label, not inventing one.

    Without either, the designation is empty and the chapter can still be
    reached by slug or title. That was the only way to reach the appendix
    before (Ingo, 2.12.2026): every other tool wants a chapter and got "".
    """
    digits = re.match(r"(\d+)", slug)
    if digits:
        return digits.group(1)
    letter = APPENDIX_LETTER.match(title)
    return letter.group("letter") if letter else ""


def parse_toc(text: str) -> list[Chapter]:
    """The book's own order, from `_toc.yml`.

    Taken from the table of contents rather than from a directory listing,
    because the table of contents is where the editors say what belongs to the
    book and in which order, and it is what ties a self-test to its chapter.
    """
    try:
        data = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise TextbookError(f"the table of contents is not readable YAML: {exc}") from exc

    chapters: list[Chapter] = []
    for part in data.get("parts", []) or []:
        for entry in part.get("chapters", []) or []:
            file = str(entry.get("file", "")).strip()
            if not file:
                continue
            slug = file.rsplit("/", 1)[-1]
            assessment = None
            for section in entry.get("sections", []) or []:
                target = str(section.get("file", "")).strip()
                if target:
                    assessment = f"{target}.md"
                    break
            chapters.append(
                Chapter(
                    number=_designation(slug, str(entry.get("title", "") or "")),
                    slug=slug,
                    path=f"{file}.md",
                    title=str(entry.get("title", "") or slug),
                    assessment=assessment,
                )
            )
    if not chapters:
        raise TextbookError("the table of contents lists no chapters")
    return chapters


def split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """The YAML block at the top, and the rest."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    head = text[3:end]
    body = text[end + 4 :]
    try:
        data = yaml.safe_load(head) or {}
    except yaml.YAMLError:
        return {}, body
    return (data if isinstance(data, dict) else {}), body


def _people(value: Any) -> tuple[str, ...]:
    """Authors, however they were written.

    One chapter writes `author:`, another `authors:`, and several names come as
    one string separated by a semicolon. Guessing a single convention would
    silently drop a co-author, which is the one thing not to get wrong about a
    chapter somebody wrote.
    """
    if value is None:
        return ()
    if isinstance(value, (list, tuple)):
        items = [str(v) for v in value]
    else:
        items = re.split(r"\s*;\s*|\s+and\s+", str(value))
    return tuple(i.strip() for i in items if i.strip())


ADMONITION_FIELD = re.compile(r"\*\*(?P<label>[A-Za-z ]+?):?\*\*[ \t]*(?P<value>[^\n*]*)")


def parse_chapter_meta(text: str) -> ChapterMeta:
    front, body = split_front_matter(text)
    meta = ChapterMeta(
        title=str(front.get("title", "") or ""),
        authors=_people(front.get("authors", front.get("author"))),
        date=str(front.get("date", "") or ""),
        description=str(front.get("description", "") or ""),
        keywords=tuple(str(k) for k in (front.get("keywords") or []) if str(k).strip()),
        license=str(front.get("license", "") or ""),
    )

    block = re.search(r"\{admonition\}\s*Chapter metadata(?P<body>.*?)(?:\n```|\n````|\Z)", body, re.S)
    if block:
        for found in ADMONITION_FIELD.finditer(block.group("body")):
            label = found.group("label").strip().lower()
            value = found.group("value").strip()
            if label in ("author", "authors") and value:
                meta.authors = meta.authors or _people(value)
            elif label == "version":
                meta.version = value
            elif label in ("review status", "status"):
                meta.review_status = value
            elif label in ("reviewer", "reviewers"):
                meta.reviewer = value

    # A chapter can also be marked a draft by a warning in its body, which is
    # not the same statement as an empty review status: chapter 2 carries it
    # while naming a reviewer. Both are reported.
    warning = re.search(r"\{warning\}\s*(?P<body>.*?)(?:\n```|\n````|\Z)", body, re.S)
    if warning:
        note = " ".join(warning.group("body").split())
        if re.search(r"\bdraft\b", note, re.I):
            meta.draft = True
            meta.draft_note = note[:400]
    return meta


QUIZ_ASSIGNMENT = re.compile(r"^[ \t]*(?:q\w*|questions?)[ \t]*=[ \t]*(?=\[)", re.M)


def _balanced(text: str, start: int) -> str | None:
    """From the `[` at `start` to the bracket that closes it.

    Counted rather than matched with a regular expression, because the question
    list contains a nested one: `"answers": [...]`. A non-greedy pattern stops
    at the first `]`, which is the end of the answers and not of the question -
    a first attempt found zero questions in a file with ten. Quoted strings are
    skipped so a bracket inside an answer text cannot end the count either.
    """
    depth, index, quote = 0, start, ""
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\":
                index += 2
                continue
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
        index += 1
    return None


def parse_quiz_literals(text: str) -> list[dict[str, Any]]:
    """The question dictionaries out of the `jupyterquiz` cells.

    They are **Python** literals, not JSON: `"correct": False`. A JSON parser
    returns nothing at all here, and says nothing about it.
    """
    out: list[dict[str, Any]] = []
    for found in QUIZ_ASSIGNMENT.finditer(text):
        literal = _balanced(text, found.end())
        if not literal:
            continue
        try:
            value = ast.literal_eval(literal)
        except (ValueError, SyntaxError):
            continue
        if isinstance(value, dict):
            value = [value]
        for item in value if isinstance(value, list) else []:
            if isinstance(item, dict) and item.get("question"):
                out.append(item)
    return out


QUESTION_HEADING = re.compile(r"^#{2,3}[ \t]*(?:Question|Frage)[ \t]*(?P<number>\d+)[^\n]*$", re.M)
# The same, for either word. A self-test may run two sequences: the API
# chapter asks "Question 1" to "Question 7" and then sets "Exercise 1" to
# "Exercise 3", hands-on tasks with a reference solution. Walking only the
# first word lost all three of them (found by the textbook session, 4.12.2026).
ITEM_HEADING = re.compile(
    r"^#{2,3}[ \t]*(?P<word>Question|Frage|Exercise|Aufgabe)[ \t]*(?P<number>\d+)[^\n]*$", re.M
)
PARTS = {"question": "question", "frage": "question", "exercise": "exercise", "aufgabe": "exercise"}
EXERCISE = re.compile(r"(?P<label>Student exercise[^\n]*|Aufgabe[^\n]*):?\s*\n(?P<body>.*?)(?=\n`{3,4}\{admonition\}|\nExecuted reference|\Z)", re.S)
# The fence length is captured and back-referenced: in MyST the outer fence is
# longer than the one it contains, so a pattern that ends at any run of
# backticks ends at the ```python *inside* the admonition and returns nothing.
REFERENCE = re.compile(
    r"(?P<fence>`{3,})\{admonition\}[ \t]*Reference solution[^\n]*\n(?::[^\n]*\n)*(?P<body>.*?)\n(?P=fence)",
    re.S,
)
EXECUTED = re.compile(r"Executed reference output:?\s*\n(?P<body>.*?)(?=\n#{2,3}[ \t]|\Z)", re.S)


GROUP_HEADING = re.compile(r"^#{2,3}[ \t]+(?P<title>[^\n]+?)[ \t]*$", re.M)
CELL_FENCE = re.compile(r"^[ \t]*(?:`{3,}|~{3,})", re.M)


def _answers(raw: dict[str, Any]) -> list[Answer]:
    return [
        Answer(
            text=str(option.get("answer", "")).strip(),
            correct=bool(option.get("correct")),
            feedback=str(option.get("feedback", "")).strip(),
        )
        for option in raw.get("answers", []) or []
        if isinstance(option, dict)
    ]


def _group_note(text: str, position: int) -> str:
    """The heading a quiz block sits under, plus the instruction below it.

    Needed because a grouped question is not self-contained: the block asks
    "Polish Drama Corpus" and the heading above it says what to do with that -
    "Exercise 1: Imported and In-House Corpora", and under it "Determine if a
    corpus has been imported, built in-house, or follows a mixed approach".
    Handed over without that, the question cannot be answered.
    """
    heads = [match for match in GROUP_HEADING.finditer(text) if match.start() < position]
    if not heads:
        return ""
    head = heads[-1]
    # Only as far as the first code cell after the heading. Reading up to the
    # quiz block itself looked equivalent and was not: the second block of a
    # group has the whole first cell in front of it, so its note arrived with
    # another question's answers and a `display_quiz(...)` line in it.
    after = text[head.end() :]
    fence = CELL_FENCE.search(after)
    prose = []
    for line in (after[: fence.start()] if fence else after).splitlines():
        line = line.strip()
        if not line or line.startswith(":"):
            continue
        prose.append(line)
    title = head.group("title").strip()
    instruction = " ".join(prose).strip()
    return f"{title} - {instruction}" if instruction else title


def _quizzes_in_order(text: str) -> list[Question]:
    """Every quiz block of a page, numbered by the order it is asked in.

    For a self-test that has no `## Question N` headings at all. Chapters 2
    and 3 group many blocks under one heading - `## Exercise 1: Imported and
    In-House Corpora` holds one block per corpus - so walking by heading finds
    two questions where the page asks twenty-one, and matching the heading
    *word* finds none, because it reads "Exercise" and not "Question". Both
    chapters reported an empty self-test until this was noticed (2.12.2026);
    `start_assessment` said `questions: 0` rather than failing, so nothing
    pointed at it.

    Blocks whose text repeats are kept apart, not merged: the same corpus is
    asked about under two headings and the right answer differs. Four pairs in
    chapter 2 read identically and are four separate questions.
    """
    out: list[Question] = []
    for found in QUIZ_ASSIGNMENT.finditer(text):
        literal = _balanced(text, found.end())
        if not literal:
            continue
        try:
            value = ast.literal_eval(literal)
        except (ValueError, SyntaxError):
            continue
        if isinstance(value, dict):
            value = [value]
        note = _group_note(text, found.start())
        for item in value if isinstance(value, list) else []:
            if not (isinstance(item, dict) and item.get("question")):
                continue
            out.append(
                Question(
                    number=len(out) + 1,
                    kind=str(item.get("type", "multiple_choice")),
                    text=str(item["question"]).strip(),
                    answers=_answers(item),
                    note=note,
                )
            )
    return out


# What the page hides from the reader at the moment it asks. Two forms, both
# measured against the book rather than assumed (4.12.2026):
#
#   - a `{code-cell}` tagged `remove-input`: its source is not rendered. Every
#     quiz in the book is built in such a cell, and the cell carries the answer
#     key - `display_quiz` literals, `create_matching_quiz(correct_mapping=…)`,
#     `create_answer_box`. `remove-input` is the only tag used anywhere in the
#     self-tests, 56 times, so this is a reliable signal and not a guess.
#   - a dropdown: `:::{dropdown} Solution`, or an `{admonition}` whose
#     `:class:` contains `dropdown`. Titles vary - "Answer", "Possible
#     solution", "Example answer (for self-check)" - so the class is what is
#     matched, as the textbook session advised.
#
# Both must stay out of a question. `get_question` used to hand over the whole
# section, which meant the drag-and-drop question of chapter 6 arrived with its
# `correct_mapping` and the free-text question of chapter 4 with its sample
# answer. That breaks the one property this server is built on.
BLOCK_OPEN = re.compile(r"^(?P<fence>`{3,}|:{3,})\{(?P<name>[a-z-]+)\}(?P<arg>[^\n]*)$", re.M)
CLASS_LINE = re.compile(r"^[ \t]*:class:[^\n]*$", re.M)
TAGS_LINE = re.compile(r"^[ \t]*:tags:[^\n]*$", re.M)


def _blocks(text: str):
    """Walk the top-level directive blocks of a chunk, in order.

    Yields `(kind, opening, body, whole)` where kind is "hidden" for a cell the
    page does not render, "solution" for a dropdown, and "" for everything
    else. A block ends at a closing fence identical to its opening one, which
    is MyST's rule: a nested fence is shorter than the one around it.
    """
    position = 0
    while True:
        found = BLOCK_OPEN.search(text, position)
        if not found:
            if text[position:]:
                yield "", "", "", text[position:]
            return
        if found.start() > position:
            yield "", "", "", text[position : found.start()]
        fence = found.group("fence")
        close = re.compile(rf"^{re.escape(fence)}[ \t]*$", re.M)
        end = close.search(text, found.end())
        stop = end.end() if end else len(text)
        whole = text[found.start() : stop]
        body = text[found.end() : end.start()] if end else text[found.end() :]
        name = found.group("name")
        options = "\n".join(
            line for line in body.splitlines() if line.strip().startswith(":")
        )
        if name == "dropdown" or (CLASS_LINE.search(options) and "dropdown" in options):
            kind = "solution"
        elif name == "code-cell" and "remove-input" in options:
            kind = "hidden"
        else:
            kind = ""
        yield kind, found.group(0), body, whole
        position = stop


def strip_hidden(text: str) -> tuple[str, str]:
    """A chunk as the reader sees it, and what the page keeps folded away.

    The second value is the solution, to be revealed on judging and never
    before.
    """
    visible, solutions = [], []
    for kind, opening, body, whole in _blocks(text):
        if kind == "hidden":
            continue
        if kind == "solution":
            title = re.sub(r"^.*?\}", "", opening).strip()
            lines = [line for line in body.splitlines() if not line.strip().startswith(":")]
            text_of_it = "\n".join(lines).strip()
            solutions.append(f"{title}\n{text_of_it}".strip() if title else text_of_it)
            continue
        visible.append(whole)
    return "".join(visible).strip(), "\n\n".join(s for s in solutions if s).strip()


def parse_assessment(text: str) -> list[Question]:
    """Every question of one self-test, in the order the page asks them.

    Walked by heading rather than by quiz block, because a self-test mixes the
    two: in the API chapter, questions 1 to 6 are multiple choice and 7 to 10
    are hands-on exercises with a reference solution. Parsing only the quiz
    blocks found six of ten and said nothing about the rest.

    A page without any such heading is a different shape, not a broken one:
    `_quizzes_in_order` handles it. A page with a second sequence of
    `## Exercise N:` headings alongside them is read as two sequences, each
    numbered as the page numbers it.
    """
    if not QUESTION_HEADING.search(text):
        return _quizzes_in_order(text)
    # Both words, in the order the page runs them, so that a chunk ends at the
    # next heading of either sequence and not at the next of its own.
    marks = list(ITEM_HEADING.finditer(text))
    questions: list[Question] = []
    for index, mark in enumerate(marks):
        stop = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        chunk = text[mark.start() : stop]
        number = int(mark.group("number"))
        word = mark.group("word")
        part = PARTS[word.lower()]
        label = f"{word} {number}"

        quizzes = parse_quiz_literals(chunk)
        if quizzes:
            raw = quizzes[0]
            questions.append(
                Question(
                    number=number,
                    kind=str(raw.get("type", "multiple_choice")),
                    text=str(raw.get("question", "")).strip(),
                    answers=_answers(raw),
                    part=part,
                    label=label,
                )
            )
            continue

        # A hands-on exercise: the prompt and the self-check are what the page
        # shows, and the reference solution sits in a dropdown - hidden until
        # the reader asks for it. The split between `prompt` and `reference`
        # keeps that, one level down.
        # The section without what the page folds away, and that folded part
        # kept aside as the solution. Everything else here is a fallback for
        # the older conventions ("Student exercise:", "{admonition} Reference
        # solution", "Executed reference output"), which as of 4.12.2026 occur
        # nowhere in the book any more - kept so that a page still using them
        # would not break, not because anything relies on them.
        body = chunk[len(mark.group(0)) :]
        prompt, folded = strip_hidden(body)
        exercise = EXERCISE.search(chunk)
        reference = REFERENCE.search(chunk)
        executed = EXECUTED.search(chunk)
        if exercise:
            prompt = strip_hidden(exercise.group("body"))[0]
        solution = folded or (reference.group("body").strip() if reference else "")
        questions.append(
            Question(
                number=number,
                kind="exercise",
                text=prompt,
                # Only promise what the page has. The API chapter's three
                # exercises are "run this, then change it and see" and carry no
                # reference solution at all; saying one would be revealed on
                # judging would have an agent announce something that then
                # arrives empty.
                note=(
                    "hands-on: nothing to tick. The reference solution is revealed on judging."
                    if solution
                    else "hands-on: nothing to tick, and the page gives no reference solution - "
                    "discuss what they did instead of comparing it against one."
                ),
                reference=solution,
                executed=(executed.group("body").strip() if executed else ""),
                part=part,
                label=label,
            )
        )
    return questions


# ------------------------------------------------------------------- prose
# Jupyter Book markup is for a browser, not for reading aloud. What an agent
# needs is the prose and the code, without the directives around them.

DIRECTIVE_OPEN = re.compile(r"^\s*(?P<ticks>`{3,})\{(?P<name>[a-z-]+)\}(?P<arg>[^\n]*)$")
BARE_FENCE = re.compile(r"^\s*(?P<ticks>`{3,})\s*[a-zA-Z0-9]*\s*$")
ADMONITIONS = frozenset({"admonition", "note", "warning", "tip", "important", "seealso", "hint", "attention"})
CELL_TAG = re.compile(r"^\s*:(?:tags|class|label|name|align|width|figwidth):.*$", re.M)


def to_prose(text: str) -> str:
    """Readable Markdown: front matter gone, directives unwrapped, tags dropped.

    The fences have to stay balanced. An earlier version replaced a directive's
    **opening** fence with a quote line and left its **closing** one in place,
    so every fence after that point was out of step - and a scanner that skips
    code blocks then swallowed 17 real headings while keeping 18 Python comments
    as if they were headings. Hence the stack: what was unwrapped as prose has
    its closing fence dropped, what stayed a code block keeps it.
    """
    _, body = split_front_matter(text)
    body = CELL_TAG.sub("", body)
    out: list[str] = []
    stack: list[tuple[str, bool]] = []  # (fence, True if it stays a code fence)
    for line in body.splitlines():
        opened = DIRECTIVE_OPEN.match(line)
        if opened:
            fence = line.strip()[: len(line.strip()) - len(line.strip().lstrip("`"))]
            name = opened.group("name")
            arg = opened.group("arg").strip()
            if name in ("code-cell", "code-block"):
                out.append("```")
                stack.append((fence, True))
            else:
                label = arg or name.capitalize()
                out.append(f"> **{label}**" if name in ADMONITIONS else f"> **{name}** {arg}".rstrip())
                stack.append((fence, False))
            continue
        bare = BARE_FENCE.match(line)
        if bare and stack:
            fence = bare.group("ticks")
            top_fence, is_code = stack[-1]
            if fence[0] == top_fence[0] and len(fence) >= len(top_fence):
                stack.pop()
                if is_code:
                    out.append("```")
                continue
        out.append(line)
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip() + "\n"


SECTION = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<title>.+?)\s*$", re.M)
FENCE = re.compile(r"^\s*(?P<ticks>`{3,}|~{3,})")


def headings(prose: str) -> list[tuple[int, int, str]]:
    """Every real heading as (offset, level, title) - code blocks skipped.

    A `#` at the start of a line inside a fence is a Python comment, not a
    heading. Chapter 5 has 29 of them ("# Request JSON (the default)"), and
    counting them as headings produced 67 sections where the rendered page has
    38 - and with them 29 anchors that point at nothing. A link that looks right
    and does not jump is worse than no link.
    """
    out: list[tuple[int, int, str]] = []
    fence = ""
    offset = 0
    for line in prose.splitlines(keepends=True):
        stripped = line.rstrip("\n")
        opened = FENCE.match(stripped)
        if opened:
            ticks = opened.group("ticks")
            if not fence:
                fence = ticks
            elif ticks[0] == fence[0] and len(ticks) >= len(fence):
                fence = ""
            offset += len(line)
            continue
        if not fence:
            found = SECTION.match(stripped)
            if found:
                out.append((offset, len(found.group("hashes")), found.group("title").strip()))
        offset += len(line)
    return out


def sections(prose: str) -> list[str]:
    return [title for _, _, title in headings(prose)]


def one_section(prose: str, wanted: str) -> str | None:
    """One heading and everything under it, until a heading of the same level."""
    target = wanted.strip().lower()
    marks = headings(prose)
    found = [m for m in marks if m[2].lower() == target] or [m for m in marks if target in m[2].lower()]
    if not found:
        return None
    start = found[0]
    for offset, level, _ in marks:
        if offset > start[0] and level <= start[1]:
            return prose[start[0] : offset].strip() + "\n"
    return prose[start[0] :].strip() + "\n"

# ------------------------------------------------------------------ figures

FIGURE = re.compile(
    r"(?P<fence>`{3,})\{figure\}[ \t]*(?P<path>[^\n]+)\n"
    r"(?:---\n(?P<options>.*?)---\n)?"
    r"(?P<caption>.*?)\n(?P=fence)",
    re.S,
)


@dataclass
class Figure:
    path: str  # as written in the chapter: "../images/api/x.png"
    name: str  # "x.png"
    alt: str = ""
    caption: str = ""


def parse_figures(text: str) -> list[Figure]:
    """The figures of a chapter, with what the authors wrote about them.

    A `{figure}` carries an `alt` describing what is on the picture and a caption
    explaining why it is there. Both are worth more than the file name: a
    figure posted without them is a riddle.
    """
    out: list[Figure] = []
    for found in FIGURE.finditer(text):
        path = found.group("path").strip()
        options: dict[str, Any] = {}
        if found.group("options"):
            try:
                loaded = yaml.safe_load(found.group("options"))
                if isinstance(loaded, dict):
                    options = loaded
            except yaml.YAMLError:
                options = {}
        out.append(
            Figure(
                path=path,
                name=path.rsplit("/", 1)[-1],
                alt=str(options.get("alt", "") or "").strip(),
                caption=" ".join(str(found.group("caption") or "").split()),
            )
        )
    return out


def figure_source_path(chapter_path: str, figure_path: str) -> str:
    """Where a figure lives relative to the docs root.

    Chapters write `../images/api/x.png` because they sit in `chapters/`. The
    fetcher wants `images/api/x.png`.
    """
    parts = chapter_path.split("/")[:-1] + figure_path.split("/")
    stack: list[str] = []
    for part in parts:
        if part in ("", "."):
            continue
        if part == "..":
            if stack:
                stack.pop()
            continue
        stack.append(part)
    return "/".join(stack)

# ------------------------------------------------------------------- anchors

NUMBERING = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+")
INLINE_MARKUP = re.compile(r"[`*_\[\]()]")


def anchor(title: str) -> str:
    """The fragment Jupyter Book gives a heading, so a link can point at it.

    Derived, not guessed: checked against the rendered page of chapter 5, where
    it reproduces all 38 anchors and invents none. The rule that is easy to get
    wrong is the **numbering** - the headings read "4. Theoretical background"
    and "4.1 What is an API?", and the number is dropped from the fragment. A
    first attempt kept it and matched nothing.

    Punctuation goes (`What is an API?` -> `what-is-an-api`), so does inline
    markup, accents are folded, and runs of spaces or hyphens become one.
    """
    text = NUMBERING.sub("", str(title or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = INLINE_MARKUP.sub("", text).lower()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    return re.sub(r"[\s-]+", "-", text).strip("-")

