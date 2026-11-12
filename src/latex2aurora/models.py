from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

MathKind = Literal["inline", "display"]


@dataclass(frozen=True)
class Formula:
    index: int
    latex: str
    kind: MathKind

    @property
    def aurora_latex(self) -> str:
        body = self.latex.strip()
        if self.kind == "inline":
            return f"${body}$"
        return "\\[\n" + body + "\n\\]"


@dataclass(frozen=True)
class PreviewResult:
    path: Path
    width_pt: float
    height_pt: float
    depth_pt: float
    font_size_pt: float
    baseline_source: str = "unknown"
    formula_engine: str = "microtex"
    preview_renderer: str = "unknown"
    preview_fallback: bool = False
    preview_fallback_reason: str | None = None
    padding_pt: float = 0.0

    @property
    def baseline_shift_half_points(self) -> int:
        # Word's w:position is in half-points.  An inline object is naturally
        # bottom-aligned to the text baseline, while TeX math can extend below
        # its baseline by depth_pt.  The preview image also carries bottom
        # padding, so include it in the shift to keep the formula baseline on
        # the text baseline.
        return -max(0, round((self.depth_pt + self.padding_pt) * 2.0))


@dataclass(frozen=True)
class FormulaPatchRecord:
    index: int
    kind: MathKind
    source_latex: str
    aurora_latex: str
    font_size_pt: float
    width_pt: float
    height_pt: float
    depth_pt: float
    baseline_shift_half_points: int
    baseline_source: str
    ole_part: str
    preview_part: str
    success: bool = True
    formula_engine: str = "microtex"
    preview_renderer: str = "unknown"
    preview_fallback: bool = False
    preview_fallback_reason: str | None = None
