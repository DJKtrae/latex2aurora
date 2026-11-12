from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


def require_executable(name_or_path: str) -> str:
    candidate = Path(name_or_path)
    if candidate.is_file():
        return str(candidate.resolve())
    found = shutil.which(name_or_path)
    if not found:
        raise FileNotFoundError(f"required executable not found: {name_or_path}")
    return found


def input_format(path: str | Path) -> str:
    suffix = Path(path).suffix.lower()
    if suffix == ".tex":
        return "latex"
    if suffix in {".md", ".markdown"}:
        return "markdown"
    raise ValueError(f"unsupported input file extension: {suffix}")


class PandocRunner:
    def __init__(self, executable: str = "pandoc") -> None:
        self.executable = require_executable(executable)

    def version(self) -> str:
        result = subprocess.run(
            [self.executable, "--version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return result.stdout.splitlines()[0].strip()

    def read_ast(self, input_path: str | Path) -> dict:
        input_path = Path(input_path)
        fmt = input_format(input_path)
        result = subprocess.run(
            [self.executable, str(input_path), "--from", fmt, "--to", "json"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return json.loads(result.stdout.decode("utf-8"))

    def to_docx(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        reference_doc: str | Path | None = None,
    ) -> Path:
        input_path = Path(input_path)
        output_path = Path(output_path)
        fmt = input_format(input_path)
        cmd = [
            self.executable,
            str(input_path),
            "--from",
            fmt,
            "--to",
            "docx",
            "--output",
            str(output_path),
        ]
        if reference_doc is not None:
            cmd.extend(["--reference-doc", str(reference_doc)])
        subprocess.run(cmd, check=True)
        return output_path
