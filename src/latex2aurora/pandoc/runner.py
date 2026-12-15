from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from ..doctor import find_executable


def require_executable(name_or_path: str) -> str:
    found = find_executable(name_or_path)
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


_FIGURE = re.compile(r"^[ \t]*\\begin\{figure\*?\}.*?^[ \t]*\\end\{figure\*?\}", re.M | re.S)
_SUBFIGURE = re.compile(
    r"^[ \t]*\\subfigure\[(.+?)\]\{(\\includegraphics(?:\[[^\]\n]*\])?\{[^{}\n]+\})\}[ \t]*$",
    re.M,
)
_IMAGE = re.compile(r"^([ \t]*)\\includegraphics(?:\[[^\]\n]*\])?\{([\w./ -]+\.(?:pdf|png|jpe?g))\}[ \t]*$", re.M | re.I)


def _paper_input(path: Path) -> tuple[str, bytes | None]:
    """Use the same expanded figures for Pandoc's AST and DOCX passes."""
    if path.suffix.lower() != ".tex":
        return str(path), None
    source = path.read_text(encoding="utf-8-sig")

    def figure(block: re.Match) -> str:
        captions = []

        def expand(m: re.Match) -> str:
            captions.append(m[1])
            return m[2]

        def image(m: re.Match) -> str:
            name = m[2]
            if (path.parent / name).is_file() or Path(name).is_file():
                return m[0]
            return r"\textit{[Image unavailable: " + name.replace("_", r"\_") + "]}"

        body = _SUBFIGURE.sub(expand, block[0])
        if r"\graphicspath" not in source and r"\newcommand" not in body:
            body = _IMAGE.sub(image, body)
        # Keep subcaptions outside Figure: Pandoc stores its main caption
        # before the body in JSON, but writes it after the body in Word.
        for i, caption in enumerate(captions):
            body += "\n\n(" + chr(97 + i) + ") " + caption + "\n"
        return body

    expanded = _FIGURE.sub(figure, source)
    if expanded == source:
        return str(path), None
    return "-", expanded.encode("utf-8")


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
        source, data = _paper_input(input_path)
        result = subprocess.run(
            [self.executable, source, "--from", fmt, "--to", "json"],
            check=True,
            input=data,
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
        source, data = _paper_input(input_path)
        cmd = [
            self.executable,
            source,
            "--from",
            fmt,
            "--to",
            "docx",
            "--output",
            str(output_path),
        ]
        if data is not None:
            cmd.extend(["--resource-path", os.pathsep.join([str(input_path.resolve().parent), "."])])
        if reference_doc is not None:
            cmd.extend(["--reference-doc", str(reference_doc)])
        subprocess.run(cmd, input=data, check=True)
        return output_path
