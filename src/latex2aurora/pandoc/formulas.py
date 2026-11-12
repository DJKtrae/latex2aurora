from __future__ import annotations

from collections.abc import Iterator

from ..models import Formula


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
        formulas.append(Formula(len(formulas) + 1, str(latex).strip(), kind))
    return formulas
