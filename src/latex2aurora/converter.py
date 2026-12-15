from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path

from .config import ConversionConfig
from .docx.patcher import DocxAuroraPatcher
from .pandoc.formulas import collect_formulas
from .pandoc.runner import PandocRunner
from .preamble import resolve_preamble
from .preview.microtex import MicroTexRenderer
from .preview.pdflatex import PdfLatexRenderer
from .tex_packages import (
    MissingPackagesError,
    check_packages,
    extract_packages,
    kpsewhich_executable,
    package_report,
)


def _default_template_bytes() -> bytes:
    return files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()


def _resolve_package_dir(input_path: Path, config: ConversionConfig) -> Path | None:
    if config.tex_package_dir is not None:
        path = Path(config.tex_package_dir).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path
    env_dir = os.environ.get("LATEX2AURORA_TEX_PACKAGE_DIR")
    if env_dir:
        path = Path(env_dir).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path
    candidate = input_path.parent / "tex-packages"
    if candidate.is_dir():
        return candidate.resolve()
    return None


def _tlmgr_path(config: ConversionConfig) -> str | None:
    candidate = Path(config.tlmgr).expanduser()
    if candidate.is_file():
        return str(candidate)
    return shutil.which(config.tlmgr)


def check_document_packages(
    input_path: str | Path,
    *,
    config: ConversionConfig | None = None,
) -> dict:
    """Preflight the preamble packages without converting the document."""
    config = config or ConversionConfig()
    input_path = Path(input_path)
    if not input_path.is_file():
        raise FileNotFoundError(input_path)
    preamble = resolve_preamble(input_path, config.preamble_file, config.macro_file)
    package_dir = _resolve_package_dir(input_path, config)
    statuses = check_packages(
        extract_packages(preamble),
        kpsewhich=kpsewhich_executable(config.pdflatex),
        tlmgr=_tlmgr_path(config),
        tex_package_dirs=(package_dir,) if package_dir is not None else (),
    )
    return package_report(statuses, package_dir)


def convert(
    input_path: str | Path,
    output_path: str | Path,
    *,
    config: ConversionConfig | None = None,
    report_path: str | Path | None = None,
) -> Path:
    config = config or ConversionConfig()
    if config.external_tex_enabled:
        raise NotImplementedError("external TeX routing is reserved for a later version")
    input_path = Path(input_path)
    output_path = Path(output_path)
    if not input_path.is_file():
        raise FileNotFoundError(input_path)

    pandoc = PandocRunner(config.pandoc)
    ast = pandoc.read_ast(input_path)
    formulas = collect_formulas(ast)

    if config.formula_format == "omml":
        output_path.parent.mkdir(parents=True, exist_ok=True)
        pandoc.to_docx(input_path, output_path, reference_doc=config.reference_doc)
        if report_path is not None:
            report = {
                "input": str(input_path),
                "output": str(output_path),
                "pandoc": pandoc.version(),
                "formula_format": "omml",
                "preview_engine": None,
                "formula_count": len(formulas),
                "formulas": [],
                "preview_summary": {
                    "native_emf": 0,
                    "inkscape": 0,
                    "inkscape_fallback": 0,
                    "failed": 0,
                },
            }
            Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return output_path

    preamble = resolve_preamble(input_path, config.preamble_file, config.macro_file)
    package_dir = _resolve_package_dir(input_path, config)
    package_check = None
    if config.formula_format == "aurora" and config.preview_engine == "pdflatex":
        statuses = check_packages(
            extract_packages(preamble),
            kpsewhich=kpsewhich_executable(config.pdflatex),
            tlmgr=_tlmgr_path(config),
            tex_package_dirs=(package_dir,) if package_dir is not None else (),
        )
        package_check = package_report(statuses, package_dir)
        if config.strict_packages and package_check["manual"]:
            raise MissingPackagesError(package_check)

    renderer = (
        PdfLatexRenderer(
            pdflatex=config.pdflatex,
            pdfcrop=config.pdfcrop,
            tlmgr=config.tlmgr,
            install_missing_packages=config.install_missing_packages,
            inkscape=config.inkscape,
            cache_dir=config.cache_dir,
            visual_scale=config.visual_scale,
            tex_package_dirs=(package_dir,) if package_dir is not None else (),
        )
        if config.preview_engine == "pdflatex"
        else MicroTexRenderer(
            microtex=config.microtex,
            inkscape=config.inkscape,
            preview_renderer=config.preview_renderer,
            inkscape_fallback=config.inkscape_fallback,
            microtex_cwd=config.microtex_cwd,
            metrics_executable=config.microtex_metrics,
            cache_dir=config.cache_dir,
            visual_scale=config.visual_scale,
            fallback_depth_ratio=config.fallback_depth_ratio,
            max_width_px=config.microtex_max_width_px,
        )
    )
    patcher = DocxAuroraPatcher(
        ole_template=_default_template_bytes(),
        renderer=renderer,
        fallback_font_size_pt=config.fallback_font_size_pt,
    )

    with tempfile.TemporaryDirectory(prefix="latex2aurora_convert_") as temp_dir:
        temp_docx = Path(temp_dir) / "pandoc.docx"
        pandoc.to_docx(input_path, temp_docx, reference_doc=config.reference_doc)
        records = patcher.patch(temp_docx, output_path, formulas, preamble=preamble)

    if report_path is not None:
        report = {
            "input": str(input_path),
            "output": str(output_path),
            "pandoc": pandoc.version(),
            "preview_engine": config.preview_engine,
            "formula_format": "aurora",
            "install_missing_packages": config.install_missing_packages,
            "macro_file": str(config.macro_file) if config.macro_file is not None else None,
            "tex_package_dir": str(package_dir) if package_dir is not None else None,
            "package_check": package_check,
            "formula_count": len(formulas),
            "formulas": [asdict(record) for record in records],
            "preview_summary": {
                "native_emf": sum(record.preview_renderer == "native_emf" for record in records),
                "inkscape": sum(record.preview_renderer == "inkscape" for record in records),
                "inkscape_fallback": sum(record.preview_fallback for record in records),
                "failed": sum(not record.success for record in records),
            },
        }
        Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path
