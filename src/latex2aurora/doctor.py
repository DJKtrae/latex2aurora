from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

_ENV_VAR_RE = re.compile(r"%([^%]+)%")

_PROBE_TOOLS = (
    "pandoc",
    "pdflatex",
    "pdfcrop",
    "kpsewhich",
    "tlmgr",
    "inkscape",
    "perl",
    "LaTeX",
)

_TEX_TOOLS = frozenset({"pdflatex", "pdfcrop", "tlmgr", "kpsewhich"})


def _is_bare_command(name_or_path: str) -> bool:
    return (
        bool(name_or_path)
        and "/" not in name_or_path
        and "\\" not in name_or_path
        and Path(name_or_path).name == name_or_path
    )


def _expand_dir(raw: str) -> Path | None:
    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in os.environ:
            return os.environ[name]
        # Windows env vars are case-insensitive; support lookup if tested on POSIX.
        upper = name.upper()
        for key, value in os.environ.items():
            if key.upper() == upper:
                return value
        return match.group(0)

    expanded = _ENV_VAR_RE.sub(_replace, raw)
    if "%" in expanded:
        return None
    return Path(expanded).expanduser()


def _windows_candidate_dirs(name: str) -> list[Path]:
    key = name.lower()
    raw_dirs: list[str] = []
    if key == "pandoc":
        raw_dirs.extend(
            [
                "%LOCALAPPDATA%/Pandoc",
                "%PROGRAMFILES%/Pandoc",
            ]
        )
    elif key == "inkscape":
        raw_dirs.extend(
            [
                "%PROGRAMFILES%/Inkscape/bin",
                "%PROGRAMFILES(X86)%/Inkscape/bin",
                "%LOCALAPPDATA%/Programs/Inkscape/bin",
            ]
        )
    elif key in _TEX_TOOLS:
        raw_dirs.extend(
            [
                "%APPDATA%/TinyTeX/bin/windows",
                "%APPDATA%/TinyTeX/bin/win32",
                "%LOCALAPPDATA%/Programs/MiKTeX/miktex/bin/x64",
                "%PROGRAMFILES%/MiKTeX/miktex/bin/x64",
            ]
        )
    elif key == "perl":
        raw_dirs.extend(
            [
                "C:/Strawberry/perl/bin",
                "%LOCALAPPDATA%/Programs/Strawberry/perl/bin",
            ]
        )

    dirs = [path for raw in raw_dirs if (path := _expand_dir(raw)) is not None]
    if key in _TEX_TOOLS:
        texlive_root = Path("C:/texlive")
        if texlive_root.is_dir():
            for match in sorted(texlive_root.glob("*/bin/windows"), reverse=True):
                dirs.append(match)
    return dirs


def _darwin_candidate_dirs(name: str) -> list[Path]:
    key = name.lower()
    dirs: list[Path] = []
    if key == "inkscape":
        dirs.append(Path("/Applications/Inkscape.app/Contents/MacOS"))
    if key in {"pandoc", "inkscape", "perl"} or key in _TEX_TOOLS:
        dirs.extend(
            [
                Path("/opt/homebrew/bin"),
                Path("/usr/local/bin"),
                Path("/Library/TeX/texbin"),
                Path("~/Library/TinyTeX/bin/universal-darwin").expanduser(),
            ]
        )
    return dirs


def _linux_candidate_dirs(name: str) -> list[Path]:
    key = name.lower()
    dirs: list[Path] = []
    if key in _TEX_TOOLS:
        dirs.extend(
            [
                Path("~/.TinyTeX/bin/x86_64-linux").expanduser(),
                Path("~/.TinyTeX/bin/aarch64-linux").expanduser(),
                Path("~/.local/bin").expanduser(),
            ]
        )
    elif key in {"pandoc", "inkscape"}:
        dirs.append(Path("~/.local/bin").expanduser())
    return dirs


def _candidate_dirs(name: str, os_name: str) -> list[Path]:
    if os_name == "windows":
        return _windows_candidate_dirs(name)
    if os_name == "darwin":
        return _darwin_candidate_dirs(name)
    if os_name == "linux":
        return _linux_candidate_dirs(name)
    return []


def _candidate_filenames(name: str, os_name: str) -> tuple[str, ...]:
    if os_name != "windows":
        return (name,)
    suffix = Path(name).suffix.lower()
    if suffix in {".exe", ".bat", ".cmd"}:
        return (name,)
    return (f"{name}.exe", f"{name}.bat", f"{name}.cmd")


def find_executable(name_or_path: str, *, system: str | None = None) -> str | None:
    """Resolve an executable path via explicit path, PATH, or OS default install dirs."""
    candidate = Path(name_or_path).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())

    found = shutil.which(name_or_path)
    if found:
        return found

    if not _is_bare_command(name_or_path):
        return None

    os_name = (system or platform.system()).lower()
    filenames = _candidate_filenames(name_or_path, os_name)
    for directory in _candidate_dirs(name_or_path, os_name):
        for filename in filenames:
            probe = directory / filename
            if probe.is_file():
                return str(probe.resolve())
    return None


