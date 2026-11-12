from __future__ import annotations

import argparse
from pathlib import Path

from .config import ConversionConfig
from .converter import convert


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="latex2aurora",
        description=(
            "Convert .tex/.md to DOCX with editable Aurora Equation.Ribbit OLE formulas. "
            "Pandoc handles the document; MicroTeX renders formula previews; Word/Aurora automation is not used."
        ),
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--reference-doc", type=Path)
    parser.add_argument("--preamble-file", type=Path)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--visual-scale", type=float, default=1.0)
    parser.add_argument("--fallback-depth-ratio", type=float, default=0.20)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--pandoc", default="pandoc")
    parser.add_argument(
        "--microtex",
        default="LaTeX",
        help="MicroTeX Linux headless executable (usually the build/LaTeX binary)",
    )
    parser.add_argument(
        "--microtex-cwd",
        type=Path,
        help="Working directory containing MicroTeX res/; defaults to the executable directory",
    )
    parser.add_argument(
        "--microtex-metrics",
        type=Path,
        help="Optional exact-metrics helper. If omitted, a sibling microtex_metrics binary is auto-detected.",
    )
    parser.add_argument("--microtex-max-width", type=int, default=4096)
    parser.add_argument("--inkscape", default="inkscape")
    parser.add_argument(
        "--preview-renderer",
        choices=("native", "native_emf", "inkscape"),
        default="native_emf",
        help="EMF preview backend (native is the default)",
    )
    parser.add_argument(
        "--inkscape-fallback",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="fall back to Inkscape when Native EMF rendering fails",
    )
    parser.add_argument(
        "--external-tex",
        choices=("off", "on"),
        default="off",
        help="external TeX routing; only off is implemented in this version",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output = args.output or args.input.with_suffix(".docx")
    report = args.report or output.with_suffix(".report.json")
    config = ConversionConfig(
        pandoc=args.pandoc,
        microtex=args.microtex,
        microtex_cwd=args.microtex_cwd,
        microtex_metrics=args.microtex_metrics,
        inkscape=args.inkscape,
        reference_doc=args.reference_doc,
        preamble_file=args.preamble_file,
        cache_dir=args.cache_dir,
        visual_scale=args.visual_scale,
        fallback_depth_ratio=args.fallback_depth_ratio,
        microtex_max_width_px=args.microtex_max_width,
        preview_renderer=args.preview_renderer,
        inkscape_fallback=args.inkscape_fallback,
        external_tex_enabled=args.external_tex == "on",
    )
    convert(args.input, output, config=config, report_path=report)
    print(output)
    print(report)
    return 0
