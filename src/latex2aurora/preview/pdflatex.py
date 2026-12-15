from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..aurora.ole import DEFAULT_PREAMBLE
from ..models import MathKind, PreviewResult
from ..pandoc.runner import require_executable
from .emf import emf_size_points

_METRIC_RE = re.compile(
    r"width=(?P<width>[-+0-9.]+)pt,height=(?P<height>[-+0-9.]+)pt,depth=(?P<depth>[-+0-9.]+)pt"
)
_BM_USE_RE = re.compile(r"\\bm(?![A-Za-z])")
# The first pdflatex run stops at the first missing preamble package.  Each
# retry can install one or more packages, so allow enough rounds for a full
# preamble on a package-less TinyTeX image.
_MAX_INSTALL_ROUNDS = 50
_MISSING_FILE_RE = re.compile(
    r"(?:File|file)\s+[`'\"](?P<file1>[^`'\"\s]+)[`'\"]\s+not found"
    r"|I can't find file\s+[`'\"](?P<file2>[^`'\"\s]+)[`'\"]"
)
# TeX file names do not always match the tlmgr package name.
_PACKAGE_ALIASES = {
    "algpseudocode": "algorithmicx",
    "amsthm": "amscls",
    "bm": "tools",
    "color": "graphics",
    "dsfont": "doublestroke",
    "epstopdf-base": "epstopdf-pkg",
    "epstopdf-sys": "epstopdf-pkg",
    "graphicx": "graphics",
    "ifpdf": "iftex",
    "lmodern": "lm",
    "longtable": "tools",
    "subcaption": "caption",
}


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


