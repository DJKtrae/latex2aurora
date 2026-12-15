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

def test_align_label_is_not_part_of_the_preview():
    for env in ("align", "align*"):
        latex = rf"\begin{{{env}}}x&=1\label{{eq:test}}\\y&=2\end{{{env}}}"
        node = {"t": "Math", "c": [{"t": "DisplayMath"}, latex]}
        assert collect_formulas(node)[0].latex == r"\begin{aligned}x&=1\\y&=2\end{aligned}"


def test_legacy_subfigure_preserves_caption_math_in_word_order(tmp_path):
    from zipfile import ZipFile
    from lxml import etree

    source = tmp_path / "example.tex"
    source.write_text(r"""
\begin{figure}
\subfigure[$x$]{\includegraphics[width=2cm]{missing_a.jpg}}
\subfigure[$y$]{\includegraphics{missing_b.jpg}}
\caption{Result $z$}
\end{figure}
""", encoding="utf-8")
    runner = PandocRunner()
    formulas = collect_formulas(runner.read_ast(source))
    out = runner.to_docx(source, tmp_path / "result.docx")
    with ZipFile(out) as doc:
        xml = doc.read("word/document.xml")
    assert xml.count(b"Image unavailable") == 2
    math = etree.fromstring(xml).findall(".//{*}oMath")
    assert ["".join(n.itertext()).strip() for n in math] == [f.latex for f in formulas] == ["z", "x", "y"]
