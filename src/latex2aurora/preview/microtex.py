from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..models import MathKind, PreviewResult
from ..pandoc.runner import require_executable
from .renderer import EmfRenderer


# Equation metadata is not part of the visual formula.  MicroTeX renders
# unsupported control sequences as red literal text, so strip the metadata and
# provide a small compatibility layer for macros that Aurora/bm.sty accepts but
# MicroTeX does not implement natively.
_LABEL_RE = re.compile(r"\\label\s*\{[^{}]*\}")
_NOTAG_RE = re.compile(r"\\(?:notag|nonumber)\b")
_EQNO_ARG_RE = re.compile(r"\\eqno\s*(?:\{[^{}]*\}|\([^)]*\)|[0-9.]+)")
_EQNO_RE = re.compile(r"\\eqno\b")
_TAG_RE = re.compile(r"\\tag\*?\s*\{[^{}]*\}")
_BM_USE_RE = re.compile(r"\\bm(?![A-Za-z])")
_BM_DEF_RE = re.compile(r"\\(?:newcommand|renewcommand)\s*\{\s*\\bm\s*\}")
_BM_PRELUDE = r"\newcommand{\bm}[1]{\boldsymbol{#1}}"


def _microtex_normalize(latex: str) -> str:
    body = _LABEL_RE.sub("", latex)
    body = _NOTAG_RE.sub("", body)
    body = _EQNO_ARG_RE.sub("", body)
    body = _EQNO_RE.sub("", body)
    body = _TAG_RE.sub("", body)
    return body.strip()


def _microtex_fragment(latex: str, kind: MathKind) -> str:
    """Force the math style explicitly because the MicroTeX CLI has no inline/display switch."""
    body = _microtex_normalize(latex)
    prelude = ""
    if _BM_USE_RE.search(body) and not _BM_DEF_RE.search(body):
        prelude = _BM_PRELUDE
    if kind == "inline":
        return prelude + r"\textstyle{" + body + "}"
    return prelude + r"\displaystyle{" + body + "}"


