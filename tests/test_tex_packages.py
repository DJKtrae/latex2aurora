from pathlib import Path

from latex2aurora.tex_packages import (
    check_packages,
    extract_packages,
    package_candidates,
    tlmgr_package_for,
)


def _fake_executable(path: Path, body: str) -> str:
    path.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def test_extract_packages_and_aliases():
    preamble = r"""
\usepackage{amsmath,amssymb}
\RequirePackage[foo]{bm}
% \usepackage{commented}
\usepackage{subcaption}
"""
    assert extract_packages(preamble) == ["amsmath", "amssymb", "bm", "subcaption"]
    assert package_candidates("doublestroke") == ("dsfont.sty",)
    assert tlmgr_package_for("bm") == "tools"
    assert tlmgr_package_for("slashbox") is None
    assert tlmgr_package_for("unknownpkg") == "unknownpkg"


def test_check_packages_statuses(tmp_path):
    kpsewhich = _fake_executable(
        tmp_path / "kpsewhich",
        """
import sys
if sys.argv[1] == "amsmath.sty":
    print("/tmp/amsmath.sty")
""",
    )
    tlmgr = _fake_executable(
        tmp_path / "tlmgr",
        """
import sys
if sys.argv[1:3] == ["info", "tools"]:
    print("tools")
    raise SystemExit(0)
raise SystemExit(1)
""",
    )

    statuses = check_packages(
        ["amsmath", "bm", "slashbox"],
        kpsewhich=kpsewhich,
        tlmgr=tlmgr,
    )
    by_name = {status.name: status for status in statuses}
    assert by_name["amsmath"].status == "installed"
    assert by_name["amsmath"].path == "/tmp/amsmath.sty"
    assert by_name["bm"].status == "auto_installable"
    assert by_name["bm"].tlmgr_package == "tools"
    assert by_name["slashbox"].status == "manual"
