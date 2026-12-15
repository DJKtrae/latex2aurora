import shutil
from pathlib import Path

import pytest

from latex2aurora.preview import (
    MicroTexRenderer,
    NativeEmfConverter,
    NativeEmfError,
    PdfLatexRenderer,
    emf_size_points,
)
from latex2aurora.preview.microtex import _microtex_fragment


def test_microtex_fragment_maps_bm_to_boldsymbol():
    fragment = _microtex_fragment(r"\bm\Sigma + \bm{x}", "display")
    assert r"\newcommand{\bm}[1]{\boldsymbol{#1}}" in fragment
    assert fragment.count(r"\newcommand{\bm}") == 1
    assert r"\displaystyle{\bm\Sigma + \bm{x}}" in fragment


def test_microtex_fragment_keeps_user_bm_definition():
    fragment = _microtex_fragment(r"\newcommand{\bm}[1]{#1}\bm{x}", "inline")
    assert fragment.count(r"\newcommand{\bm}") == 1


def test_microtex_fragment_strips_equation_metadata():
    fragment = _microtex_fragment(r"a+b\label{eq:x}\notag\eqno(2.3)", "display")
    assert "\\label" not in fragment
    assert "\\notag" not in fragment
    assert "\\eqno" not in fragment
    assert r"\displaystyle{a+b}" in fragment


def test_microtex_fragment_keeps_box_after_eqno():
    fragment = _microtex_fragment(r"a\eqno\Box", "display")
    assert "\\eqno" not in fragment
    assert "\\Box" in fragment


def test_microtex_preview_and_exact_metrics(tmp_path, fake_microtex, fake_microtex_metrics):
    out = tmp_path / "formula.emf"
    result = MicroTexRenderer(
        microtex=str(fake_microtex),
        metrics_executable=str(fake_microtex_metrics),
        cache_dir=tmp_path / "cache",
    ).render(r"\frac{a+b}{c}", "inline", 12.0, out)
    assert out.exists()
    assert result.width_pt > 0
    assert result.height_pt > 0
    assert result.depth_pt == 12.0 * 0.18
    assert result.padding_pt > 0
    assert result.baseline_shift_half_points == -round((result.depth_pt + result.padding_pt) * 2.0)
    assert emf_size_points(out)[0] == result.width_pt


def test_microtex_preview_fallback_depth(tmp_path, fake_microtex):
    out = tmp_path / "formula.emf"
    result = MicroTexRenderer(
        microtex=str(fake_microtex),
        metrics_executable=None,
        fallback_depth_ratio=0.2,
    ).render(r"x_i", "inline", 10.0, out)
    assert result.depth_pt == 2.0


def test_native_preview_does_not_require_inkscape(tmp_path, fake_microtex):
    out = tmp_path / "formula.emf"
    result = MicroTexRenderer(
        microtex=str(fake_microtex),
        inkscape="missing-inkscape",
        inkscape_fallback=False,
    ).render(r"x_i", "inline", 10.0, out)
    assert result.preview_renderer == "native_emf"
    assert result.preview_fallback is False
    assert out.exists()


def test_native_failure_uses_inkscape_fallback(tmp_path, fake_microtex):
    out = tmp_path / "formula.emf"
    renderer = MicroTexRenderer(
        microtex=str(fake_microtex),
        inkscape="missing-inkscape",
        cache_dir=tmp_path / "cache",
    )

    class FailingNative:
        def convert(self, svg_path: str | Path, emf_path: str | Path) -> tuple[float, float]:
            raise NativeEmfError("unsupported SVG element: text")

    class FakeInkscape:
        def __init__(self) -> None:
            self.calls = 0

        def convert(self, svg_path: str | Path, emf_path: str | Path) -> tuple[float, float]:
            self.calls += 1
            return NativeEmfConverter().convert(svg_path, emf_path)

    fallback = FakeInkscape()
    renderer.converter.native = FailingNative()
    renderer.converter._inkscape = fallback
    result = renderer.render(r"x_i", "inline", 10.0, out)

    assert result.preview_renderer == "inkscape"
    assert result.preview_fallback is True
    assert result.preview_fallback_reason == "native_emf_render_failed"
    assert fallback.calls == 1


