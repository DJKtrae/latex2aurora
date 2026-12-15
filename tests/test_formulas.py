from latex2aurora.models import Formula
from latex2aurora.pandoc.formulas import collect_formulas
from latex2aurora.pandoc.runner import PandocRunner


def test_display_equation_environment_is_unwrapped():
    for env in ("equation", "equation*"):
        latex = "\\begin{" + env + "}\n x^2\n\\end{" + env + "}"
        ast = {"t": "Math", "c": [{"t": "DisplayMath"}, latex]}
        assert collect_formulas(ast) == [Formula(1, "x^2", "display")]


def test_collect_formulas():
    ast = PandocRunner().read_ast("tests/fixtures/sample.md")
    formulas = collect_formulas(ast)
    assert [(f.kind, f.latex) for f in formulas] == [
        ("inline", "x^2+y^2=z^2"),
        ("display", r"\frac{a+b}{c}"),
    ]
    assert formulas[0].aurora_latex == "$x^2+y^2=z^2$"
    assert formulas[1].aurora_latex.startswith("\\[")


def test_collect_formulas_strips_equation_numbers_and_groups_bm():
    ast = {
        "meta": {},
        "blocks": [
            {
                "t": "Para",
                "c": [
                    {
                        "t": "Math",
                        "c": [
                            {"t": "DisplayMath"},
                            r"\bm\textbf{\textit{w}} = 1\eqno(2.3)\notag",
                        ],
                    }
                ],
            }
        ],
    }
    formulas = collect_formulas(ast)
    assert formulas[0].latex == r"\bm{\textbf{\textit{w}}} = 1"
