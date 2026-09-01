from __future__ import annotations

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}


def _wval(node) -> str | None:
    return node.get(f"{{{W}}}val") if node is not None else None


class WordStyleResolver:
    def __init__(self, styles_xml: bytes, fallback_pt: float = 12.0) -> None:
        self.root = etree.fromstring(styles_xml)
        self.fallback_pt = float(fallback_pt)
        self.styles = {
            node.get(f"{{{W}}}styleId"): node
            for node in self.root.xpath("//w:style", namespaces=NS)
            if node.get(f"{{{W}}}styleId")
        }

    @staticmethod
    def _size_from_rpr(rpr) -> float | None:
        if rpr is None:
            return None
        sz = rpr.find(f"{{{W}}}sz")
        raw = _wval(sz)
        if raw is None:
            return None
        try:
            return float(raw) / 2.0
        except ValueError:
            return None

    def doc_default_size(self) -> float:
        rpr = self.root.find("w:docDefaults/w:rPrDefault/w:rPr", namespaces=NS)
        return self._size_from_rpr(rpr) or self.fallback_pt

    def style_size(self, style_id: str | None) -> float | None:
        seen: set[str] = set()
        current = style_id
        while current and current not in seen:
            seen.add(current)
            style = self.styles.get(current)
            if style is None:
                break
            size = self._size_from_rpr(style.find(f"{{{W}}}rPr"))
            if size is not None:
                return size
            based_on = style.find(f"{{{W}}}basedOn")
            current = _wval(based_on)
        return None

    def run_size(self, run) -> float | None:
        rpr = run.find(f"{{{W}}}rPr")
        direct = self._size_from_rpr(rpr)
        if direct is not None:
            return direct
        if rpr is not None:
            rstyle = rpr.find(f"{{{W}}}rStyle")
            size = self.style_size(_wval(rstyle))
            if size is not None:
                return size
        return None

    def paragraph_size(self, paragraph) -> float:
        ppr = paragraph.find(f"{{{W}}}pPr")
        if ppr is not None:
            pstyle = ppr.find(f"{{{W}}}pStyle")
            size = self.style_size(_wval(pstyle))
            if size is not None:
                return size
        return self.doc_default_size()

    def formula_size(self, formula_node) -> float:
        paragraph = formula_node
        while paragraph is not None and etree.QName(paragraph).localname != "p":
            paragraph = paragraph.getparent()
        if paragraph is None:
            return self.doc_default_size()

        # Prefer text runs adjacent to inline math; this respects local direct
        # formatting such as a 10pt phrase inside a 12pt paragraph.
        children = list(paragraph)
        try:
            idx = children.index(formula_node)
        except ValueError:
            # Display math is wrapped in m:oMathPara, but still a direct child in
            # normal Pandoc DOCX output.  Fall back to paragraph style otherwise.
            idx = -1
        if idx >= 0:
            for distance in range(1, len(children) + 1):
                for candidate_idx in (idx - distance, idx + distance):
                    if 0 <= candidate_idx < len(children):
                        candidate = children[candidate_idx]
                        if etree.QName(candidate).namespace == W and etree.QName(candidate).localname == "r":
                            size = self.run_size(candidate)
                            if size is not None:
                                return size
        return self.paragraph_size(paragraph)
