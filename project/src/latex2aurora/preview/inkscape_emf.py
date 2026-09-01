from __future__ import annotations

import subprocess
from pathlib import Path

from ..pandoc.runner import require_executable
from .emf import emf_size_points


class InkscapeEmfConverter:
    """Convert an SVG preview to EMF with Inkscape."""

    name = "inkscape"

    def __init__(self, inkscape: str = "inkscape") -> None:
        self.inkscape = require_executable(inkscape)

    def convert(self, svg_path: str | Path, emf_path: str | Path) -> tuple[float, float]:
        svg_path = Path(svg_path)
        emf_path = Path(emf_path)
        emf_path.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [
                self.inkscape,
                str(svg_path),
                "--export-type=emf",
                f"--export-filename={emf_path}",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0 or not emf_path.exists():
            raise RuntimeError("Inkscape SVG->EMF conversion failed:\n" + result.stdout[-6000:])
        return emf_size_points(emf_path)


# Keep the old public name working for callers of the v0.2 package.
SvgToEmfConverter = InkscapeEmfConverter
