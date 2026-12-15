from __future__ import annotations

import re
from pathlib import Path

from .aurora.ole import DEFAULT_PREAMBLE

_DOCUMENTCLASS_RE = re.compile(
    r"^[ \t]*\\documentclass(?:\[[^\]]*\])?\{[^}]+\}\s*", re.MULTILINE
)

#: Class-specific glue that has no effect on math rendering and is undefined
#: under the preview's standalone/article classes (e.g. elsarticle's
#: \biboptions).  It must not reach pdflatex or the preview fails.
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


_DROP_LINE_RE = re.compile(
    r"^\s*\\(?:biboptions|bibliographystyle|journal|setlength|addtolength|newtheorem|pagestyle|thispagestyle|hypersetup)\b|"
    r"^\s*\\renewcommand\{\\the[a-zA-Z]+\}|"
    r"^\s*\\renewcommand\{\\baselinestretch\}",
    re.MULTILINE,
)

_USEPACKAGE_RE = re.compile(
    r"^\s*\\usepackage(?:\[(?P<opts>[^\]]*)\])?\{(?P<pkgs>[^}]+)\}", re.MULTILINE
)

_MATH_PACKAGES = frozenset(
    {
        "amsmath", "amssymb", "amsfonts", "amsthm", "amsbsy", "amscd", "amsgen",
        "amsopn", "amstext", "amsxtra", "mathtools", "bm", "bbm", "bbold",
        "dsfont", "mathrsfs", "latexsym", "stmaryrd", "mathabx", "mathdots",
        "mhchem", "physics", "cancel", "cases", "commath", "empheq", "esint",
        "eucal", "eufrak", "extarrows", "fixmath", "gensymb", "isomath", "nath",
        "nth", "relsize", "rsfs", "siunitx", "slashed", "tensor", "textgreek",
        "thmtools", "upgreek", "units", "xfrac", "yhmath", "trsym", "wasysym",
        "textcomp", "color", "xcolor", "graphicx", "xargs", "ulem",
    }
)


def compact_preamble(preamble: str) -> str:
    """Keep only math-relevant preamble content for the compact OLE stream."""
    lines = []
    for raw in preamble.splitlines():
        line = re.sub(r"(?<!\\)%.*$", "", raw).strip()
        if not line or _DROP_LINE_RE.match(line):
            continue
        match = _USEPACKAGE_RE.match(line)
        if match:
            packages = [
                name.strip()
                for name in match.group("pkgs").split(",")
                if name.strip() in _MATH_PACKAGES
            ]
            if not packages:
                continue
            options = match.group("opts")
            option = f"[{options}]" if options else ""
            lines.append(f"\\usepackage{option}{{{','.join(packages)}}}")
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def resolve_preamble(
    input_path: str | Path,
    override_file: str | Path | None = None,
    macro_file: str | Path | None = None,
) -> str:
    if override_file is not None:
        base = Path(override_file).read_text(encoding="utf-8", errors="replace")
    elif Path(input_path).suffix.lower() == ".tex":
        base = tex_document_preamble(input_path)
    else:
        base = DEFAULT_PREAMBLE

    if macro_file is not None:
        extra = Path(macro_file).read_text(encoding="utf-8", errors="replace").strip()
        if extra:
            base = base.rstrip() + "\r\n" + extra + "\r\n"
    return base
