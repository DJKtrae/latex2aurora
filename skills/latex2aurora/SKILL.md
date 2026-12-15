---
name: latex2aurora
description: Convert .tex and .md documents to Word (.docx) with editable Aurora Equation.Ribbit OLE formulas and EMF vector previews (or Word-native OMML), check local dependencies, handle missing TeX packages or custom macros, and verify the generated DOCX.
---

# latex2aurora Workflow

Use this skill when the user wants to convert a `.tex` or `.md` document into a Word `.docx` file with **editable Aurora formulas** (`Equation.Ribbit` OLE + EMF vector previews) or **Word-native OMML equations**, or troubleshoot missing LaTeX macros/packages in a conversion.

## 1. Choose the Right Mode

- **Formula format (`formula_format`)**:
  - `aurora` (default): embeds `Equation.Ribbit` OLE objects (editable by double-clicking in Windows Word when Aurora is installed) plus EMF vector previews (visible on any OS without Aurora).
  - `omml`: keeps Pandoc's Word-native equations. Use when the user explicitly wants native Word equations or lacks TeX/Inkscape (`pandoc` alone is sufficient).
- **Preview engine (`preview_engine`)**:
  - `pdflatex` (default, recommended): full LaTeX support, loads preamble, `.sty` packages, and custom macros (`\bm`, `\be`, `\RR`, etc.).
  - `microtex` (Linux x86_64 only): fast subset without TeX Live; never loads `.sty` or custom macros.

## 2. Choose Execution Channel

- **Preferred**: Call the `latex2aurora` MCP tools (`check_environment`, `check_packages`, `convert_document`, `install_tex_package`, `inspect_docx`, `inspect_aurora_ole`) if the MCP server is connected.
- **Fallback**: Run the `latex2aurora` CLI via shell commands.

## 3. Standard Conversion Workflow

### Step 1: Check Local Environment

- **MCP**: call `check_environment()`.
- **CLI**: run `latex2aurora --doctor --json`.
- Inspect `readiness`:
  - For `aurora` + `pdflatex`, `readiness.pdflatex` must be `true` (`pandoc`, `pdflatex`, `pdfcrop`, `inkscape`).
  - For `omml`, `readiness.omml` (`pandoc`) is enough.
- If `latex2aurora` is not installed yet, run `bash scripts/install-local.sh --install-skill` (Linux/macOS) or `powershell -ExecutionPolicy Bypass -File scripts\install-local.ps1 -InstallSkill` (Windows) from the repository root; if required dependencies are missing, report the exact install hints from `hints` (or the repository README) to the user and help install them after confirmation.

### Step 2: Preflight LaTeX Packages (for `aurora` + `pdflatex`)

- **MCP**: call `check_packages(input_path, preamble_file=..., macro_file=..., tex_package_dir=...)`.
- **CLI**: run `latex2aurora <input> --check-packages`.
- Handle missing packages by category:
  - `auto_installable`: pass `install_missing_packages=true` (MCP) or `--install-missing-packages` (CLI) if the user approves running `tlmgr install`.
  - `manual`: ask the user to provide the `.sty`/`.cls` file into `tex-packages/` (or upload via `install_tex_package`), or define custom commands in a `macros.tex` file and pass it via `macro_file` / `--macro-file`.

### Step 3: Convert the Document

- **MCP**: call `convert_document(...)`.
- **CLI**:
  ```bash
  latex2aurora paper.tex -o paper.docx --cache-dir .cache/formulas
  ```
- Pass `reference_doc` / `--reference-doc` if the user provides a Word style template.
- Pass `macro_file` / `--macro-file` to append extra `\newcommand` / `\def` definitions without replacing the document preamble.
- Use `cache_dir` / `--cache-dir` when iterating on large papers so already-rendered formulas are reused.

### Step 4: Mandatory Verification

Never assume conversion succeeded silently—individual failed formulas fall back to OMML so the document can still finish.

- **MCP**: call `inspect_docx(output_path)` (and check `failed_formulas` from `convert_document`).
- **CLI**: inspect `<output>.report.json` (`formula_count`, `preview_summary`, and any formula with `success == false`).
- Verify:
  - `ole_objects == ole_parts == emf_parts` (and matches `formula_count` when `failed == 0`).
  - `has_aurora_progid` is `true` for Aurora mode.

### Step 5: Recover from Failed Formulas

If `failed_formulas` is non-empty:
1. Read each item's `source_latex` and `reason`.
2. Common causes:
   - Undefined custom macro → add `\newcommand` / `\def` to `macros.tex` and rerun with `macro_file`.
   - Missing `.sty` package → enable `install_missing_packages` or place `.sty` in `tex-packages/`.
   - Broken math delimiter or unsupported TeX construct → fix the source expression or replace with standard LaTeX math, then rerun.

### Step 6: Report Clearly to the User

Summarize:
- Output `.docx` path and `.report.json` path.
- Total formulas, succeeded OLE/EMF count, and any remaining failed formulas (with reasons).
- Reminder: EMF previews render directly in Word on any OS; double-clicking a formula to edit requires Aurora (`Equation.Ribbit`) installed on Windows.
