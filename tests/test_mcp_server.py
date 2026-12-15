import base64
import json

import pytest

pytest.importorskip("mcp")

from latex2aurora import mcp_server  # noqa: E402


def test_check_environment_returns_toolchain():
    result = mcp_server.check_environment()
    assert result["ok"] is True
    assert "pandoc" in result["programs"]
    assert "pdflatex" in result["programs"]
    assert "microtex_vendored" in result


def test_convert_document_omml_mode(tmp_path):
    output = tmp_path / "sample.docx"
    result = mcp_server.convert_document(
        input_path="tests/fixtures/sample.md",
        output_path=str(output),
        formula_format="omml",
    )
    assert result["ok"] is True
    assert result["formula_count"] == 2
    assert result["formula_format"] == "omml"
    assert output.exists()

    inspection = mcp_server.inspect_docx(str(output))
    assert inspection["ok"] is True
    assert inspection["ole_objects"] == 0
    assert inspection["omml_math"] > 0


def test_convert_document_microtex_aurora(tmp_path, fake_microtex, fake_microtex_metrics):
    output = tmp_path / "aurora.docx"
    result = mcp_server.convert_document(
        input_path="tests/fixtures/sample.md",
        output_path=str(output),
        preview_engine="microtex",
        microtex=str(fake_microtex),
        microtex_metrics=str(fake_microtex_metrics),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["ok"] is True
    assert result["formula_count"] == 2
    assert result["preview_summary"]["native_emf"] == 2

    inspection = mcp_server.inspect_docx(str(output))
    assert inspection["ok"] is True
    assert inspection["ole_objects"] == 2
    assert inspection["ole_parts"] == 2
    assert inspection["emf_parts"] == 2
    assert inspection["has_aurora_progid"] is True

    ole = mcp_server.inspect_aurora_ole(str(output))
    assert ole["ok"] is True
    assert ole["root_clsid"] == "EBA04E50-7AB8-457A-A960-A406C06A7B6C"
    assert ole["formula"] == "$x^2+y^2=z^2$"


def test_path_whitelist(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    source = allowed / "input.md"
    source.write_text("$x$", encoding="utf-8")
    outside = tmp_path / "outside.docx"
    monkeypatch.setenv("LATEX2AURORA_MCP_ALLOWED_ROOTS", str(allowed))

    result = mcp_server.convert_document(
        input_path=str(source),
        output_path=str(outside),
    )
    assert result["ok"] is False
    assert "outside" in result["error"].lower() or "allowed" in result["error"].lower()


def test_resources():
    readme = mcp_server.readme_resource()
    assert "latex2aurora" in readme
    schema = json.loads(mcp_server.config_schema_resource())
    names = {item["name"] for item in schema}
    assert "preview_engine" in names
    assert "formula_format" in names


def test_install_tex_package(tmp_path):
    payload = base64.b64encode(b"\\newcommand{\\hello}{H}\n").decode("ascii")
    result = mcp_server.install_tex_package(
        "mypkg.sty",
        payload,
        tex_package_dir=str(tmp_path),
    )
    assert result["ok"] is True
    assert (tmp_path / "mypkg.sty").read_bytes() == b"\\newcommand{\\hello}{H}\n"

    unsafe = mcp_server.install_tex_package(
        "../evil.sty",
        payload,
        tex_package_dir=str(tmp_path),
    )
    assert unsafe["ok"] is False


def test_check_packages_tool(tmp_path):
    source = tmp_path / "paper.tex"
    source.write_text(
        "\\documentclass{article}\n"
        "\\usepackage{amsmath}\n"
        "\\begin{document}\n$x$\n\\end{document}\n",
        encoding="utf-8",
    )
    result = mcp_server.check_packages_tool(str(source))
    assert result["ok"] is True
    assert any(item["name"] == "amsmath" for item in result["packages"])
