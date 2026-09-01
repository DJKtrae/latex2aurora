from __future__ import annotations

import re
from pathlib import Path

from .aurora.ole import DEFAULT_PREAMBLE

_DOCUMENTCLASS_RE = re.compile(
    r"\\documentclass(?:\[[^\]]*\])?\{[^}]+\}\s*", re.MULTILINE
)


def tex_document_preamble(path: str | Path) -> str:
    r"""Return a reusable formula preamble from a .tex document.

    This is intentionally a shallow extraction, not a LaTeX parser.  Everything
    before \begin{document} is kept except \documentclass, because previews use
    the standalone class.  It preserves user \usepackage / \newcommand entries.
    """
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    marker = "\\begin{document}"
    if marker not in text:
        return DEFAULT_PREAMBLE
    prefix = text.split(marker, 1)[0]
    prefix = _DOCUMENTCLASS_RE.sub("", prefix, count=1).strip()
    if not prefix:
        return DEFAULT_PREAMBLE
    return DEFAULT_PREAMBLE + "\r\n" + prefix.replace("\n", "\r\n") + "\r\n"


def resolve_preamble(input_path: str | Path, override_file: str | Path | None = None) -> str:
    if override_file is not None:
        return Path(override_file).read_text(encoding="utf-8", errors="replace")
    if Path(input_path).suffix.lower() == ".tex":
        return tex_document_preamble(input_path)
    return DEFAULT_PREAMBLE
