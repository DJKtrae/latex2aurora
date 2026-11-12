from __future__ import annotations

import json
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


def _default_template_bytes() -> bytes:
    return files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()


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
    preamble = resolve_preamble(input_path, config.preamble_file)

    renderer = MicroTexRenderer(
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
            "formula_count": len(formulas),
            "formulas": [asdict(record) for record in records],
            "preview_summary": {
                "native_emf": sum(record.preview_renderer == "native_emf" for record in records),
                "inkscape_fallback": sum(record.preview_fallback for record in records),
                "failed": sum(not record.success for record in records),
            },
        }
        Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path
