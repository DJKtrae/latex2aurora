import pytest

from latex2aurora import ConversionConfig, convert
from latex2aurora.cli import build_parser
from latex2aurora.pandoc.runner import require_executable


def test_preview_and_external_tex_defaults():
    config = ConversionConfig()
    assert config.preview_engine == "pdflatex"
    assert config.formula_format == "aurora"
    assert config.pdflatex == "pdflatex"
    assert config.pdfcrop == "pdfcrop"
    assert config.tlmgr == "tlmgr"
    assert config.install_missing_packages is False
    assert config.macro_file is None
    assert config.tex_package_dir is None
    assert config.strict_packages is False
    assert config.preview_renderer == "native_emf"
    assert config.inkscape_fallback is True
    assert config.external_tex_enabled is False


def test_preview_engine_switch():
    assert ConversionConfig(preview_engine="microtex").preview_engine == "microtex"
    assert ConversionConfig(formula_format="omml").formula_format == "omml"
    args = build_parser().parse_args(
        [
            "input.md",
            "--preview-engine",
            "microtex",
            "--macro-file",
            "macros.tex",
            "--install-missing-packages",
            "--tex-package-dir",
            "tex-packages",
            "--check-packages",
            "--strict-packages",
        ]
    )
    assert args.preview_engine == "microtex"
    assert str(args.macro_file) == "macros.tex"
    assert str(args.tex_package_dir) == "tex-packages"
    assert args.check_packages is True
    assert args.strict_packages is True
    assert args.install_missing_packages is True
    args = build_parser().parse_args(["input.md", "--formula-format", "omml"])
    assert args.formula_format == "omml"


def test_native_renderer_alias_and_cli_switches():
    assert ConversionConfig(preview_renderer="native").preview_renderer == "native_emf"
    args = build_parser().parse_args(["input.md", "--preview-renderer", "inkscape", "--no-inkscape-fallback", "--external-tex", "off"])
    assert args.preview_renderer == "inkscape"
    assert args.inkscape_fallback is False
    assert args.external_tex == "off"


def test_external_tex_fails_before_any_detection(tmp_path):
    with pytest.raises(NotImplementedError, match="external TeX"):
        convert(
            tmp_path / "missing.md",
            tmp_path / "out.docx",
            config=ConversionConfig(external_tex_enabled=True),
        )


def test_relative_executable_path_is_stable_after_cwd_changes(tmp_path, monkeypatch):
    executable = tmp_path / "tool"
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    executable.chmod(0o755)
    monkeypatch.chdir(tmp_path.parent)
    resolved = require_executable(str(executable.relative_to(tmp_path.parent)))
    assert resolved == str(executable.resolve())