class PdfLatexRenderer:
    """Render formula previews with a real LaTeX engine.

    This is the compatibility-first engine: the full preamble is loaded by
    pdflatex, so packages such as bm and user macros work exactly as they do in
    the source document.  The output PDF is cropped and converted to EMF with
    Inkscape, matching the historical v0.1 pipeline.
    """

    def __init__(
        self,
        *,
        pdflatex: str = "pdflatex",
        pdfcrop: str = "pdfcrop",
        tlmgr: str = "tlmgr",
        install_missing_packages: bool = False,
        inkscape: str = "inkscape",
        cache_dir: str | Path | None = None,
        visual_scale: float = 1.0,
        tex_package_dirs: list[str | Path] | tuple[str | Path, ...] = (),
    ) -> None:
        self.pdflatex = require_executable(pdflatex)
        self.pdfcrop = require_executable(pdfcrop)
        self.inkscape = require_executable(inkscape)
        self.install_missing_packages = bool(install_missing_packages)
        self.tlmgr = require_executable(tlmgr) if self.install_missing_packages else None
        self._attempted_installs: set[str] = set()
        self.tex_package_dirs = tuple(
            Path(item).expanduser().resolve() for item in tex_package_dirs
        )
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.visual_scale = float(visual_scale)
        if self.visual_scale <= 0:
            raise ValueError("visual_scale must be > 0")
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _package_signature(self) -> str:
        parts: list[str] = []
        for directory in self.tex_package_dirs:
            if not directory.is_dir():
                continue
            for path in sorted(directory.rglob("*")):
                if path.is_file():
                    stat = path.stat()
                    parts.append(
                        f"{path.relative_to(directory)}:{stat.st_size}:{stat.st_mtime_ns}"
                    )
        return "|".join(parts)

    def _pdflatex_env(self) -> dict[str, str]:
        env = os.environ.copy()
        prefixes = [
            ".",
            *[
                str(directory) + os.sep + "//"
                for directory in self.tex_package_dirs
                if directory.is_dir()
            ],
        ]
        if len(prefixes) > 1:
            # The trailing separator is required: it keeps TeX's default
            # search path (and therefore the input file) available.
            env["TEXINPUTS"] = os.pathsep.join(prefixes) + os.pathsep + env.get("TEXINPUTS", "")
        return env

    @staticmethod
    def _missing_packages(output: str) -> list[str]:
        """Extract package names from pdflatex 'file not found' errors."""
        names: list[str] = []
        for match in _MISSING_FILE_RE.finditer(output):
            filename = match.group("file1") or match.group("file2")
            if not filename:
                continue
            stem = Path(filename).stem
            package = _PACKAGE_ALIASES.get(stem, stem)
            if package and package not in names:
                names.append(package)
        return names

    def _run_pdflatex(self, tex_name: str, cwd: Path):
        return subprocess.run(
            [self.pdflatex, "-interaction=nonstopmode", "-halt-on-error", tex_name],
            cwd=cwd,
            env=self._pdflatex_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def _install_missing(self, packages: list[str]) -> bool:
        if self.tlmgr is None:
            return False
        new_packages = [name for name in packages if name not in self._attempted_installs]
        if not new_packages:
            return False
        self._attempted_installs.update(new_packages)
        result = subprocess.run(
            [self.tlmgr, "install", *new_packages],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            raise RuntimeError(
                "tlmgr install failed for "
                + ", ".join(new_packages)
                + ":\n"
                + result.stdout[-4000:]
            )
        return True

    def _cache_key(self, latex: str, kind: MathKind, font_size_pt: float, preamble: str) -> str:
        payload = json.dumps(
            {
                "version": 1,
                "engine": "pdflatex",
                "latex": latex,
                "kind": kind,
                "font_size_pt": round(font_size_pt, 4),
                "preamble": preamble,
                "visual_scale": self.visual_scale,
                "package_files": self._package_signature(),
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _math_preamble(self, preamble: str, latex: str) -> str:
        text = preamble.strip() or DEFAULT_PREAMBLE
        if _BM_USE_RE.search(latex):
            # bm is a package macro, not a TeX primitive.  If the document
            # preamble already loads bm or defines \bm, \providecommand is a
            # no-op; otherwise give the preview the same bold-math behaviour.
            text += "\n\\providecommand{\\bm}[1]{\\boldsymbol{#1}}"
        return text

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
        tex_preamble = self._math_preamble(preamble, latex)
        key = self._cache_key(latex, kind, effective_size, tex_preamble)
        if self.cache_dir is not None:
            cached_emf = self.cache_dir / f"{key}.emf"
            cached_json = self.cache_dir / f"{key}.json"
            if cached_emf.exists() and cached_json.exists():
                meta = json.loads(cached_json.read_text(encoding="utf-8"))
                shutil.copy2(cached_emf, output_path)
                return PreviewResult(
                    path=output_path,
                    width_pt=float(meta["width_pt"]),
                    height_pt=float(meta["height_pt"]),
                    depth_pt=float(meta["depth_pt"]),
                    font_size_pt=float(meta["font_size_pt"]),
                    baseline_source="tex",
                    formula_engine="pdflatex",
                    preview_renderer=str(meta.get("preview_renderer", "inkscape")),
                    preview_fallback=False,
                    preview_fallback_reason=None,
                    padding_pt=0.0,
                )

        fragment = _math_fragment(latex, kind)
        leading = max(effective_size * 1.2, effective_size + 1.0)
        tex = (
            "\\documentclass[preview,border=0pt]{standalone}\n"
            + tex_preamble.replace("\r\n", "\n")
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

        with tempfile.TemporaryDirectory(prefix="latex2aurora_pdflatex_") as temp_dir:
            temp = Path(temp_dir)
            tex_path = temp / "formula.tex"
            pdf_path = temp / "formula.pdf"
            cropped_path = temp / "formula-crop.pdf"
            metric_path = temp / "formula.metrics"
            emf_path = temp / "formula.emf"
            tex_path.write_text(tex, encoding="utf-8")

            result = self._run_pdflatex(str(tex_path), temp)
            for _ in range(_MAX_INSTALL_ROUNDS):
                if result.returncode == 0 or not self.install_missing_packages:
                    break
                missing = self._missing_packages(result.stdout)
                if not self._install_missing(missing):
                    break
                result = self._run_pdflatex(str(tex_path), temp)
            if result.returncode != 0:
                raise RuntimeError("pdflatex formula render failed:\n" + result.stdout[-6000:])
            subprocess.run(
                [self.pdfcrop, pdf_path.name, cropped_path.name],
                cwd=temp,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            # Inkscape 1.2/1.4 differ in whether --pdf-poppler is accepted.
            # Try the explicit poppler importer first, then the default importer.
            inkscape_output = ""
            for extra in (["--pdf-poppler"], []):
                inkscape_result = subprocess.run(
                    [
                        self.inkscape,
                        cropped_path.name,
                        *extra,
                        "--export-type=emf",
                        f"--export-filename={emf_path.name}",
                    ],
                    cwd=temp,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                inkscape_output = inkscape_result.stdout or ""
                if (
                    inkscape_result.returncode == 0
                    and emf_path.is_file()
                    and emf_path.stat().st_size > 0
                ):
                    break
            else:
                raise RuntimeError(
                    "Inkscape PDF -> EMF conversion failed:\n" + inkscape_output[-4000:]
                )
            _, _, depth_pt = _parse_metrics(metric_path)
            shutil.copy2(emf_path, output_path)

        width_pt, height_pt = emf_size_points(output_path)
        result_obj = PreviewResult(
            path=output_path,
            width_pt=width_pt,
            height_pt=height_pt,
            depth_pt=depth_pt,
            font_size_pt=effective_size,
            baseline_source="tex",
            formula_engine="pdflatex",
            preview_renderer="inkscape",
            preview_fallback=False,
            preview_fallback_reason=None,
            padding_pt=0.0,
        )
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
                        "preview_renderer": "inkscape",
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        return result_obj
