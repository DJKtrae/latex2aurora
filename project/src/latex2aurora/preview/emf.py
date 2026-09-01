from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path

from ..pandoc.runner import require_executable


def emf_size_points(path: str | Path) -> tuple[float, float]:
    """Read EMF rclFrame (0.01 mm units) and return physical width/height in points."""
    data = Path(path).read_bytes()
    if len(data) < 40:
        raise ValueError("EMF file is too small")
    record_type, header_size = struct.unpack_from("<II", data, 0)
    if record_type != 1 or header_size < 40:
        raise ValueError("not an EMF header")
    left, top, right, bottom = struct.unpack_from("<iiii", data, 24)
    width_001mm = right - left
    height_001mm = bottom - top
    if width_001mm <= 0 or height_001mm <= 0:
        raise ValueError("EMF frame has invalid physical dimensions")
    mm_to_pt = 72.0 / 25.4
    return width_001mm / 100.0 * mm_to_pt, height_001mm / 100.0 * mm_to_pt


class SvgToEmfConverter:
    """Convert an already-rendered SVG formula preview to vector EMF using Inkscape."""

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
