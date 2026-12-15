from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .config import ConversionConfig
from .converter import check_document_packages, convert
from .doctor import check_toolchain, format_doctor_report
from .tex_packages import MissingPackagesError


def _detect_vendored_microtex() -> Path | None:
    configured = os.environ.get("LATEX2AURORA_MICROTEX")
    if configured:
        candidate = Path(configured).expanduser()
        return candidate if candidate.is_file() else None
    for root in (Path.cwd(), Path(__file__).resolve().parents[2]):
        candidate = root / "vendor" / "microtex" / "LaTeX"
        if candidate.is_file():
            return candidate
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="latex2aurora",
        description=(
            "Convert .tex/.md to DOCX with editable Aurora Equation.Ribbit OLE formulas. "
            "Pandoc handles the document; pdflatex (or MicroTeX) renders formula previews; "
            "Word/Aurora automation is not used."
        ),
    )
    parser.add_argument("input", type=Path, nargs="?", default=None)
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Check local toolchain dependencies (Pandoc, pdflatex, pdfcrop, Inkscape, etc.) and exit",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON (used with --doctor)",
    )
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--reference-doc", type=Path)
    parser.add_argument("--preamble-file", type=Path)
    parser.add_argument(
        "--macro-file",
        type=Path,
        help="Extra .tex file appended to the preamble (custom \\newcommand/\\def symbols)",
    )
    parser.add_argument(
        "--tex-package-dir",
        type=Path,
        help="Directory containing user-supplied .sty/.cls files (TEXINPUTS)",
    )
    parser.add_argument(
        "--check-packages",
        action="store_true",
        help="Only check preamble packages, then exit without converting",
    )
    parser.add_argument(
        "--strict-packages",
        action="store_true",
        help="Abort before conversion if a package needs manual installation",
    )
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--visual-scale", type=float, default=1.0)
    parser.add_argument("--fallback-font-size", type=float, default=12.0)
    parser.add_argument("--fallback-depth-ratio", type=float, default=0.20)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--pandoc", default="pandoc")
    parser.add_argument(
        "--preview-engine",
        choices=("pdflatex", "microtex"),
        default="pdflatex",
        help="Formula preview engine: pdflatex (full LaTeX, default) or microtex (fast subset)",
    )
    parser.add_argument(
        "--formula-format",
        choices=("aurora", "omml"),
        default="aurora",
        help="aurora: editable Aurora OLE objects (default); omml: keep Word-native equations",
    )
    parser.add_argument(
        "--pdflatex",
        default="pdflatex",
        help="pdflatex executable used by the default preview engine",
    )
    parser.add_argument(
        "--pdfcrop",
        default="pdfcrop",
        help="pdfcrop executable used by the pdflatex preview engine",
    )
    parser.add_argument(
        "--tlmgr",
        default="tlmgr",
        help="tlmgr executable used when --install-missing-packages is enabled",
    )
    parser.add_argument(
        "--install-missing-packages",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="opt-in: run 'tlmgr install' for missing LaTeX packages (downloads from CTAN)",
    )
    parser.add_argument(
        "--microtex",
        default="LaTeX",
        help="MicroTeX Linux headless executable (microtex preview engine only)",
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
        help="MicroTeX-mode SVG-to-EMF backend (native is the default)",
    )
    parser.add_argument(
        "--inkscape-fallback",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="MicroTeX mode: fall back to Inkscape when Native EMF rendering fails",
    )
    parser.add_argument(
        "--external-tex",
        choices=("off", "on"),
        default="off",
        help="external TeX routing; only off is implemented in this version",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.doctor:
        info = check_toolchain(vendored_microtex=_detect_vendored_microtex())
        if args.json:
            print(json.dumps(info, ensure_ascii=False, indent=2))
        else:
            print(format_doctor_report(info))
        return 0 if info["readiness"]["pdflatex"] else 1
    if args.input is None:
        parser.error("the following arguments are required: input")
    output = args.output or args.input.with_suffix(".docx")
    report = args.report or output.with_suffix(".report.json")
    config = ConversionConfig(
        pandoc=args.pandoc,
        preview_engine=args.preview_engine,
        formula_format=args.formula_format,
        pdflatex=args.pdflatex,
        pdfcrop=args.pdfcrop,
        tlmgr=args.tlmgr,
        install_missing_packages=args.install_missing_packages,
        microtex=args.microtex,
        microtex_cwd=args.microtex_cwd,
        microtex_metrics=args.microtex_metrics,
        inkscape=args.inkscape,
        reference_doc=args.reference_doc,
        preamble_file=args.preamble_file,
        macro_file=args.macro_file,
        tex_package_dir=args.tex_package_dir,
        strict_packages=args.strict_packages,
        cache_dir=args.cache_dir,
        visual_scale=args.visual_scale,
        fallback_font_size_pt=args.fallback_font_size,
        fallback_depth_ratio=args.fallback_depth_ratio,
        microtex_max_width_px=args.microtex_max_width,
        preview_renderer=args.preview_renderer,
        inkscape_fallback=args.inkscape_fallback,
        external_tex_enabled=args.external_tex == "on",
    )
    if config.formula_format == "aurora" and config.preview_engine == "pdflatex":
        try:
            preflight = check_document_packages(args.input, config=config)
        except Exception as exc:  # noqa: BLE001 - CLI reports a clean error
            print(f"package preflight failed: {exc}", file=sys.stderr)
            return 2
        manual = preflight["manual"]
        print(
            "packages: "
            f"{len(preflight['installed'])} installed, "
            f"{len(preflight['auto_installable'])} auto-installable, "
            f"{len(manual)} manual"
        )
        if manual:
            print("manual missing: " + ", ".join(manual))
            if preflight["package_dir"]:
                print("put .sty/.cls files into: " + preflight["package_dir"])
            else:
                print("use --tex-package-dir DIR to provide .sty/.cls files")
        if args.check_packages:
            print(json.dumps(preflight, ensure_ascii=False, indent=2))
            return 0
        if args.strict_packages and manual:
            return 2
    elif args.check_packages:
        print("OMML/MicroTeX mode does not use the pdflatex package preflight", file=sys.stderr)
        return 0

    try:
        convert(args.input, output, config=config, report_path=report)
    except MissingPackagesError as exc:
        print("manual missing: " + ", ".join(exc.report.get("manual", [])), file=sys.stderr)
        if exc.report.get("package_dir"):
            print("put .sty/.cls files into: " + exc.report["package_dir"], file=sys.stderr)
        return 2
    print(output)
    print(report)
    try:
        data = json.loads(Path(report).read_text(encoding="utf-8"))
        summary = data.get("preview_summary", {})
        print(f"formulas: {data.get('formula_count', 0)} total, {summary.get('failed', 0)} failed")
    except (OSError, json.JSONDecodeError):
        pass
    return 0