def test_fallback_cache_keeps_native_retryable(tmp_path, fake_microtex):
    cache = tmp_path / "cache"

    class FailingNative:
        def convert(self, svg_path: str | Path, emf_path: str | Path) -> tuple[float, float]:
            raise NativeEmfError("unsupported SVG element: text")

    class FakeInkscape:
        def __init__(self) -> None:
            self.calls = 0

        def convert(self, svg_path: str | Path, emf_path: str | Path) -> tuple[float, float]:
            self.calls += 1
            return NativeEmfConverter().convert(svg_path, emf_path)

    first = MicroTexRenderer(microtex=str(fake_microtex), cache_dir=cache)
    first_fallback = FakeInkscape()
    first.converter.native = FailingNative()
    first.converter._inkscape = first_fallback
    first.render(r"x_i", "inline", 10.0, tmp_path / "first.emf")

    second = MicroTexRenderer(
        microtex=str(fake_microtex),
        inkscape="missing-inkscape",
        cache_dir=cache,
    )
    second_fallback = FakeInkscape()
    second.converter.native = FailingNative()
    second.converter._inkscape = second_fallback
    result = second.render(r"x_i", "inline", 10.0, tmp_path / "second.emf")

    assert result.preview_fallback is True
    assert first_fallback.calls == 1
    assert second_fallback.calls == 0


@pytest.mark.skipif(
    not all(shutil.which(name) for name in ("pdflatex", "pdfcrop", "inkscape")),
    reason="pdflatex, pdfcrop and inkscape are required for the pdflatex preview test",
)
def test_pdflatex_preview_handles_bm_without_bm_package(tmp_path):
    out = tmp_path / "formula.emf"
    result = PdfLatexRenderer().render(
        r"\bm\Sigma=0.1\textbf{\textit{I}}",
        "inline",
        12.0,
        out,
        preamble="\\usepackage{amsmath}\n\\usepackage{amssymb}",
    )
    assert out.exists()
    assert result.formula_engine == "pdflatex"
    assert result.preview_renderer == "inkscape"
    assert result.width_pt > 0
    assert result.height_pt > 0
    assert result.depth_pt >= 0


def test_missing_package_parser():
    output = (
        "! LaTeX Error: File `foo.sty' not found.\n"
        "! I can't find file `bar.cls'.\n"
        "! LaTeX Error: File `foo.sty' not found.\n"
    )
    assert PdfLatexRenderer._missing_packages(output) == ["foo", "bar"]


def test_missing_package_aliases():
    output = (
        "! LaTeX Error: File `dsfont.sty' not found.\n"
        "! LaTeX Error: File `subcaption.sty' not found.\n"
        "! LaTeX Error: File `bm.sty' not found.\n"
        "! LaTeX Error: File `ifpdf.sty' not found.\n"
    )
    assert PdfLatexRenderer._missing_packages(output) == [
        "doublestroke",
        "caption",
        "tools",
        "iftex",
    ]


@pytest.mark.skipif(
    not all(shutil.which(name) for name in ("pdflatex", "pdfcrop", "inkscape")),
    reason="pdflatex, pdfcrop and inkscape are required for the pdflatex preview test",
)
def test_pdflatex_uses_tex_package_dir(tmp_path):
    package_dir = tmp_path / "tex-packages"
    package_dir.mkdir()
    (package_dir / "mypkg.sty").write_text(
        "\\newcommand{\\hello}{H}\n",
        encoding="utf-8",
    )
    out = tmp_path / "formula.emf"
    result = PdfLatexRenderer(tex_package_dirs=[package_dir]).render(
        r"\hello",
        "inline",
        12.0,
        out,
        preamble="\\usepackage{amsmath}\n\\usepackage{mypkg}",
    )
    assert out.exists()
    assert result.width_pt > 0


def test_install_missing_packages_invokes_tlmgr(tmp_path):
    def fake_exe(name: str) -> str:
        path = tmp_path / name
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(0o755)
        return str(path)

    args_file = tmp_path / "args.txt"
    tlmgr = tmp_path / "tlmgr"
    tlmgr.write_text(
        "#!/usr/bin/env python3\n"
        "import pathlib, sys\n"
        f"pathlib.Path({str(args_file)!r}).write_text('\\n'.join(sys.argv[1:]))\n",
        encoding="utf-8",
    )
    tlmgr.chmod(0o755)

    renderer = PdfLatexRenderer(
        pdflatex=fake_exe("pdflatex"),
        pdfcrop=fake_exe("pdfcrop"),
        inkscape=fake_exe("inkscape"),
        tlmgr=str(tlmgr),
        install_missing_packages=True,
    )
    assert renderer._install_missing(["foo", "bar"]) is True
    assert args_file.read_text(encoding="utf-8").splitlines() == ["install", "foo", "bar"]
    assert renderer._install_missing(["foo"]) is False
