# dracor-textbook-mcp

This server **accompanies the [DraCor Textbook](https://textbook.dracor.org/)
and makes it available to large language models** over the Model Context
Protocol: the book's contents and the state of each chapter, chapter and
section text, the figures, full-text search, and the self-tests — run question
by question, without giving the answers away.

Source of the content: [`dracor-org/dracor-textbook`](https://github.com/dracor-org/dracor-textbook),
a Jupyter Book. No token: the repository is public.

## The textbook

> The DraCor Textbook is a curated, pedagogically structured Open Educational
> Resource (OER) for working with the programmable drama corpora of DraCor.
> This book covers corpus building, TEI encoding, the DraCor front-end, the
> DraCor API and the DraCor infrastructure.

**DOI:** [10.5281/zenodo.24711687](https://doi.org/10.5281/zenodo.24711687)
(concept DOI — always resolves to the latest version)

**Cite the book, not this server**, whenever you pass on something it says:

> Rojas Castro, Antonio; Börner, Ingo; Beine, Julia Jennifer; Skorinkin,
> Daniil; Trilcke, Peer; Fischer, Frank (eds.) 2026. *DraCor Textbook: An Open
> Educational Resource for Programmable Drama Corpora.* Version 1.0.0-rc.1.
> DraCor. <https://doi.org/10.5281/zenodo.24711687>

The six are the book's **editors**; each chapter has its own authors, and
`textbook_contents()` names them per chapter. The book is licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), except third-party
material marked otherwise. The current state is the **release candidate**
1.0.0-rc.1, archived on Zenodo; an EPUB is attached to each GitHub release.
Chapters carry a review status in their metadata, which this server passes
through as the authors wrote it.

## Why not just give an agent the URL

Because the textbook is two things at once — the answer to a user's question and
the thing worth pointing them at. Retrieval is therefore curated: an agent gets
the editorial order from the book's own table of contents, is told how far each
chapter has been reviewed, and gets a citable link with every answer.

And because a self-test only works if the answers are withheld. **Asking and
judging are separate calls.** `get_question` returns the question and its options
and nothing else; `judge_answer` returns whether the pick was right and the
authors' feedback. An agent that received `correct: true` alongside the question
could not help knowing the answer — it would be in its context — so it is not
sent. For the hands-on exercises this mirrors the book, where the reference
solution sits in a dropdown.

A self-test may run **two sequences**, and each is numbered from one as the page
numbers it: the API chapter asks `Question 1` to `Question 7` and then sets
`Exercise 1` to `Exercise 3`. `part` picks the sequence, so the number an agent
says out loud is the number the person sees on the page — the alternative, one
running count to ten, would have turned the page's "Exercise 1" into the
agent's number eight.

## Tools

| Tool | What it answers |
|---|---|
| `textbook_contents()` | the chapters in editorial order, with authors, review status and reviewers, and whether a chapter has a self-test |
| `chapter_sections(chapter)` | the headings of one chapter, to pick before reading |
| `read_chapter(chapter, section?)` | the text, as readable Markdown — directives unwrapped, cell tags dropped |
| `search_textbook(query)` | ranked full-text search: chapter, section, snippet, link, and which words the book never uses |
| `glossary(term?)` | the 74 terms the textbook defines itself, with the chapter that defines them |
| `chapter_figures(chapter)` | the figures, each with its `alt` text, caption and a URL to link |
| `start_assessment(chapter)` | how many questions and exercises, and of what kind — **no questions, no answers** |
| `get_question(chapter, n, part?)` | one question with its options — **without the solution** |
| `judge_answer(chapter, n, choice, part?)` | right or wrong, the authors' feedback, and for an exercise the reference solution |
| `refresh()` | read the book again rather than from the last quarter of an hour |

A chapter is named however is convenient: `"05"`, `"5"`, `"api"`, or the slug.

### How retrieval works

Search is ranked (BM25) over **sections**, not lines, in the standard library —
the whole book is some 200 kB, so there is nothing to index. Each word of the
query is searched for separately, a word in a heading counts for more than one
in passing, and the whole query as a phrase doubles a passage's score. The
answer's `section` is exactly what `read_chapter(chapter, section)` takes, so a
hit can be followed without guessing.

Two things are deliberately **not** searched: the self-test pages, and the
`Exercise` sections inside chapters. They set tasks rather than explain, and
some carry their solution in a dropdown — finding those here would hand over
what `get_question` is careful to withhold.

And an empty result says so explicitly. `missing` lists the words of the query
that occur nowhere in the book, because "no hits" read as "the book does not
cover this" is how a server built to prevent invention ends up inviting it.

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
- a chapter's review status is passed through unchanged, capitalisation included:
  whether "reviewed" and "revised" mean different things is the editors' call

## What this is not

- **Not a source about the corpora.** For the current state of a corpus or a
  play, ask the DraCor API. The textbook teaches how it works; it does not know
  what is in it today.
- **Not a grader.** Nothing is scored and nothing is stored. The feedback is the
  authors' explanation of *why*, which is the part a reader remembers.
- **Not a search engine over the web.** It reads one repository, named in
  configuration.

## Author and licence

Written by Ingo Börner (<ingo.boerner@uni-potsdam.de>). Copyright DraCor,
[MIT](LICENSE.md). `CITATION.cff` carries both citations: this server, and the
textbook it serves.

The licence covers **this software only**. Everything the server delivers —
chapter text, figures, self-test questions — belongs to the book and is CC BY
4.0. Quote the chapter, not this server; [`NOTICE.md`](NOTICE.md) says it in
full.

## Funding

This server accompanies the DraCor Textbook, which was developed in the
context of
[“DraCorOS. Fostering Open Science in Digital Humanities by connecting the
‘DraCor’ Ecosystem to EOSC”](https://oscars-project.eu/projects/dracoros-fostering-open-science-digital-humanities-connecting-dracor-ecosystem-eosc),
a project funded by [OSCARS](https://oscars-project.eu/).

We acknowledge the OSCARS project, which has received funding from the European
Commission’s Horizon Europe Research and Innovation programme under grant
agreement [Nº. 101129751](https://cordis.europa.eu/project/id/101129751).
