from __future__ import annotations

import copy
import re
import tempfile
import zipfile
from pathlib import Path

from lxml import etree

from ..aurora.ole import AURORA_PROGID, build_aurora_ole
from ..models import Formula, FormulaPatchRecord
from ..preamble import compact_preamble
from ..preview.microtex import MicroTexRenderer
from .styles import WordStyleResolver

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
V = "urn:schemas-microsoft-com:vml"
O = "urn:schemas-microsoft-com:office:office"
NS = {"w": W, "m": M, "r": R, "v": V, "o": O}

RAW_MATH_RE = re.compile(
    r"^(?:\$(?:.|\n)+\$|\\\((?:.|\n)+\\\)|\\\[(?:.|\n)+\\\])$",
    re.DOTALL,
)

OLE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/oleObject"
IMAGE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
OLE_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.oleObject"
EMF_CONTENT_TYPE = "image/x-emf"


def _ensure_content_type(xml: str, extension: str, content_type: str) -> str:
    if re.search(rf'<Default\s+Extension="{re.escape(extension)}"\b', xml):
        return xml
    return xml.replace(
        "</Types>", f'<Default Extension="{extension}" ContentType="{content_type}"/></Types>'
    )


def _next_object_serial(document_root) -> int:
    serials: list[int] = []
    for node in document_root.xpath("//o:OLEObject", namespaces=NS):
        object_id = node.get("ObjectID", "")
        match = re.search(r"(\d+)$", object_id)
        if match:
            serials.append(int(match.group(1)))
    return max(serials, default=1849679000) + 1


def _object_run(
    *,
    index: int,
    object_serial: int,
    ole_rid: str,
    image_rid: str,
    width_pt: float,
    height_pt: float,
    baseline_half_points: int,
    inline: bool,
):
    shape_id = f"_x0000_i{1200 + index}"
    dxa = max(1, round(width_pt * 20.0))
    dya = max(1, round(height_pt * 20.0))
    position = baseline_half_points if inline else 0
    xml = f'''<w:r xmlns:w="{W}" xmlns:r="{R}" xmlns:v="{V}" xmlns:o="{O}">
<w:rPr><w:position w:val="{position}"/></w:rPr>
<w:object w:dxaOrig="{dxa}" w:dyaOrig="{dya}">
<v:shapetype id="_x0000_t75" coordsize="21600,21600" o:spt="75" o:preferrelative="t" path="m@4@5l@4@11@9@11@9@5xe" filled="f" stroked="f">
<v:stroke joinstyle="miter"/><v:formulas><v:f eqn="if lineDrawn pixelLineWidth 0"/><v:f eqn="sum @0 1 0"/><v:f eqn="sum 0 0 @1"/><v:f eqn="prod @2 1 2"/><v:f eqn="prod @3 21600 pixelWidth"/><v:f eqn="prod @3 21600 pixelHeight"/><v:f eqn="sum @0 0 1"/><v:f eqn="prod @6 1 2"/><v:f eqn="prod @7 21600 pixelWidth"/><v:f eqn="sum @8 21600 0"/><v:f eqn="prod @7 21600 pixelHeight"/><v:f eqn="sum @10 21600 0"/></v:formulas>
<v:path o:extrusionok="f" gradientshapeok="t" o:connecttype="rect"/><o:lock v:ext="edit" aspectratio="t"/></v:shapetype>
<v:shape id="{shape_id}" type="#_x0000_t75" style="width:{width_pt:.3f}pt;height:{height_pt:.3f}pt" o:ole=""><v:imagedata r:id="{image_rid}" o:title=""/></v:shape>
<o:OLEObject Type="Embed" ProgID="{AURORA_PROGID}" ShapeID="{shape_id}" DrawAspect="Content" ObjectID="_{object_serial}" r:id="{ole_rid}"/>
</w:object></w:r>'''
    return etree.fromstring(xml.encode("utf-8"))


