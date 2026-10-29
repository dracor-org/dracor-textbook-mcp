# dracor-textbook-mcp — MCP server over the DraCor Textbook, served via HTTP
# (FastMCP streamable-http). Same shape as dracor-zenodo-mcp and orcid-lookup.
#
#   docker build -t dracor-textbook-mcp:dev .
#   docker run --rm -p 8301:8080 dracor-textbook-mcp:dev

FROM python:3.13-slim

LABEL org.opencontainers.image.title="dracor-textbook-mcp"
LABEL org.opencontainers.image.description="MCP server exposing the DraCor Textbook: contents, chapter status, section text, and self-tests"
LABEL org.opencontainers.image.authors="Ingo Börner <ingo.boerner@uni-potsdam.de>"
LABEL org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
RUN pip install --no-cache-dir '/app[mcp]' 'fastmcp==4.1.4'

# HTTP on 0.0.0.0:8080 inside the container. No token: the textbook repository
# is public and read over raw.githubusercontent.com.
#
# TEXTBOOK_SOURCE is where the content is read from, TEXTBOOK_SITE where a
# reader is sent. They are separate because the book is expected to move off
# GitHub Pages onto dracor.org - then only TEXTBOOK_SITE changes, and every
# link keeps its shape.
ENV TEXTBOOK_MCP_TRANSPORT=http \
    TEXTBOOK_MCP_HOST=0.0.0.0 \
    TEXTBOOK_MCP_PORT=8080 \
    TEXTBOOK_SOURCE=https://raw.githubusercontent.com/dracor-org/dracor-textbook/main/docs \
    TEXTBOOK_SITE=https://dracor-org.github.io/dracor-textbook

RUN chgrp -R 0 /app && \
    chmod -R g=u /app

EXPOSE 8080
USER 1001

CMD ["dracor-textbook-mcp"]
