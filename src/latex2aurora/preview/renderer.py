from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from .inkscape_emf import InkscapeEmfConverter
from .native_emf import NativeEmfConverter, NativeEmfError


@dataclass(frozen=True)
class EmfRenderResult:
    width_pt: float
    height_pt: float
    renderer: str
    fallback: bool = False
    fallback_reason: str | None = None


class EmfRenderer:
    def __init__(
        self,
        *,
        renderer: str = "native_emf",
        inkscape: str = "inkscape",
        inkscape_fallback: bool = True,
    ) -> None:
        if renderer == "native":
            renderer = "native_emf"
        if renderer not in {"native_emf", "inkscape"}:
            raise ValueError(f"unsupported preview renderer: {renderer}")
        self.renderer = renderer
        self.inkscape = inkscape
        self.inkscape_fallback = bool(inkscape_fallback)
        self.native = NativeEmfConverter()
        self._inkscape: InkscapeEmfConverter | None = None

    def _inkscape_converter(self) -> InkscapeEmfConverter:
        if self._inkscape is None:
            self._inkscape = InkscapeEmfConverter(self.inkscape)
        return self._inkscape

    def convert(
        self,
        svg_path: str | Path,
        emf_path: str | Path,
        *,
        fallback_cache: tuple[Path, Path] | None = None,
    ) -> EmfRenderResult:
        if self.renderer == "inkscape":
            width_pt, height_pt = self._inkscape_converter().convert(svg_path, emf_path)
            return EmfRenderResult(width_pt, height_pt, "inkscape")
        try:
            width_pt, height_pt = self.native.convert(svg_path, emf_path)
            return EmfRenderResult(width_pt, height_pt, "native_emf")
        except NativeEmfError as exc:
            if not self.inkscape_fallback:
                raise
            cached = self._fallback_cache(fallback_cache, emf_path)
            if cached is not None:
                return EmfRenderResult(cached[0], cached[1], "inkscape", True, "native_emf_render_failed")
            try:
                width_pt, height_pt = self._inkscape_converter().convert(svg_path, emf_path)
            except Exception as fallback_exc:
                raise RuntimeError(
                    "Native EMF render failed and Inkscape fallback failed:\n"
                    f"native: {exc}\ninkscape: {fallback_exc}"
                ) from fallback_exc
            return EmfRenderResult(width_pt, height_pt, "inkscape", True, "native_emf_render_failed")

    @staticmethod
    def _fallback_cache(
        paths: tuple[Path, Path] | None,
        output_path: str | Path,
    ) -> tuple[float, float] | None:
        if paths is None:
            return None
        emf_path, json_path = paths
        if not emf_path.exists() or not json_path.exists():
            return None
        try:
            meta = json.loads(json_path.read_text(encoding="utf-8"))
            width_pt = float(meta["width_pt"])
            height_pt = float(meta["height_pt"])
            shutil.copy2(emf_path, output_path)
            return width_pt, height_pt
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None
