from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ConversionConfig:
    pandoc: str = "pandoc"
    preview_engine: str = "pdflatex"
    formula_format: str = "aurora"
    pdflatex: str = "pdflatex"
    pdfcrop: str = "pdfcrop"
    tlmgr: str = "tlmgr"
    install_missing_packages: bool = False
    microtex: str = "LaTeX"
    microtex_cwd: Path | None = None
    microtex_metrics: Path | None = None
    inkscape: str = "inkscape"
    reference_doc: Path | None = None
    preamble_file: Path | None = None
    macro_file: Path | None = None
    tex_package_dir: Path | None = None
    strict_packages: bool = False
    cache_dir: Path | None = None
    visual_scale: float = 1.0
    fallback_font_size_pt: float = 12.0
    fallback_depth_ratio: float = 0.20
    microtex_max_width_px: int = 4096
    preview_renderer: str = "native_emf"
    inkscape_fallback: bool = True
    external_tex_enabled: bool = False

    def __post_init__(self) -> None:
        engine = self.preview_engine.lower()
        if engine not in {"pdflatex", "microtex"}:
            raise ValueError(f"unsupported preview engine: {self.preview_engine}")
        object.__setattr__(self, "preview_engine", engine)

        formula_format = self.formula_format.lower()
        if formula_format not in {"aurora", "omml"}:
            raise ValueError(f"unsupported formula format: {self.formula_format}")
        object.__setattr__(self, "formula_format", formula_format)

        renderer = "native_emf" if self.preview_renderer == "native" else self.preview_renderer
        if renderer not in {"native_emf", "inkscape"}:
            raise ValueError(f"unsupported preview renderer: {self.preview_renderer}")
        object.__setattr__(self, "preview_renderer", renderer)
