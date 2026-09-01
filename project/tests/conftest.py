from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture
def fake_microtex(tmp_path: Path) -> Path:
    script = tmp_path / "LaTeX"
    script.write_text(
        r'''#!/usr/bin/env python3
import sys
from pathlib import Path

opts = {}
for arg in sys.argv[1:]:
    if arg.startswith("-") and "=" in arg:
        k, v = arg.split("=", 1)
        opts[k] = v
out = Path(opts["-output"])
size = float(opts.get("-textsize", "12"))
width = max(24.0, size * 4.0)
height = max(12.0, size * 1.35)
out.write_text(
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}px" height="{height}px" viewBox="0 0 {width} {height}">'
    f'<rect x="0.5" y="0.5" width="{width-1}" height="{height-1}" fill="none" stroke="black"/>'
    '</svg>',
    encoding='utf-8',
)
''',
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | 0o111)
    (tmp_path / "res").mkdir()
    return script


@pytest.fixture
def fake_microtex_metrics(tmp_path: Path) -> Path:
    script = tmp_path / "microtex_metrics"
    script.write_text(
        r'''#!/usr/bin/env python3
import json
import sys
size = 12.0
for i, arg in enumerate(sys.argv):
    if arg == '--textsize' and i + 1 < len(sys.argv):
        size = float(sys.argv[i+1])
print(json.dumps({"width_pt": size*4, "height_pt": size*1.2, "depth_pt": size*0.18, "baseline_pt": size*1.02}))
''',
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | 0o111)
    return script
