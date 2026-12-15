from __future__ import annotations

import re
from collections.abc import Iterator

from ..models import Formula

#: Manual equation numbering embedded in the source (plain-TeX \eqno/\leqno,
#: amsmath \tag) is document glue, not part of the math expression.  Word owns
#: equation numbering, so strip it before rendering or embedding.
_EQUATION_NUMBER_RE = re.compile(
    r"\\(?:eqno|leqno)(?:\s*(?:\([^)]*\)|\{[^}]*\}|\\[A-Za-z]+))?"
    r"|\\tag\*?\{[^}]*\}|\\nonumber|\\notag"
)


def _strip_equation_numbers(latex: str) -> str:
    return _EQUATION_NUMBER_RE.sub("", latex).strip()


def _wrap_bm_group(latex: str) -> str:
    # `\bm\textbf{\textit{w}}` -> `\bm{\textbf{\textit{w}}}`, scanning the balanced
    # braces of the expanded font command so \bm gets a single grouped argument.
    out: list[str] = []
    i = 0
    n = len(latex)
    while i < n:
        if latex.startswith("\\bm\\", i):
            j = i + 4
            while j < n and latex[j].isalpha():
                j += 1
            if j < n and latex[j] == "{":
                depth = 0
                k = j
                while k < n:
                    if latex[k] == "{":
                        depth += 1
                    elif latex[k] == "}":
                        depth -= 1
                        if depth == 0:
                            k += 1
                            break
                    k += 1
                out.append("\\bm{" + latex[i + 3 : k] + "}")
                i = k
                continue
        out.append(latex[i])
        i += 1
    return "".join(out)


def _walk(value) -> Iterator[dict]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def collect_formulas(ast: dict) -> list[Formula]:
    formulas: list[Formula] = []
    for node in _walk(ast):
        if node.get("t") != "Math":
            continue
        content = node.get("c")
        if not isinstance(content, list) or len(content) != 2:
            raise ValueError(f"unexpected Pandoc Math node: {node!r}")
        math_type, latex = content
        tag = math_type.get("t") if isinstance(math_type, dict) else None
        if tag == "InlineMath":
            kind = "inline"
        elif tag == "DisplayMath":
            kind = "display"
        else:
            raise ValueError(f"unknown Pandoc math type: {tag!r}")
        cleaned = _wrap_bm_group(_strip_equation_numbers(str(latex)))
        # Pandoc 3.8 may retain the environment. Renderers add their own delimiters.
        if kind == "display":
            match = re.fullmatch(r"\\begin\{((?:equation|align)\*?)\}(.*?)\\end\{\1\}", cleaned, re.S)
            if match:
                cleaned = match.group(2).strip()
                if match.group(1).startswith("align"):
                    cleaned = r"\begin{aligned}" + cleaned + r"\end{aligned}"
            cleaned = re.sub(r"\\label\{[^{}]*\}", "", cleaned).strip()
        formulas.append(Formula(len(formulas) + 1, cleaned, kind))
    return formulas
