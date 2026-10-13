"""Read the DraCor Textbook through MCP tools.

`source` turns the Jupyter Book repository into data; `server` decides what an
agent may see of it. The split matters for the self-tests: the question goes out
without its solution, and the solution comes back only once somebody answered.
"""

from .source import (
    DEFAULT_SITE,
    DEFAULT_SOURCE,
    Answer,
    Chapter,
    ChapterMeta,
    Fetcher,
    Question,
    TextbookError,
    one_section,
    parse_assessment,
    parse_chapter_meta,
    parse_toc,
    sections,
    to_prose,
)

__all__ = [
    "Answer",
    "Chapter",
    "ChapterMeta",
    "DEFAULT_SITE",
    "DEFAULT_SOURCE",
    "Fetcher",
    "Question",
    "TextbookError",
    "one_section",
    "parse_assessment",
    "parse_chapter_meta",
    "parse_toc",
    "sections",
    "to_prose",
]
__version__ = "0.1.0"
__author__ = "Ingo Börner"
__license__ = "MIT"
