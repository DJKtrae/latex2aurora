import json

import pytest

from latex2aurora import cli, doctor, mcp_server


def test_find_executable_explicit_and_missing_relative(tmp_path, monkeypatch):
    tool = tmp_path / "mytool"
    tool.write_text("#!/bin/sh\n", encoding="utf-8")
    tool.chmod(0o755)
    assert doctor.find_executable(str(tool)) == str(tool.resolve())

    # A path containing a directory separator must NOT fall back to system dirs.
    monkeypatch.setattr(doctor.shutil, "which", lambda _name: None)
    assert doctor.find_executable("./pandoc", system="windows") is None
    assert doctor.find_executable("subdir/pandoc", system="linux") is None


def test_find_executable_from_path_and_os_default_dirs(tmp_path, monkeypatch):
    on_path = tmp_path / "bin" / "pandoc"
    on_path.parent.mkdir()
    on_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        doctor.shutil,
        "which",
        lambda name: str(on_path) if name == "pandoc" else None,
    )
    assert doctor.find_executable("pandoc") == str(on_path)

    # Simulate Windows default install dir when not on PATH.
    win_pandoc_dir = tmp_path / "LocalAppData" / "Pandoc"
    win_pandoc_dir.mkdir(parents=True)
    win_pandoc = win_pandoc_dir / "pandoc.exe"
    win_pandoc.write_text("", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    monkeypatch.setattr(doctor.shutil, "which", lambda _name: None)

    assert doctor.find_executable("pandoc", system="windows") == str(win_pandoc.resolve())


def test_check_toolchain_readiness_and_windows_hints(monkeypatch):
    available = {"pandoc": "/usr/bin/pandoc"}

    monkeypatch.setattr(
        doctor,
        "program_info",
        lambda name, system=None: (
            {"found": True, "path": available[name], "version": "pandoc 3.1"}
            if name in available
            else {"found": False, "path": None, "version": None}
        ),
    )

    info = doctor.check_toolchain(system="windows")
    assert info["ok"] is True
    assert info["readiness"]["omml"] is True
    assert info["readiness"]["pdflatex"] is False
    assert info["readiness"]["microtex"] is False
    joined_hints = "\n".join(info["hints"])
    assert "Inkscape" in joined_hints
    assert "TinyTeX" in joined_hints
    assert "StrawberryPerl" in joined_hints


def test_cli_doctor_json_and_exit_codes(monkeypatch, capsys):
    ready_payload = {
        "ok": True,
        "python": "3.12.0",
        "platform": "Linux",
        "programs": {"pandoc": {"found": True, "path": "/usr/bin/pandoc", "version": "3.1"}},
        "microtex_vendored": {"found": False, "path": None},
        "readiness": {"omml": True, "pdflatex": True, "microtex": False},
        "hints": [],
    }
    monkeypatch.setattr(cli, "check_toolchain", lambda vendored_microtex=None: ready_payload)

    rc = cli.main(["--doctor", "--json"])
    assert rc == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["readiness"]["pdflatex"] is True

    not_ready_payload = {
        **ready_payload,
        "readiness": {"omml": True, "pdflatex": False, "microtex": False},
        "hints": ["Install Inkscape"],
    }
    monkeypatch.setattr(cli, "check_toolchain", lambda vendored_microtex=None: not_ready_payload)

    rc_missing = cli.main(["--doctor"])
    assert rc_missing == 1
    text = capsys.readouterr().out
    assert "NOT READY" in text
    assert "Install Inkscape" in text


def test_cli_requires_input_without_doctor():
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == 2


def test_mcp_check_environment_includes_readiness_and_hints():
    result = mcp_server.check_environment()
    assert result["ok"] is True
    assert "readiness" in result
    assert "hints" in result
    assert "perl" in result["programs"]
