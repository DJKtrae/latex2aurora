from __future__ import annotations

import base64
import binascii
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .aurora.ole import inspect_aurora_ole as _inspect_aurora_ole
from .config import ConversionConfig
from .converter import check_document_packages, convert
from .tex_packages import MissingPackagesError

_MCP_HOST = os.environ.get("LATEX2AURORA_MCP_HOST", "127.0.0.1")
try:
    _MCP_PORT = int(os.environ.get("LATEX2AURORA_MCP_PORT", "8000"))
except ValueError:
    _MCP_PORT = 8000

mcp = FastMCP(
    "latex2aurora",
    instructions=(
        "Convert .tex/.md to DOCX with editable Aurora Equation.Ribbit OLE formulas "
        "or Word-native OMML formulas. Start with check_environment, then call "
        "convert_document. Use inspect_docx to verify the generated file."
    ),
    host=_MCP_HOST,
    port=_MCP_PORT,
)


def _project_root() -> Path:
    configured = os.environ.get("LATEX2AURORA_PROJECT_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    cwd = Path.cwd()
    if (cwd / "README.md").is_file():
        return cwd
    return Path(__file__).resolve().parents[2]


def _vendored_microtex() -> Path | None:
    configured = os.environ.get("LATEX2AURORA_MICROTEX")
    if configured:
        candidate = Path(configured).expanduser()
        return candidate if candidate.is_file() else None
    candidate = _project_root() / "vendor" / "microtex" / "LaTeX"
    return candidate if candidate.is_file() else None


def _allowed_roots() -> list[Path]:
    raw = os.environ.get("LATEX2AURORA_MCP_ALLOWED_ROOTS", "")
    return [Path(item).expanduser().resolve() for item in raw.split(os.pathsep) if item.strip()]


def _resolve_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    path = path.resolve()
    roots = _allowed_roots()
    if roots and not any(path == root or path.is_relative_to(root) for root in roots):
        raise ValueError(
            "path is outside LATEX2AURORA_MCP_ALLOWED_ROOTS: "
            f"{path} (allowed: {', '.join(str(root) for root in roots)})"
        )
    return path


def _error(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


_ALLOWED_PACKAGE_SUFFIXES = {
    ".sty",
    ".cls",
    ".fd",
    ".def",
    ".cfg",
    ".clo",
    ".tfm",
    ".vf",
    ".pfb",
    ".afm",
    ".ttf",
    ".otf",
}
_MAX_PACKAGE_BYTES = 5 * 1024 * 1024


def _default_tex_package_dir() -> Path:
    configured = os.environ.get("LATEX2AURORA_TEX_PACKAGE_DIR")
    if configured:
        return _resolve_path(configured)
    return _resolve_path(Path.cwd() / "tex-packages")


def _program_info(executable: str) -> dict[str, Any]:
    if Path(executable).expanduser().is_file():
        path = str(Path(executable).expanduser().resolve())
    else:
        found = shutil.which(executable)
        path = found or None
    if path is None:
        return {"found": False, "path": None, "version": None}
    version: str | None = None
    try:
        result = subprocess.run(
            [path, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        lines = (result.stdout or "").strip().splitlines()
        if lines:
            version = lines[0].strip()
    except Exception:
        pass
    return {"found": True, "path": path, "version": version}


def _sibling_report(docx_path: Path) -> dict[str, Any] | None:
    report_path = docx_path.with_suffix(".report.json")
    if not report_path.is_file():
        return None
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return {
        "path": str(report_path),
        "formula_format": data.get("formula_format"),
        "preview_engine": data.get("preview_engine"),
        "formula_count": data.get("formula_count"),
        "preview_summary": data.get("preview_summary"),
    }


def _failed_formulas(report: dict[str, Any]) -> list[dict[str, Any]]:
    failures = []
    for formula in report.get("formulas", []):
        if formula.get("success", True):
            continue
        failures.append(
            {
                "index": formula.get("index"),
                "kind": formula.get("kind"),
                "source_latex": formula.get("source_latex"),
                "reason": formula.get("preview_fallback_reason") or "render failed",
            }
        )
    return failures


def check_environment() -> dict[str, Any]:
    """Check the local toolchain and return executable paths and versions."""
    try:
        programs = {
            name: _program_info(name)
            for name in ("pandoc", "pdflatex", "pdfcrop", "tlmgr", "inkscape", "LaTeX")
        }
        vendored = _vendored_microtex()
        return {
            "ok": True,
            "python": sys.version.splitlines()[0],
            "platform": platform.platform(),
            "programs": programs,
            "microtex_vendored": {
                "found": vendored is not None,
                "path": str(vendored) if vendored is not None else None,
            },
        }
    except Exception as exc:  # noqa: BLE001 - MCP tools return structured errors
        return _error(exc)


def convert_document(
    input_path: str,
    output_path: str | None = None,
    preview_engine: str = "pdflatex",
    formula_format: str = "aurora",
    reference_doc: str | None = None,
    preamble_file: str | None = None,
    macro_file: str | None = None,
    tex_package_dir: str | None = None,
    strict_packages: bool = False,
    cache_dir: str | None = None,
    visual_scale: float = 1.0,
    install_missing_packages: bool = False,
    microtex: str | None = None,
    microtex_metrics: str | None = None,
    include_details: bool = False,
) -> dict[str, Any]:
    """Convert a .tex or .md file to DOCX.

    preview_engine is "pdflatex" (full LaTeX) or "microtex".
    formula_format is "aurora" (OLE objects) or "omml" (Word-native equations).
    macro_file is appended to the preamble for custom symbols.
    tex_package_dir is added to TEXINPUTS for user-supplied .sty/.cls files.
    install_missing_packages is opt-in and runs tlmgr for missing LaTeX packages.
    include_details includes every formula record in the response.
    """
    try:
        source = _resolve_path(input_path)
        if not source.is_file():
            raise FileNotFoundError(source)
        output = _resolve_path(output_path) if output_path else source.with_suffix(".docx")
        report_path = output.with_suffix(".report.json")

        if os.environ.get("LATEX2AURORA_MCP_ALLOW_PACKAGE_INSTALL", "1") == "0":
            install_missing_packages = False

        microtex_path: Path | None = None
        if preview_engine.lower() == "microtex":
            selected = microtex
            if selected is None:
                vendored = _vendored_microtex()
                selected = str(vendored) if vendored is not None else None
            if selected is None:
                raise FileNotFoundError(
                    "MicroTeX is not in PATH and vendor/microtex/LaTeX was not found; "
                    "pass microtex explicitly"
                )
            microtex_path = _resolve_path(selected)

        metrics_path: Path | None = None
        if microtex_metrics:
            metrics_path = _resolve_path(microtex_metrics)
        elif microtex_path is not None:
            sibling = microtex_path.with_name("microtex_metrics")
            metrics_path = sibling if sibling.is_file() else None

        config = ConversionConfig(
            preview_engine=preview_engine,
            formula_format=formula_format,
            reference_doc=_resolve_path(reference_doc) if reference_doc else None,
            preamble_file=_resolve_path(preamble_file) if preamble_file else None,
            macro_file=_resolve_path(macro_file) if macro_file else None,
            tex_package_dir=_resolve_path(tex_package_dir) if tex_package_dir else None,
            strict_packages=bool(strict_packages),
            cache_dir=_resolve_path(cache_dir) if cache_dir else None,
            visual_scale=float(visual_scale),
            install_missing_packages=bool(install_missing_packages),
            microtex=str(microtex_path) if microtex_path is not None else "LaTeX",
            microtex_metrics=metrics_path,
        )
        convert(source, output, config=config, report_path=report_path)

        report = json.loads(report_path.read_text(encoding="utf-8"))
        response: dict[str, Any] = {
            "ok": True,
            "output": str(output),
            "report": str(report_path),
            "formula_format": report.get("formula_format"),
            "preview_engine": report.get("preview_engine"),
            "formula_count": report.get("formula_count"),
            "preview_summary": report.get("preview_summary"),
            "package_check": report.get("package_check"),
            "tex_package_dir": report.get("tex_package_dir"),
            "failed_formulas": _failed_formulas(report),
        }
        if include_details:
            response["formulas"] = report.get("formulas", [])
        return response
    except MissingPackagesError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "package_check": exc.report,
            "package_dir": exc.report.get("package_dir"),
        }
    except Exception as exc:  # noqa: BLE001 - MCP tools return structured errors
        return _error(exc)


def check_packages_tool(
    input_path: str,
    preamble_file: str | None = None,
    macro_file: str | None = None,
    tex_package_dir: str | None = None,
) -> dict[str, Any]:
    """Preflight preamble packages and report installed/auto-installable/manual."""
    try:
        source = _resolve_path(input_path)
        if not source.is_file():
            raise FileNotFoundError(source)
        config = ConversionConfig(
            preamble_file=_resolve_path(preamble_file) if preamble_file else None,
            macro_file=_resolve_path(macro_file) if macro_file else None,
            tex_package_dir=_resolve_path(tex_package_dir) if tex_package_dir else None,
        )
        report = check_document_packages(source, config=config)
        return {"ok": True, **report}
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


def install_tex_package(
    filename: str,
    content_base64: str,
    tex_package_dir: str | None = None,
) -> dict[str, Any]:
    """Write a user-supplied .sty/.cls/font file into the TeX package directory.

    The file is TeX code and is executed by pdflatex. Only upload trusted files.
    """
    try:
        name = Path(filename).name
        if name != filename or name in {".", ".."}:
            raise ValueError("filename must be a bare file name")
        if Path(name).suffix.lower() not in _ALLOWED_PACKAGE_SUFFIXES:
            raise ValueError(f"unsupported package file suffix: {Path(name).suffix}")
        data = base64.b64decode(content_base64, validate=True)
        if len(data) > _MAX_PACKAGE_BYTES:
            raise ValueError(f"package file exceeds {_MAX_PACKAGE_BYTES} bytes")
        package_dir = (
            _resolve_path(tex_package_dir)
            if tex_package_dir
            else _default_tex_package_dir()
        )
        package_dir.mkdir(parents=True, exist_ok=True)
        target = package_dir / name
        target.write_bytes(data)
        return {"ok": True, "path": str(target), "size": len(data)}
    except (binascii.Error, ValueError, OSError) as exc:
        return _error(exc)


def inspect_docx(path: str) -> dict[str, Any]:
    """Inspect a generated DOCX: OLE/EMF/OMML counts and sibling report summary."""
    try:
        docx_path = _resolve_path(path)
        if not docx_path.is_file():
            raise FileNotFoundError(docx_path)
        with zipfile.ZipFile(docx_path) as archive:
            names = archive.namelist()
            document_xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
        return {
            "ok": True,
            "path": str(docx_path),
            "parts": len(names),
            "ole_objects": document_xml.count("<o:OLEObject"),
            "ole_parts": sum(name.startswith("word/embeddings/") for name in names),
            "emf_parts": sum(name.lower().endswith(".emf") for name in names),
            "omml_math": document_xml.count("<m:oMath"),
            "has_aurora_progid": "Equation.Ribbit" in document_xml,
            "report": _sibling_report(docx_path),
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


def inspect_aurora_ole(path: str, part: str | None = None) -> dict[str, Any]:
    """Inspect one Aurora Equation.Ribbit OLE payload.

    path may be a .docx (first embedding by default) or a .bin file.
    part selects a specific DOCX part such as word/embeddings/auroraOle0001.bin.
    """
    try:
        source = _resolve_path(path)
        selected_part = part
        if source.suffix.lower() == ".docx":
            with zipfile.ZipFile(source) as archive:
                if selected_part is None:
                    candidates = [
                        name
                        for name in archive.namelist()
                        if name.startswith("word/embeddings/") and name.endswith(".bin")
                    ]
                    if not candidates:
                        raise ValueError(f"no Aurora OLE embedding found in {source}")
                    selected_part = candidates[0]
                data = archive.read(selected_part)
        else:
            data = source.read_bytes()
            selected_part = None
        info = _inspect_aurora_ole(data)
        return {
            "ok": True,
            "path": str(source),
            "part": selected_part,
            "root_clsid": info.root_clsid,
            "fmtid": info.fmtid,
            "formula": info.formula,
            "preamble": info.preamble,
            "font_size": info.font_size,
            "units_or_dpi": info.units_or_dpi,
        }
    except Exception as exc:  # noqa: BLE001
        return _error(exc)


@mcp.resource("latex2aurora://readme")
def readme_resource() -> str:
    """Project README."""
    path = _project_root() / "README.md"
    if path.is_file():
        return path.read_text(encoding="utf-8", errors="replace")
    return "README.md not found in the installed package."


@mcp.resource("latex2aurora://config-schema")
def config_schema_resource() -> str:
    """ConversionConfig fields and defaults as JSON."""
    schema = []
    for field in fields(ConversionConfig):
        default: Any = None if field.default is MISSING else field.default
        if isinstance(default, Path):
            default = str(default)
        schema.append(
            {
                "name": field.name,
                "type": str(field.type),
                "default": default,
            }
        )
    return json.dumps(schema, indent=2, ensure_ascii=False)


@mcp.tool(name="check_environment")
def tool_check_environment() -> dict[str, Any]:
    """Check pandoc, pdflatex, pdfcrop, tlmgr, Inkscape and MicroTeX availability."""
    return check_environment()


@mcp.tool(name="convert_document")
def tool_convert_document(
    input_path: str,
    output_path: str | None = None,
    preview_engine: str = "pdflatex",
    formula_format: str = "aurora",
    reference_doc: str | None = None,
    preamble_file: str | None = None,
    macro_file: str | None = None,
    tex_package_dir: str | None = None,
    strict_packages: bool = False,
    cache_dir: str | None = None,
    visual_scale: float = 1.0,
    install_missing_packages: bool = False,
    microtex: str | None = None,
    microtex_metrics: str | None = None,
    include_details: bool = False,
) -> dict[str, Any]:
    """Convert a .tex or .md file to DOCX with Aurora OLE or Word-native OMML formulas."""
    return convert_document(
        input_path=input_path,
        output_path=output_path,
        preview_engine=preview_engine,
        formula_format=formula_format,
        reference_doc=reference_doc,
        preamble_file=preamble_file,
        macro_file=macro_file,
        tex_package_dir=tex_package_dir,
        strict_packages=strict_packages,
        cache_dir=cache_dir,
        visual_scale=visual_scale,
        install_missing_packages=install_missing_packages,
        microtex=microtex,
        microtex_metrics=microtex_metrics,
        include_details=include_details,
    )


@mcp.tool(name="check_packages")
def tool_check_packages(
    input_path: str,
    preamble_file: str | None = None,
    macro_file: str | None = None,
    tex_package_dir: str | None = None,
) -> dict[str, Any]:
    """Preflight preamble packages: installed, auto-installable, or manual."""
    return check_packages_tool(
        input_path=input_path,
        preamble_file=preamble_file,
        macro_file=macro_file,
        tex_package_dir=tex_package_dir,
    )


@mcp.tool(name="install_tex_package")
def tool_install_tex_package(
    filename: str,
    content_base64: str,
    tex_package_dir: str | None = None,
) -> dict[str, Any]:
    """Write a user-supplied .sty/.cls/font file into the TeX package directory."""
    return install_tex_package(
        filename=filename,
        content_base64=content_base64,
        tex_package_dir=tex_package_dir,
    )


@mcp.tool(name="inspect_docx")
def tool_inspect_docx(path: str) -> dict[str, Any]:
    """Inspect a generated DOCX for Aurora OLE objects, EMF previews and OMML math."""
    return inspect_docx(path)


@mcp.tool(name="inspect_aurora_ole")
def tool_inspect_aurora_ole(path: str, part: str | None = None) -> dict[str, Any]:
    """Inspect an Aurora Equation.Ribbit OLE payload from a DOCX or .bin file."""
    return inspect_aurora_ole(path, part)


def main() -> None:
    transport = os.environ.get("LATEX2AURORA_MCP_TRANSPORT", "stdio").strip().lower()
    if transport not in {"stdio", "sse", "streamable-http"}:
        raise ValueError(
            "LATEX2AURORA_MCP_TRANSPORT must be stdio, sse or streamable-http"
        )
    mcp.run(transport=transport)  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
