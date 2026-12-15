FROM python:3.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app \
    LATEX2AURORA_PROJECT_ROOT=/app \
    LATEX2AURORA_MICROTEX=/app/vendor/microtex/LaTeX \
    LATEX2AURORA_MCP_TRANSPORT=streamable-http \
    LATEX2AURORA_MCP_HOST=0.0.0.0 \
    LATEX2AURORA_MCP_PORT=8000 \
    LATEX2AURORA_MCP_ALLOWED_ROOTS=/data \
    LATEX2AURORA_TEX_PACKAGE_DIR=/data/tex-packages \
    LATEX2AURORA_MCP_ALLOW_PACKAGE_INSTALL=0

# texlive-fonts-extra is ~1.7 GB by itself. Disable it for a smaller image
# when the documents do not need extra fonts (e.g. dsfont).
ARG INSTALL_FONTS_EXTRA=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        pandoc \
        inkscape \
        xvfb \
        xauth \
        texlive-latex-base \
        texlive-latex-recommended \
        texlive-latex-extra \
        texlive-fonts-recommended \
        texlive-science \
        texlive-extra-utils \
        lmodern \
        fonts-dejavu-core \
        fontconfig \
        ca-certificates \
    && if [ "$INSTALL_FONTS_EXTRA" = "1" ]; then \
           apt-get install -y --no-install-recommends texlive-fonts-extra; \
       fi \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/*

# Inkscape in a slim container may need an X display even for CLI exports.
RUN printf '#!/bin/sh\nexec xvfb-run -a /usr/bin/inkscape "$@"\n' > /usr/local/bin/inkscape \
    && chmod +x /usr/local/bin/inkscape

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY vendor ./vendor
RUN pip install '.[mcp]'

RUN useradd --create-home --uid 1000 app \
    && chown -R app:app /app \
    && mkdir -p /data \
    && chown app:app /data

USER app
WORKDIR /data
EXPOSE 8000
CMD ["latex2aurora-mcp"]
