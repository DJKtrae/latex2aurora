from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from ..models import MathKind, PreviewResult
from ..pandoc.runner import require_executable

_METRIC_RE = re.compile(
    r"width=(?P<width>[-+0-9.]+)pt,height=(?P<height>[-+0-9.]+)pt,depth=(?P<depth>[-+0-9.]+)pt"
)


def emf_size_points(path: str | Path) -> tuple[float, float]:
    data = Path(path).read_bytes()
    if len(data) < 40:
        raise ValueError("EMF file is too small")
    record_type, header_size = struct.unpack_from("<II", data, 0)
    if record_type != 1 or header_size < 40:
        raise ValueError("not an EMF header")
    left, top, right, bottom = struct.unpack_from("<iiii", data, 24)
    width_001mm = right - left
    height_001mm = bottom - top
    if width_001mm <= 0 or height_001mm <= 0:
        raise ValueError("EMF frame has invalid physical dimensions")
    mm_to_pt = 72.0 / 25.4
    return width_001mm / 100.0 * mm_to_pt, height_001mm / 100.0 * mm_to_pt


def _math_fragment(latex: str, kind: MathKind) -> str:
    body = latex.strip()
    if kind == "inline":
        return r"\(" + body + r"\)"
    return r"\(\displaystyle " + body + r"\)"


def _parse_metrics(path: Path) -> tuple[float, float, float]:
    text = path.read_text(encoding="ascii", errors="replace").strip()
    match = _METRIC_RE.search(text)
    if not match:
        raise ValueError(f"cannot parse TeX formula metrics: {text!r}")
    return tuple(float(match.group(key)) for key in ("width", "height", "depth"))  # type: ignore[return-value]


class EmfRenderer:
    def __init__(
        self,
        *,
        pdflatex: str = "pdflatex",
        pdfcrop: str = "pdfcrop",
        inkscape: str = "inkscape",
        cache_dir: str | Path | None = None,
        visual_scale: float = 1.0,
    ) -> None:
        self.pdflatex = require_executable(pdflatex)
        self.pdfcrop = require_executable(pdfcrop)
        self.inkscape = require_executable(inkscape)
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.visual_scale = float(visual_scale)
        if self.visual_scale <= 0:
            raise ValueError("visual_scale must be > 0")
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_key(self, latex: str, kind: MathKind, font_size_pt: float, preamble: str) -> str:
        payload = json.dumps(
            {
                "version": 2,
                "latex": latex,
                "kind": kind,
                "font_size_pt": round(font_size_pt, 4),
                "preamble": preamble,
                "visual_scale": self.visual_scale,
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def render(
        self,
        latex: str,
        kind: MathKind,
        font_size_pt: float,
        output_path: str | Path,
        *,
        preamble: str,
    ) -> PreviewResult:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        effective_size = float(font_size_pt) * self.visual_scale
        key = self._cache_key(latex, kind, effective_size, preamble)
        if self.cache_dir is not None:
            cached_emf = self.cache_dir / f"{key}.emf"
            cached_json = self.cache_dir / f"{key}.json"
            if cached_emf.exists() and cached_json.exists():
                meta = json.loads(cached_json.read_text(encoding="utf-8"))
                shutil.copy2(cached_emf, output_path)
                return PreviewResult(
                    output_path,
                    float(meta["width_pt"]),
                    float(meta["height_pt"]),
                    float(meta["depth_pt"]),
                    float(meta["font_size_pt"]),
                )

        fragment = _math_fragment(latex, kind)
        leading = max(effective_size * 1.2, effective_size + 1.0)
        tex = (
            "\\documentclass[preview,border=0pt]{standalone}\n"
            + preamble.replace("\r\n", "\n")
            + "\n\\newwrite\\metricfile\n"
            + "\\begin{document}\n"
            + f"\\fontsize{{{effective_size:.4f}pt}}{{{leading:.4f}pt}}\\selectfont\n"
            + f"\\setbox0=\\hbox{{{fragment}}}\n"
            + "\\immediate\\openout\\metricfile=formula.metrics\n"
            + "\\immediate\\write\\metricfile{width=\\the\\wd0,height=\\the\\ht0,depth=\\the\\dp0}\n"
            + "\\immediate\\closeout\\metricfile\n"
            + "\\copy0\n"
            + "\\end{document}\n"
        )

        with tempfile.TemporaryDirectory(prefix="latex2aurora_emf_") as temp_dir:
            temp = Path(temp_dir)
            tex_path = temp / "formula.tex"
            pdf_path = temp / "formula.pdf"
            cropped_path = temp / "formula-crop.pdf"
            metric_path = temp / "formula.metrics"
            emf_path = temp / "formula.emf"
            tex_path.write_text(tex, encoding="utf-8")

            result = subprocess.run(
                [self.pdflatex, "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
                cwd=temp,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if result.returncode != 0:
                raise RuntimeError("pdflatex formula render failed:\n" + result.stdout[-6000:])
            subprocess.run(
                [self.pdfcrop, pdf_path.name, cropped_path.name],
                cwd=temp,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            subprocess.run(
                [
                    self.inkscape,
                    cropped_path.name,
                    "--pdf-poppler",
                    "--export-type=emf",
                    f"--export-filename={emf_path.name}",
                ],
                cwd=temp,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            _, _, depth_pt = _parse_metrics(metric_path)
            shutil.copy2(emf_path, output_path)

        width_pt, height_pt = emf_size_points(output_path)
        result_obj = PreviewResult(output_path, width_pt, height_pt, depth_pt, effective_size)
        if self.cache_dir is not None:
            cached_emf = self.cache_dir / f"{key}.emf"
            cached_json = self.cache_dir / f"{key}.json"
            shutil.copy2(output_path, cached_emf)
            cached_json.write_text(
                json.dumps(
                    {
                        "width_pt": width_pt,
                        "height_pt": height_pt,
                        "depth_pt": depth_pt,
                        "font_size_pt": effective_size,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        return result_obj
