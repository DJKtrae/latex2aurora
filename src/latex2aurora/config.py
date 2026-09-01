from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ConversionConfig:
    pandoc: str = "pandoc"
    pdflatex: str = "pdflatex"
    pdfcrop: str = "pdfcrop"
    inkscape: str = "inkscape"
    reference_doc: Path | None = None
    preamble_file: Path | None = None
    cache_dir: Path | None = None
    visual_scale: float = 1.0
    fallback_font_size_pt: float = 12.0
