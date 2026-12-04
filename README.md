# dracor-textbook-mcp

MCP server over the [DraCor Textbook](https://textbook.dracor.org/):
its contents and the state of each chapter, chapter and section text, the
figures, and the self-tests — run question by question, without giving the
answers away.

Source of the content: [`dracor-org/dracor-textbook`](https://github.com/dracor-org/dracor-textbook),
a Jupyter Book. No token: the repository is public.

## Why not just give an agent the URL

Because the textbook is two things at once — the answer to a user's question and
the thing worth pointing them at. Retrieval is therefore curated: an agent gets
the editorial order from the book's own table of contents, is told which chapters
are drafts, and gets a citable link with every answer.

And because a self-test only works if the answers are withheld. **Asking and
judging are separate calls.** `get_question` returns the question and its options
and nothing else; `judge_answer` returns whether the pick was right and the
authors' feedback. An agent that received `correct: true` alongside the question
could not help knowing the answer — it would be in its context — so it is not
sent. For the hands-on exercises this mirrors the book, where the reference
solution sits in a dropdown.

## Tools

| Tool | What it answers |
|---|---|
| `textbook_contents()` | the chapters in editorial order, with authors, version, review status, whether a chapter is a draft, and whether it has a self-test |
| `chapter_sections(chapter)` | the headings of one chapter, to pick before reading |
| `read_chapter(chapter, section?)` | the text, as readable Markdown — directives unwrapped, cell tags dropped |
| `search_textbook(query)` | where something is discussed: chapter, section, snippet, link |
| `chapter_figures(chapter)` | the figures, each with its `alt` text, caption and a URL to link |
| `start_assessment(chapter)` | how many questions and of what kind — **no questions, no answers** |
| `get_question(chapter, n)` | one question with its options — **without the solution** |
| `judge_answer(chapter, n, choice)` | right or wrong, the authors' feedback, and for an exercise the reference solution |
| `refresh()` | read the book again rather than from the last quarter of an hour |

A chapter is named however is convenient: `"05"`, `"5"`, `"api"`, or the slug.

## Two addresses, on purpose

| Variable | Default | What it is |
|---|---|---|
| `TEXTBOOK_SOURCE` | `https://raw.githubusercontent.com/dracor-org/dracor-textbook/main/docs` | where the content is **read** |
| `TEXTBOOK_SITE` | `https://textbook.dracor.org` | where a reader is **sent** |

They are separate because the textbook is expected to move off GitHub Pages onto
dracor.org. When it does, `TEXTBOOK_SITE` changes and nothing else: the mapping
from a source file to a page (`chapters/05-x.md` → `<site>/chapters/05-x.html`)
is derived, not written out. Verified against the live site rather than assumed.

Figures are **linked, never copied**. `chapter_figures` hands back the image URL
with the `alt` text and the authors' caption, and a chat client renders the
preview — so the link is the picture. They are published material, which makes
the link the honest form, and it leaves this server touching no filesystem at
all.

## Running it

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[mcp]'

.venv/bin/dracor-textbook-mcp                       # stdio, for a local client
TEXTBOOK_MCP_TRANSPORT=http .venv/bin/dracor-textbook-mcp   # HTTP on 0.0.0.0:8080
```

Docker, same pattern as `dracor-zenodo-mcp` and `orcid-lookup`:

```bash
docker build -t dracor-textbook-mcp:dev .
docker run --rm -p 8301:8080 dracor-textbook-mcp:dev
```

Or with Compose, which adds the hardening and a health check:

```bash
docker compose up -d --build        # http://localhost:8301/mcp
docker compose ps                   # should say (healthy)
docker compose down
```

The container is read-only and drops every capability; nothing is stored, so
there is no volume. It needs egress to `raw.githubusercontent.com:443` and
nothing else. To point it elsewhere, export the variable rather than editing
the file — `compose.yaml` passes `TEXTBOOK_SOURCE`, `TEXTBOOK_SITE`,
`TEXTBOOK_MCP_PORT` and `TZ` through from the shell and otherwise leaves the
image's own defaults alone:

```bash
TEXTBOOK_SITE=https://staging.example.org docker compose up -d
```

## Tests

```bash
PYTHONPATH=src .venv/bin/python -m pytest tests -q
```

Against fixtures taken from the real book, so no network is involved. Each test
says which mistake it would catch; all of them were made while writing the
parser:

- the quiz data is **Python**, not JSON (`"correct": False`) — a JSON parser
  returns nothing and says nothing
- a question contains a nested `[...]` for its answers, so a non-greedy pattern
  ends at the wrong bracket: six questions found out of ten
- a self-test mixes multiple choice with hands-on exercises — parsing only the
  quiz blocks silently shortens it by 40 %
- the admonition holding a reference solution is fenced **longer** than the
  code block inside it, so the closing fence has to be the one that opened
- `author:` in one chapter, `authors:` with two names in another
- a chapter can be flagged a draft *and* name a reviewer: two statements, not one

## What this is not

- **Not a source about the corpora.** For the current state of a corpus or a
  play, ask the DraCor API. The textbook teaches how it works; it does not know
  what is in it today.
- **Not a grader.** Nothing is scored and nothing is stored. The feedback is the
  authors' explanation of *why*, which is the part a reader remembers.
- **Not a search engine over the web.** It reads one repository, named in
  configuration.

## Author and licence

Ingo Börner (<ingo.boerner@uni-potsdam.de>), MIT.

The textbook itself is written by its chapter authors — `textbook_contents()`
names them per chapter — and licensed CC BY 4.0. Quote the chapter, not this
server.
