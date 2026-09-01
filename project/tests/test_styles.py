import zipfile

from lxml import etree

from latex2aurora.docx.styles import WordStyleResolver
from latex2aurora.pandoc.runner import PandocRunner

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS = {"w": W, "m": M}


def test_pandoc_default_font_size(tmp_path):
    docx = tmp_path / "x.docx"
    PandocRunner().to_docx("tests/fixtures/sample.md", docx)
    with zipfile.ZipFile(docx) as z:
        root = etree.fromstring(z.read("word/document.xml"))
        resolver = WordStyleResolver(z.read("word/styles.xml"))
        inline = root.xpath("//m:oMath[not(ancestor::m:oMathPara)]", namespaces=NS)[0]
        assert resolver.formula_size(inline) == 12.0
