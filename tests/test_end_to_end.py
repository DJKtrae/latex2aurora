import zipfile
from pathlib import Path

from lxml import etree

from latex2aurora import ConversionConfig, convert
from latex2aurora.aurora.ole import inspect_aurora_ole

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
O = "urn:schemas-microsoft-com:office:office"
NS = {"m": M, "o": O}


def test_end_to_end(tmp_path):
    output = tmp_path / "out.docx"
    report = tmp_path / "out.report.json"
    convert(
        "tests/fixtures/sample.md",
        output,
        config=ConversionConfig(cache_dir=tmp_path / "cache"),
        report_path=report,
    )
    assert output.exists() and report.exists()
    with zipfile.ZipFile(output) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert not root.xpath("//m:oMath | //m:oMathPara", namespaces=NS)
        ole_nodes = root.xpath("//o:OLEObject", namespaces=NS)
        assert len(ole_nodes) == 2
        assert all(n.get("ProgID") == "Equation.Ribbit" for n in ole_nodes)
        bin_names = sorted(n for n in z.namelist() if n.startswith("word/embeddings/auroraOle"))
        emf_names = sorted(n for n in z.namelist() if n.startswith("word/media/aurora_formula_"))
        assert len(bin_names) == 2
        assert len(emf_names) == 2
        infos = [inspect_aurora_ole(z.read(name)) for name in bin_names]
        assert infos[0].formula == "$x^2+y^2=z^2$"
        assert "\\frac{a+b}{c}" in infos[1].formula
        assert infos[0].font_size == 12


def test_tex_end_to_end(tmp_path):
    output = tmp_path / "tex.docx"
    report = tmp_path / "tex.report.json"
    convert(
        "tests/fixtures/sample.tex",
        output,
        config=ConversionConfig(cache_dir=tmp_path / "cache2"),
        report_path=report,
    )
    with zipfile.ZipFile(output) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert len(root.xpath("//o:OLEObject", namespaces=NS)) == 2
        bin_names = sorted(n for n in z.namelist() if n.startswith("word/embeddings/auroraOle"))
        infos = [inspect_aurora_ole(z.read(name)) for name in bin_names]
        # Pandoc expands the custom \RR macro before exposing the Math AST.
        assert "\\mathbb{R}" in infos[0].formula


def test_tex_with_unparsable_math_end_to_end(tmp_path):
    # Formulas whose LaTeX Pandoc's math reader rejects (old-style \rm,
    # \stackrel with \rm) fall back to literal $...$ text runs instead of OMML.
    # The patcher must still pair them 1:1 with the AST and replace them.
    output = tmp_path / "failing.docx"
    report = tmp_path / "failing.report.json"
    convert(
        "tests/fixtures/sample_failing_math.tex",
        output,
        config=ConversionConfig(cache_dir=tmp_path / "cache3"),
        report_path=report,
    )
    with zipfile.ZipFile(output) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert not root.xpath("//m:oMath | //m:oMathPara", namespaces=NS)
        ole_nodes = root.xpath("//o:OLEObject", namespaces=NS)
        assert len(ole_nodes) == 3
        bin_names = sorted(n for n in z.namelist() if n.startswith("word/embeddings/auroraOle"))
        infos = [inspect_aurora_ole(z.read(name)) for name in bin_names]
        # Source LaTeX is preserved verbatim from the AST even for formulas
        # Pandoc could not parse.
        assert any("\\rm CD" in info.formula for info in infos)
        assert any("\\stackrel" in info.formula for info in infos)
