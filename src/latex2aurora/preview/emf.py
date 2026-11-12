from __future__ import annotations

import struct
from pathlib import Path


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


from .inkscape_emf import InkscapeEmfConverter as SvgToEmfConverter
