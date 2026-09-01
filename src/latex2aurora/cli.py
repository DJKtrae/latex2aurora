from __future__ import annotations

import argparse
from pathlib import Path

from .config import ConversionConfig
from .converter import convert


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="latex2aurora",
        description="Convert .tex/.md to DOCX with editable Aurora Equation.Ribbit OLE formulas, without Word/Aurora automation.",
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--reference-doc", type=Path)
    parser.add_argument("--preamble-file", type=Path)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--visual-scale", type=float, default=1.0)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--pandoc", default="pandoc")
    parser.add_argument("--pdflatex", default="pdflatex")
    parser.add_argument("--pdfcrop", default="pdfcrop")
    parser.add_argument("--inkscape", default="inkscape")
    return parser


def _truncate(text: str, limit: int = 60) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output = args.output or args.input.with_suffix(".docx")
    report = args.report or output.with_suffix(".report.json")
    config = ConversionConfig(
        pandoc=args.pandoc,
        pdflatex=args.pdflatex,
        pdfcrop=args.pdfcrop,
        inkscape=args.inkscape,
        reference_doc=args.reference_doc,
        preamble_file=args.preamble_file,
        cache_dir=args.cache_dir,
        visual_scale=args.visual_scale,
    )
    _, records, failures = convert(args.input, output, config=config, report_path=report)

    print(output)
    print(f"formulas: {len(records) + len(failures)} total, {len(records)} succeeded, {len(failures)} failed")
    if failures:
        print("failed formulas (left as Pandoc's original rendering):")
        for failure in failures:
            print(
                f"  #{failure.index} [{failure.kind}] section: {failure.section!r} "
                f"latex: {_truncate(failure.latex)} -> {failure.error}"
            )
    print(report)
    return 0