def program_info(executable: str, *, system: str | None = None) -> dict[str, Any]:
    """Probe an executable's availability, resolved path, and first version line."""
    path = find_executable(executable, system=system)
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
        for line in (result.stdout or "").splitlines():
            stripped = line.strip()
            if stripped:
                version = stripped
                break
    except Exception:
        pass
    return {"found": True, "path": path, "version": version}


def install_hints(programs: dict[str, dict[str, Any]], *, system: str | None = None) -> list[str]:
    """Return actionable OS-specific install commands for missing toolchain dependencies."""
    os_name = (system or platform.system()).lower()
    missing = {name for name, info in programs.items() if not info.get("found")}
    hints: list[str] = []

    if os_name == "windows":
        if "pandoc" in missing:
            hints.append("Install Pandoc: winget install JohnMacFarlane.Pandoc")
        if "inkscape" in missing:
            hints.append("Install Inkscape: winget install Inkscape.Inkscape")
        if "pdflatex" in missing or "pdfcrop" in missing:
            hints.append(
                'Install TinyTeX (in PowerShell): iwr "https://yihui.org/tinytex/install-bin-windows.bat" -OutFile install-tinytex.bat; .\\install-tinytex.bat (or install MiKTeX)'
            )
        if "perl" in missing and ("pdfcrop" in missing or not programs.get("pdfcrop", {}).get("found")):
            hints.append(
                "Install Perl (required by pdfcrop on Windows): winget install StrawberryPerl.StrawberryPerl"
            )
        elif "perl" in missing:
            hints.append(
                "Optional: install Perl if pdfcrop fails on Windows: winget install StrawberryPerl.StrawberryPerl"
            )
    elif os_name == "darwin":
        brew_missing = [pkg for pkg in ("pandoc", "inkscape") if pkg in missing]
        if brew_missing:
            hints.append(f"Install via Homebrew: brew install {' '.join(brew_missing)}")
        if "pdflatex" in missing or "pdfcrop" in missing:
            hints.append(
                'Install TinyTeX: curl -fsSL "https://yihui.org/tinytex/install-bin-unix.sh" | sh  (or: brew install --cask mactex-no-gui)'
            )
    else:
        apt_missing = [pkg for pkg in ("pandoc", "inkscape") if pkg in missing]
        if apt_missing:
            hints.append(f"Install via apt (Ubuntu/Debian): sudo apt-get install -y {' '.join(apt_missing)}")
        if "pdflatex" in missing or "pdfcrop" in missing:
            hints.append(
                'Install TinyTeX: curl -fsSL "https://yihui.org/tinytex/install-bin-unix.sh" | sh  (or: sudo apt-get install -y texlive-latex-extra texlive-extra-utils)'
            )

    return hints


def check_toolchain(
    *,
    vendored_microtex: Path | None = None,
    system: str | None = None,
) -> dict[str, Any]:
    """Inspect all required and optional dependencies and compute mode readiness."""
    os_name = (system or platform.system()).lower()
    programs = {name: program_info(name, system=system) for name in _PROBE_TOOLS}
    readiness = {
        "omml": bool(programs["pandoc"]["found"]),
        "pdflatex": all(
            bool(programs[name]["found"])
            for name in ("pandoc", "pdflatex", "pdfcrop", "inkscape")
        ),
        "microtex": bool(programs["pandoc"]["found"])
        and (
            bool(programs["LaTeX"]["found"])
            or (vendored_microtex is not None and os_name == "linux")
        ),
    }
    return {
        "ok": True,
        "python": sys.version.splitlines()[0],
        "platform": platform.platform(),
        "programs": programs,
        "microtex_vendored": {
            "found": vendored_microtex is not None,
            "path": str(vendored_microtex) if vendored_microtex is not None else None,
        },
        "readiness": readiness,
        "hints": install_hints(programs, system=system),
    }


def format_doctor_report(info: dict[str, Any]) -> str:
    """Format toolchain check results as a readable CLI diagnostic report."""
    lines = [
        f"Python:   {info.get('python')}",
        f"Platform: {info.get('platform')}",
        "",
        "Toolchain:",
    ]
    for name, details in info.get("programs", {}).items():
        if details.get("found"):
            version = details.get("version") or "version unknown"
            lines.append(f"  [OK]      {name:<10} {details.get('path')} ({version})")
        else:
            lines.append(f"  [MISSING] {name:<10}")

    vendored = info.get("microtex_vendored", {})
    if vendored.get("found"):
        lines.append(f"  [OK]      {'microtex':<10} {vendored.get('path')} (vendored)")

    readiness = info.get("readiness", {})
    lines.extend(
        [
            "",
            "Readiness:",
            f"  Aurora (pdflatex): {'READY' if readiness.get('pdflatex') else 'NOT READY'}",
            f"  Word OMML:         {'READY' if readiness.get('omml') else 'NOT READY'}",
            f"  MicroTeX:          {'READY' if readiness.get('microtex') else 'NOT READY'}",
        ]
    )

    hints = info.get("hints") or []
    if hints:
        lines.append("")
        lines.append("Install hints:")
        for hint in hints:
            lines.append(f"  - {hint}")

    return "\n".join(lines)
