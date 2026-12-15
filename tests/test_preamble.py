from latex2aurora.preamble import compact_preamble, resolve_preamble


def test_tex_preamble_drops_journal_glue_but_keeps_math_packages(tmp_path):
    source = tmp_path / "paper.tex"
    source.write_text(
        "\\documentclass{elsarticle}\n"
        "\\usepackage{amsmath,bm}\n"
        "\\newcommand{\\RR}{\\mathbb{R}}\n"
        "\\biboptions{numbers,sort&compress}\n"
        "\\journal{Example Journal}\n"
        "\\begin{document}\n$x\\in\\RR$\n\\end{document}\n",
        encoding="utf-8",
    )

    preamble = resolve_preamble(source)
    assert "\\usepackage{amsmath,bm}" in preamble
    assert "\\newcommand{\\RR}" in preamble
    assert "\\biboptions" not in preamble
    assert "\\journal" not in preamble


def test_compact_preamble_keeps_bm_and_drops_non_math_packages():
    compact = compact_preamble(
        "\\usepackage{amsmath,bm,hyperref}\n"
        "\\biboptions{numbers}\n"
        "\\newcommand{\\RR}{\\mathbb{R}}"
    )
    assert "\\usepackage{amsmath,bm}" in compact
    assert "hyperref" not in compact
    assert "\\biboptions" not in compact
    assert "\\newcommand{\\RR}" in compact


def test_macro_file_appends_custom_symbols(tmp_path):
    source = tmp_path / "paper.tex"
    source.write_text(
        "\\documentclass{article}\n"
        "\\usepackage{amsmath}\n"
        "\\begin{document}\n$x$\n\\end{document}\n",
        encoding="utf-8",
    )
    macros = tmp_path / "macros.tex"
    macros.write_text("\\newcommand{\\mysym}{\\star}\n", encoding="utf-8")

    preamble = resolve_preamble(source, macro_file=macros)
    assert "\\usepackage{amsmath}" in preamble
    assert "\\newcommand{\\mysym}{\\star}" in preamble

def test_commented_class_does_not_hide_active_class(tmp_path):
    source = tmp_path / "paper.tex"
    source.write_text(
        "%\\documentclass{article}\n  \\documentclass[final]{elsarticle}\n"
        "\\usepackage{bm}\n\\begin{document}\n", encoding="utf-8"
    )
    preamble = resolve_preamble(source)
    assert "elsarticle" not in preamble
    assert "\\usepackage{bm}" in preamble
