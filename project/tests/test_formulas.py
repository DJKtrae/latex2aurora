from latex2aurora.models import Formula
from latex2aurora.pandoc.formulas import collect_formulas
from latex2aurora.pandoc.runner import PandocRunner


def test_collect_formulas():
    ast = PandocRunner().read_ast("tests/fixtures/sample.md")
    formulas = collect_formulas(ast)
    assert [(f.kind, f.latex) for f in formulas] == [
        ("inline", "x^2+y^2=z^2"),
        ("display", r"\frac{a+b}{c}"),
    ]
    assert formulas[0].aurora_latex == "$x^2+y^2=z^2$"
    assert formulas[1].aurora_latex.startswith("\\[")