class MicroTexRenderer:
    """Render MicroTeX SVG previews as EMF.

    The official Linux MicroTeX headless executable produces SVG and accepts
    ``-textsize=<pt>``.  If a sibling/helper ``microtex_metrics`` executable is
    available, it is used to obtain exact TeXRender depth/baseline metrics.
    Otherwise an explicit, configurable depth ratio is used for inline formulas.
    """

    def __init__(
        self,
        *,
        microtex: str = "LaTeX",
        inkscape: str = "inkscape",
        preview_renderer: str = "native_emf",
        inkscape_fallback: bool = True,
        microtex_cwd: str | Path | None = None,
        metrics_executable: str | Path | None = None,
        cache_dir: str | Path | None = None,
        visual_scale: float = 1.0,
        fallback_depth_ratio: float = 0.20,
        max_width_px: int = 4096,
    ) -> None:
        self.microtex = require_executable(microtex)
        self.converter = EmfRenderer(
            renderer=preview_renderer,
            inkscape=inkscape,
            inkscape_fallback=inkscape_fallback,
        )
        self.preview_renderer = self.converter.renderer
        self.microtex_cwd = Path(microtex_cwd) if microtex_cwd is not None else Path(self.microtex).parent
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.visual_scale = float(visual_scale)
        self.fallback_depth_ratio = float(fallback_depth_ratio)
        self.max_width_px = int(max_width_px)
        if self.visual_scale <= 0:
            raise ValueError("visual_scale must be > 0")
        if not 0 <= self.fallback_depth_ratio <= 1:
            raise ValueError("fallback_depth_ratio must be between 0 and 1")
        if self.max_width_px <= 0:
            raise ValueError("max_width_px must be > 0")
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        if metrics_executable is not None:
            self.metrics_executable = require_executable(str(metrics_executable))
        else:
            sibling = Path(self.microtex).with_name("microtex_metrics")
            self.metrics_executable = str(sibling) if sibling.is_file() and sibling.stat().st_mode & 0o111 else None

    def _cache_key(self, latex: str, kind: MathKind, font_size_pt: float, renderer: str) -> str:
        payload = json.dumps(
            {
                "version": 6,
                "renderer": renderer,
                "latex": latex,
                "kind": kind,
                "font_size_pt": round(font_size_pt, 4),
                "visual_scale": self.visual_scale,
                "fallback_depth_ratio": self.fallback_depth_ratio,
                "max_width_px": self.max_width_px,
                "exact_metrics": bool(self.metrics_executable),
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _cache_paths(self, key: str) -> tuple[Path, Path] | None:
        if self.cache_dir is None:
            return None
        return self.cache_dir / f"{key}.emf", self.cache_dir / f"{key}.json"

    def _load_cache(self, key: str, output_path: Path) -> PreviewResult | None:
        paths = self._cache_paths(key)
        if paths is None or not paths[0].exists() or not paths[1].exists():
            return None
        try:
            meta = json.loads(paths[1].read_text(encoding="utf-8"))
            shutil.copy2(paths[0], output_path)
            return PreviewResult(
                path=output_path,
                width_pt=float(meta["width_pt"]),
                height_pt=float(meta["height_pt"]),
                depth_pt=float(meta["depth_pt"]),
                font_size_pt=float(meta["font_size_pt"]),
                baseline_source=str(meta.get("baseline_source", "unknown")),
                formula_engine=str(meta.get("formula_engine", "microtex")),
                preview_renderer=str(meta.get("preview_renderer", self.preview_renderer)),
                preview_fallback=bool(meta.get("preview_fallback", False)),
                preview_fallback_reason=meta.get("preview_fallback_reason"),
                padding_pt=float(meta.get("padding_pt", 0.0)),
            )
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None

    def _store_cache(self, key: str, result: PreviewResult) -> None:
        paths = self._cache_paths(key)
        if paths is None:
            return
        shutil.copy2(result.path, paths[0])
        paths[1].write_text(
            json.dumps(
                {
                    "width_pt": result.width_pt,
                    "height_pt": result.height_pt,
                    "depth_pt": result.depth_pt,
                    "font_size_pt": result.font_size_pt,
                    "baseline_source": result.baseline_source,
                    "formula_engine": result.formula_engine,
                    "preview_renderer": result.preview_renderer,
                    "preview_fallback": result.preview_fallback,
                    "preview_fallback_reason": result.preview_fallback_reason,
                    "padding_pt": result.padding_pt,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _metrics(self, fragment: str, kind: MathKind, effective_size: float) -> tuple[float, float, str]:
        """Return (depth_pt, baseline_pt, source)."""
        if self.metrics_executable:
            cmd = [
                self.metrics_executable,
                "--input",
                fragment,
                "--textsize",
                f"{effective_size:.4f}",
                "--style",
                kind,
            ]
            res_dir = self.microtex_cwd / "res"
            if res_dir.is_dir():
                cmd += ["--resources", str(res_dir)]
            result = subprocess.run(
                cmd,
                cwd=self.microtex_cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if result.returncode != 0:
                raise RuntimeError("microtex_metrics failed:\n" + result.stdout[-6000:])
            try:
                data = json.loads(result.stdout.strip().splitlines()[-1])
                return max(0.0, float(data["depth_pt"])), max(0.0, float(data["baseline_pt"])), "microtex"
            except (KeyError, ValueError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"invalid microtex_metrics output: {result.stdout!r}") from exc

        if kind == "display":
            return 0.0, effective_size, "display"
        depth = effective_size * self.fallback_depth_ratio
        return depth, max(0.0, effective_size - depth), "ratio-fallback"

    def render(
        self,
        latex: str,
        kind: MathKind,
        font_size_pt: float,
        output_path: str | Path,
        *,
        preamble: str = "",
    ) -> PreviewResult:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        effective_size = float(font_size_pt) * self.visual_scale
        key = self._cache_key(latex, kind, effective_size, self.preview_renderer)
        cached = self._load_cache(key, output_path)
        if cached is not None:
            return cached

        fragment = _microtex_fragment(latex, kind)
        depth_pt, _baseline_pt, baseline_source = self._metrics(fragment, kind, effective_size)
        # MicroTeX's SVG viewport hugs the advance width and clips italic
        # overhangs (e.g. the final "I" in \bm\Sigma=0.1\textbf{\textit{I}}).
        # A small padding keeps the last glyph and the top/bottom strokes
        # inside the EMF; include the bottom padding in the baseline shift.
        padding_px = max(2, math.ceil(effective_size * 0.2))
        padding_pt = padding_px * 72.0 / 96.0

        with tempfile.TemporaryDirectory(prefix="latex2aurora_microtex_") as temp_dir:
            temp = Path(temp_dir)
            svg_path = temp / "formula.svg"
            cmd = [
                self.microtex,
                "-headless",
                f"-input={fragment}",
                f"-output={svg_path}",
                f"-textsize={effective_size:.4f}",
                "-foreground=black",
                f"-padding={padding_px}",
                f"-maxwidth={self.max_width_px}",
            ]
            result = subprocess.run(
                cmd,
                cwd=self.microtex_cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if result.returncode != 0 or not svg_path.exists():
                raise RuntimeError(
                    "MicroTeX headless SVG render failed. "
                    "Check the MicroTeX executable and that its resource directory is available.\n"
                    + result.stdout[-6000:]
                )
            fallback_key = self._cache_key(latex, kind, effective_size, "inkscape")
            emf_result = self.converter.convert(
                svg_path,
                output_path,
                fallback_cache=self._cache_paths(fallback_key),
            )

        result_obj = PreviewResult(
            output_path,
            emf_result.width_pt,
            emf_result.height_pt,
            depth_pt,
            effective_size,
            baseline_source,
            "microtex",
            emf_result.renderer,
            emf_result.fallback,
            emf_result.fallback_reason,
            padding_pt,
        )
        actual_key = self._cache_key(latex, kind, effective_size, emf_result.renderer)
        self._store_cache(actual_key, result_obj)
        return result_obj