def _center_paragraph(paragraph) -> None:
    ppr = paragraph.find(f"{{{W}}}pPr")
    if ppr is None:
        ppr = etree.Element(f"{{{W}}}pPr")
        paragraph.insert(0, ppr)
    jc = ppr.find(f"{{{W}}}jc")
    if jc is None:
        jc = etree.SubElement(ppr, f"{{{W}}}jc")
    jc.set(f"{{{W}}}val", "center")


def _collect_math_slots(document_root) -> list:
    slots = document_root.xpath(
        "//m:oMath[not(ancestor::m:oMathPara)] | //m:oMathPara", namespaces=NS
    )
    for run in document_root.xpath("//w:r", namespaces=NS):
        text = "".join(run.xpath("./w:t/text()", namespaces=NS))
        if RAW_MATH_RE.match(text):
            slots.append(run)
    order = {id(node): index for index, node in enumerate(document_root.iter())}
    slots.sort(key=lambda node: order[id(node)])
    return slots


class DocxAuroraPatcher:
    def __init__(
        self,
        *,
        ole_template: bytes,
        renderer: MicroTexRenderer,
        fallback_font_size_pt: float = 12.0,
    ) -> None:
        self.ole_template = ole_template
        self.renderer = renderer
        self.fallback_font_size_pt = float(fallback_font_size_pt)

    def patch(
        self,
        input_docx: str | Path,
        output_docx: str | Path,
        formulas: list[Formula],
        *,
        preamble: str,
    ) -> list[FormulaPatchRecord]:
        input_docx = Path(input_docx)
        output_docx = Path(output_docx)
        with zipfile.ZipFile(input_docx, "r") as zin:
            parts = {info.filename: (copy.copy(info), zin.read(info.filename)) for info in zin.infolist()}

        document_root = etree.fromstring(parts["word/document.xml"][1])
        rels_root = etree.fromstring(parts["word/_rels/document.xml.rels"][1])
        styles_xml = parts["word/styles.xml"][1]
        resolver = WordStyleResolver(styles_xml, fallback_pt=self.fallback_font_size_pt)
        math_nodes = _collect_math_slots(document_root)
        if len(math_nodes) != len(formulas):
            raise ValueError(
                f"Pandoc AST/DOCX formula count mismatch: "
                f"AST={len(formulas)}, DOCX={len(math_nodes)}"
            )

        content_types_xml = parts["[Content_Types].xml"][1].decode("utf-8")
        content_types_xml = _ensure_content_type(content_types_xml, "bin", OLE_CONTENT_TYPE)
        content_types_xml = _ensure_content_type(content_types_xml, "emf", EMF_CONTENT_TYPE)
        parts["[Content_Types].xml"] = (
            parts["[Content_Types].xml"][0],
            content_types_xml.encode("utf-8"),
        )

        object_serial = _next_object_serial(document_root)
        records: list[FormulaPatchRecord] = []
        generated: list[tuple[str, bytes]] = []

        with tempfile.TemporaryDirectory(prefix="latex2aurora_patch_") as tmpdir:
            temp = Path(tmpdir)
            for formula, node in zip(formulas, math_nodes):
                font_size_pt = self.fallback_font_size_pt
                try:
                    font_size_pt = resolver.formula_size(node)
                    preview_name = f"aurora_formula_{formula.index:04d}.emf"
                    preview_path = temp / preview_name
                    preview = self.renderer.render(
                        formula.latex,
                        formula.kind,
                        font_size_pt,
                        preview_path,
                        preamble=preamble,
                    )
                    aurora_font_size = max(1, int(round(font_size_pt)))
                    ole_payload = build_aurora_ole(
                        self.ole_template,
                        formula.aurora_latex,
                        font_size=aurora_font_size,
                        preamble=compact_preamble(preamble),
                    )

                    ole_part = f"word/embeddings/auroraOle{formula.index:04d}.bin"
                    image_part = f"word/media/{preview_name}"
                    ole_rid = f"rIdAuroraOle{formula.index:04d}"
                    image_rid = f"rIdAuroraImg{formula.index:04d}"

                    rel_ns = etree.QName(rels_root).namespace
                    rel1 = etree.Element(f"{{{rel_ns}}}Relationship")
                    rel1.set("Id", ole_rid)
                    rel1.set("Type", OLE_REL_TYPE)
                    rel1.set("Target", ole_part.removeprefix("word/"))
                    rel2 = etree.Element(f"{{{rel_ns}}}Relationship")
                    rel2.set("Id", image_rid)
                    rel2.set("Type", IMAGE_REL_TYPE)
                    rel2.set("Target", image_part.removeprefix("word/"))

                    inline = formula.kind == "inline"
                    run = _object_run(
                        index=formula.index,
                        object_serial=object_serial,
                        ole_rid=ole_rid,
                        image_rid=image_rid,
                        width_pt=preview.width_pt,
                        height_pt=preview.height_pt,
                        baseline_half_points=preview.baseline_shift_half_points,
                        inline=inline,
                    )
                    image_bytes = preview_path.read_bytes()
                    parent = node.getparent()
                    if parent is None:
                        raise ValueError("math node has no parent")
                    if not inline:
                        paragraph = parent
                        while paragraph is not None and etree.QName(paragraph).localname != "p":
                            paragraph = paragraph.getparent()
                        if paragraph is not None:
                            _center_paragraph(paragraph)
                    parent.replace(node, run)
                    rels_root.append(rel1)
                    rels_root.append(rel2)
                    object_serial += 1

                    generated.append((ole_part, ole_payload))
                    generated.append((image_part, image_bytes))
                    records.append(
                        FormulaPatchRecord(
                            index=formula.index,
                            kind=formula.kind,
                            source_latex=formula.latex,
                            aurora_latex=formula.aurora_latex,
                            font_size_pt=font_size_pt,
                            width_pt=preview.width_pt,
                            height_pt=preview.height_pt,
                            depth_pt=preview.depth_pt,
                            baseline_shift_half_points=(preview.baseline_shift_half_points if inline else 0),
                            baseline_source=preview.baseline_source,
                            ole_part=ole_part,
                            preview_part=image_part,
                            formula_engine=preview.formula_engine,
                            preview_renderer=preview.preview_renderer,
                            preview_fallback=preview.preview_fallback,
                            preview_fallback_reason=preview.preview_fallback_reason,
                        )
                    )
                except Exception as exc:  # noqa: BLE001 - one bad formula must not abort the document
                    records.append(
                        FormulaPatchRecord(
                            index=formula.index,
                            kind=formula.kind,
                            source_latex=formula.latex,
                            aurora_latex=formula.aurora_latex,
                            font_size_pt=font_size_pt,
                            width_pt=0.0,
                            height_pt=0.0,
                            depth_pt=0.0,
                            baseline_shift_half_points=0,
                            baseline_source="failed",
                            ole_part="",
                            preview_part="",
                            success=False,
                            formula_engine="none",
                            preview_renderer="none",
                            preview_fallback=False,
                            preview_fallback_reason=(
                                str(exc).splitlines()[0] if str(exc) else type(exc).__name__
                            ),
                        )
                    )

        parts["word/document.xml"] = (
            parts["word/document.xml"][0],
            etree.tostring(document_root, xml_declaration=True, encoding="UTF-8", standalone=True),
        )
        parts["word/_rels/document.xml.rels"] = (
            parts["word/_rels/document.xml.rels"][0],
            etree.tostring(rels_root, xml_declaration=True, encoding="UTF-8", standalone=True),
        )

        output_docx.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_docx, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for name, (info, data) in parts.items():
                zout.writestr(info, data)
            for name, data in generated:
                zout.writestr(name, data)
        return records
