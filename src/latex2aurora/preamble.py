from __future__ import annotations

import re
from pathlib import Path

from .aurora.ole import DEFAULT_PREAMBLE

_DOCUMENTCLASS_RE = re.compile(
    r"\\documentclass(?:\[[^\]]*\])?\{[^}]+\}\s*", re.MULTILINE
)

# Class-specific glue that has no effect on math rendering and is undefined
# under the preview's standalone/article classes (e.g. elsarticle's \biboptions).
_JOURNAL_GLUE_RE = re.compile(
    r"^\s*\\(?:biboptions|bibliographystyle|journal)\b[^\n]*\n?", re.MULTILINE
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
    prefix = _JOURNAL_GLUE_RE.sub("", prefix)
    if not prefix:
        return DEFAULT_PREAMBLE
    return DEFAULT_PREAMBLE + "\r\n" + prefix.replace("\n", "\r\n") + "\r\n"


#: Preamble content that has no effect on math rendering and is safe to drop from
#: the compact copy embedded in Aurora OLE streams (which must stay below the
#: CFB 4096-byte mini-stream cutoff, with strings stored as UTF-16).
_DROP_LINE_RE = re.compile(
    r"^\s*\\(?:setlength|addtolength|newtheorem|pagestyle|thispagestyle|hypersetup)\b|"
    r"^\s*\\renewcommand\{\\the[a-zA-Z]+\}|"
    r"^\s*\\renewcommand\{\\baselinestretch\}",
    re.MULTILINE,
)

_USEPACKAGE_RE = re.compile(
    r"^\s*\\usepackage(?:\[(?P<opts>[^\]]*)\])?\{(?P<pkgs>[^}]+)\}", re.MULTILINE
)

#: Packages that can affect math rendering.  Non-math packages (bibliography,
#: tables, floats, hyperlinks, class glue) are omitted from the compact preamble.
_MATH_PACKAGES = frozenset(
    {
        "amsmath", "amssymb", "amsfonts", "amsthm", "amsbsy", "amscd", "amsgen",
        "amsopn", "amstext", "amsxtra", "mathtools", "bm", "bbm", "bbold",
        "dsfont", "mathrsfs", "latexsym", "stmaryrd", "mathabx", "mathdots",
        "mhchem", "physics", "cancel", "cases", "commath", "empheq", "esint",
        "eucal", "eufrak", "extarrows", "fixmath", "gensymb", "isomath", "nath",
        "nth", "relsize", "rsfs", "siunitx", "slashed", "tensor",
        "textgreek", "thmtools", "upgreek", "units", "xfrac", "yhmath", "trsym",
        "wasysym", "textcomp", "color", "xcolor", "graphicx", "xargs", "ulem",
    }
)


def compact_preamble(preamble: str) -> str:
    r"""Reduce a formula preamble to its math-relevant core.

    Drops comments, blank lines, page-geometry and theorem-numbering glue, and
    non-math \usepackage entries, while keeping math packages and custom macro
    definitions.  Used for the preamble embedded in the Aurora OLE property
    stream, where space is scarce (UTF-16 strings, 4096-byte CFB cutoff).
    """
    lines = []
    for raw in preamble.splitlines():
        line = re.sub(r"(?<!\\)%.*$", "", raw).strip()
        if not line:
            continue
        if _DROP_LINE_RE.match(line):
            continue
        match = _USEPACKAGE_RE.match(line)
        if match:
            pkgs = [
                name.strip()
                for name in match.group("pkgs").split(",")
                if name.strip() in _MATH_PACKAGES
            ]
            if not pkgs:
                continue
            opts = match.group("opts")
            option = f"[{opts}]" if opts else ""
            lines.append(f"\\usepackage{option}{{{','.join(pkgs)}}}")
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def resolve_preamble(input_path: str | Path, override_file: str | Path | None = None) -> str:
    if override_file is not None:
        return Path(override_file).read_text(encoding="utf-8", errors="replace")
    if Path(input_path).suffix.lower() == ".tex":
        return tex_document_preamble(input_path)
    return DEFAULT_PREAMBLE
