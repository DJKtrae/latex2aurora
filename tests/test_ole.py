from importlib.resources import files

from latex2aurora.aurora.ole import build_aurora_ole, inspect_aurora_ole
from latex2aurora.preamble import compact_preamble


def test_ole_roundtrip():
    template = files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()
    source = r"$\frac{a+b}{c}$"
    rebuilt = build_aurora_ole(template, source, font_size=12)
    info = inspect_aurora_ole(rebuilt)
    assert info.formula == source
    assert info.font_size == 12


def test_ole_with_large_preamble_fits_mini_stream():
    # A real-journal preamble (comments, journal glue, geometry, theorem
    # numbering) must not blow past the 4096-byte mini-stream cutoff once
    # compacted.  Regression for elsarticle-style papers.
    template = files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()
    preamble = (
        r"\usepackage{amsmath}" "\n"
        r"\usepackage{amssymb}" "\n"
        r"\usepackage{natbib}" "\n"
        r"\usepackage{amssymb,amsmath,graphicx,acronym,amsfonts,color,amsthm,bm}" "\n"
        r"\renewcommand{\theequation}{\arabic{section}.\arabic{equation}}" "\n"
        r"\newtheorem{lemma}{Lemma}[section]" "\n"
        r"\setlength{\textwidth}{480pt}" "\n"
        r"\def\x{\textbf{\textit{x}}}" "\n"
        r"\def\R{\mathbb{R}}" "\n"
        "% a comment line that must be dropped\n"
    )
    compact = compact_preamble(preamble)
    assert "natbib" not in compact
    assert "theequation" not in compact
    assert "newtheorem" not in compact
    assert "setlength" not in compact
    assert "%" not in compact
    assert r"\def\x" in compact and r"\def\R" in compact
    assert "bm" in compact and "graphicx" in compact

    rebuilt = build_aurora_ole(
        template, r"$\x^k + \R$", font_size=12, preamble=compact
    )
    info = inspect_aurora_ole(rebuilt)
    assert info.formula == r"$\x^k + \R$"
    assert info.preamble == compact


def test_ole_long_formula_uses_fat_storage():
    # Streams at/above the 4096-byte CFB mini-stream cutoff must live in regular
    # FAT sectors; a long formula + preamble must still round-trip.
    template = files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()
    preamble = compact_preamble(
        r"\usepackage{amsmath,amssymb,bm}" "\n"
        r"\def\x{\textbf{\textit{x}}}" "\n"
        + "".join(
            r"\providecommand{\macro%s}[1]{\left\lvert#1\right\rvert}" "\n" % i
            for i in range(120)
        )
    )
    formula = (
        r"$\sum_{i=1}^{m}\left(y_i - \x_i^\top w\right)^2 + \lambda\|\x\|^2"
        r" + \sum_{j=1}^{p}\left(\gamma_j \x_j + \beta_j\right)^{3/2}$"
    )
    rebuilt = build_aurora_ole(template, formula, font_size=12, preamble=preamble)
    assert len(rebuilt) > len(template)
    info = inspect_aurora_ole(rebuilt)
    assert info.formula == formula
    assert info.preamble == preamble
