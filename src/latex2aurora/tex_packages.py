from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from .doctor import find_executable

_USEPACKAGE_RE = re.compile(
    r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"
)

# TeX package names are not always the same as the file or tlmgr package name.
_PACKAGE_FILES: dict[str, tuple[str, ...]] = {
    "bm": ("bm.sty",),
    "caption": ("caption.sty",),
    "doublestroke": ("dsfont.sty",),
    "dsfont": ("dsfont.sty",),
    "algpseudocode": ("algpseudocode.sty",),
    "amsthm": ("amsthm.sty",),
    "ifpdf": ("ifpdf.sty",),
    "lmodern": ("lmodern.sty",),
    "slashbox": ("slashbox.sty",),
    "subcaption": ("subcaption.sty",),
}

_PACKAGE_TO_TLMGR: dict[str, str | None] = {
    "amssymb": "amsfonts",
    "bm": "tools",
    "caption": "caption",
    "color": "graphics",
    "doublestroke": "doublestroke",
    "dsfont": "doublestroke",
    "graphicx": "graphics",
    "graphics": "graphics",
    "algpseudocode": "algorithmicx",
    "amsthm": "amscls",
    "ifpdf": "iftex",
    "lm": "lm",
    "lmodern": "lm",
    "slashbox": None,
    "subcaption": "caption",
}


@dataclass(frozen=True)
class PackageStatus:
    name: str
    status: str  # installed | auto_installable | manual
    path: str | None
    tlmgr_package: str | None


class MissingPackagesError(RuntimeError):
    def __init__(self, report: dict) -> None:
        self.report = report
        names = ", ".join(report.get("manual", []))
        super().__init__(f"missing manual TeX packages: {names}")


def extract_packages(preamble: str) -> list[str]:
    """Return \\usepackage / \\RequirePackage names in declaration order."""
    text = re.sub(r"(?<!\\)%.*$", "", preamble, flags=re.MULTILINE)
    packages: list[str] = []
    for match in _USEPACKAGE_RE.finditer(text):
        for name in match.group(1).split(","):
            name = name.strip()
            if name and name not in packages:
                packages.append(name)
    return packages


def package_candidates(name: str) -> tuple[str, ...]:
    return _PACKAGE_FILES.get(name, (f"{name}.sty", f"{name}.cls"))


def tlmgr_package_for(name: str) -> str | None:
    return _PACKAGE_TO_TLMGR.get(name, name)


def kpsewhich_executable(pdflatex: str | None = None) -> str | None:
    if pdflatex:
        base = Path(pdflatex).expanduser()
        for name in ("kpsewhich", "kpsewhich.exe"):
            sibling = base.with_name(name)
            if sibling.is_file():
                return str(sibling)
    return find_executable("kpsewhich")


def _texinputs(tex_package_dirs: tuple[Path, ...]) -> dict[str, str]:
    env = os.environ.copy()
    paths = [str(path.resolve()) + os.sep + "//" for path in tex_package_dirs if path.is_dir()]
    if paths:
        # Keep "." and the trailing default path; otherwise kpsewhich cannot
        # find the standard TeX tree (amsmath, amssymb, ...).
        env["TEXINPUTS"] = (
            os.pathsep.join([".", *paths]) + os.pathsep + env.get("TEXINPUTS", "")
        )
    return env


def check_packages(
    packages: list[str],
    *,
    kpsewhich: str | None = None,
    tlmgr: str | None = None,
    tex_package_dirs: tuple[Path, ...] = (),
    timeout: float = 10.0,
) -> list[PackageStatus]:
    """Best-effort preflight: installed, auto-installable, or manual."""
    env = _texinputs(tex_package_dirs)
    statuses: list[PackageStatus] = []
    for name in packages:
        found_path: str | None = None
        if kpsewhich:
            for candidate in package_candidates(name):
                result = subprocess.run(
                    [kpsewhich, candidate],
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                )
                path = result.stdout.strip()
                if result.returncode == 0 and path:
                    found_path = path
                    break
        if found_path is not None:
            statuses.append(PackageStatus(name, "installed", found_path, None))
            continue

        tlmgr_name = tlmgr_package_for(name)
        if tlmgr is None or tlmgr_name is None:
            statuses.append(PackageStatus(name, "manual", None, None))
            continue
        try:
            probe = subprocess.run(
                [tlmgr, "info", tlmgr_name, "--data", "name"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired):
            probe = None
        if probe is not None and probe.returncode == 0 and probe.stdout.strip():
            statuses.append(PackageStatus(name, "auto_installable", None, tlmgr_name))
        else:
            statuses.append(PackageStatus(name, "manual", None, tlmgr_name))
    return statuses


def package_report(statuses: list[PackageStatus], package_dir: Path | None) -> dict:
    return {
        "packages": [asdict(status) for status in statuses],
        "installed": [status.name for status in statuses if status.status == "installed"],
        "auto_installable": [
            status.name for status in statuses if status.status == "auto_installable"
        ],
        "manual": [status.name for status in statuses if status.status == "manual"],
        "package_dir": str(package_dir) if package_dir is not None else None,
    }
