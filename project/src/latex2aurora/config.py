from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ConversionConfig:
    pandoc: str = "pandoc"
    microtex: str = "LaTeX"
    microtex_cwd: Path | None = None
    microtex_metrics: Path | None = None
    inkscape: str = "inkscape"
    reference_doc: Path | None = None
    preamble_file: Path | None = None
    cache_dir: Path | None = None
    visual_scale: float = 1.0
    fallback_font_size_pt: float = 12.0
    fallback_depth_ratio: float = 0.20
    microtex_max_width_px: int = 4096
