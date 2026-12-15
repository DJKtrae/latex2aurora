import json
import zipfile
from importlib.resources import files

from lxml import etree

from latex2aurora import ConversionConfig, convert
from latex2aurora.aurora.ole import inspect_aurora_ole
from latex2aurora.docx.patcher import DocxAuroraPatcher, _collect_math_slots
from latex2aurora.pandoc.formulas import collect_formulas
from latex2aurora.pandoc.runner import PandocRunner
from latex2aurora.preview import MicroTexRenderer

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
O = "urn:schemas-microsoft-com:office:office"
NS = {"m": M, "o": O}


def test_collect_math_slots_includes_raw_tex_runs():
    root = etree.fromstring(
        f'''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="{M}">
            <w:body><w:p>
                <w:r><w:t>$x^2$</w:t></w:r>
                <m:oMath><m:r/></m:oMath>
                <w:r><w:t>\\[y\\]</w:t></w:r>
            </w:p></w:body>
        </w:document>'''.encode()
    )
    assert len(_collect_math_slots(root)) == 3


def _config(tmp_path, fake_microtex, fake_microtex_metrics, cache_name):
    return ConversionConfig(
        preview_engine="microtex",
        microtex=str(fake_microtex),
        microtex_cwd=fake_microtex.parent,
        microtex_metrics=fake_microtex_metrics,
        cache_dir=tmp_path / cache_name,
    )


def test_end_to_end(tmp_path, fake_microtex, fake_microtex_metrics):
    output = tmp_path / "out.docx"
    report = tmp_path / "out.report.json"
    convert(
        "tests/fixtures/sample.md",
        output,
        config=_config(tmp_path, fake_microtex, fake_microtex_metrics, "cache"),
        report_path=report,
    )
    assert output.exists() and report.exists()
    report_data = json.loads(report.read_text(encoding="utf-8"))
    assert report_data["preview_summary"] == {
        "native_emf": 2,
        "inkscape": 0,
        "inkscape_fallback": 0,
        "failed": 0,
    }
    assert all(
        formula["formula_engine"] == "microtex"
        and formula["preview_renderer"] == "native_emf"
        and formula["preview_fallback"] is False
        and formula["success"] is True
        for formula in report_data["formulas"]
    )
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


def test_tex_end_to_end(tmp_path, fake_microtex, fake_microtex_metrics):
    output = tmp_path / "tex.docx"
    report = tmp_path / "tex.report.json"
    convert(
        "tests/fixtures/sample.tex",
        output,
        config=_config(tmp_path, fake_microtex, fake_microtex_metrics, "cache2"),
        report_path=report,
    )
    with zipfile.ZipFile(output) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert len(root.xpath("//o:OLEObject", namespaces=NS)) == 2
        bin_names = sorted(n for n in z.namelist() if n.startswith("word/embeddings/auroraOle"))
        infos = [inspect_aurora_ole(z.read(name)) for name in bin_names]
        assert "\\mathbb{R}" in infos[0].formula


def test_omml_mode_keeps_word_native_math(tmp_path):
    output = tmp_path / "omml.docx"
    report = tmp_path / "omml.report.json"
    convert(
        "tests/fixtures/sample.md",
        output,
        config=ConversionConfig(formula_format="omml"),
        report_path=report,
    )
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["formula_format"] == "omml"
    assert data["formula_count"] == 2
    with zipfile.ZipFile(output) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert root.xpath("//m:oMath | //m:oMathPara", namespaces=NS)
        assert not root.xpath("//o:OLEObject", namespaces=NS)


def test_one_formula_failure_does_not_abort_the_document(
    tmp_path, fake_microtex, fake_microtex_metrics
):
    pandoc = PandocRunner()
    temp_docx = tmp_path / "pandoc.docx"
    pandoc.to_docx("tests/fixtures/sample.md", temp_docx)
    formulas = collect_formulas(pandoc.read_ast("tests/fixtures/sample.md"))
    template = files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()

    inner = MicroTexRenderer(
        microtex=str(fake_microtex),
        metrics_executable=str(fake_microtex_metrics),
    )

    class FlakyRenderer:
        def __init__(self) -> None:
            self.calls = 0

        def render(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 2:
                raise RuntimeError("synthetic render failure")
            return inner.render(*args, **kwargs)

    output = tmp_path / "out.docx"
    patcher = DocxAuroraPatcher(ole_template=template, renderer=FlakyRenderer())
    records = patcher.patch(temp_docx, output, formulas, preamble="")

    assert len(records) == 2
    assert records[0].success is True
    assert records[1].success is False
    assert records[1].preview_fallback_reason == "synthetic render failure"
    with zipfile.ZipFile(output) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        assert len(root.xpath("//o:OLEObject", namespaces=NS)) == 1
        assert root.xpath("//m:oMath | //m:oMathPara", namespaces=NS)
