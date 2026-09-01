from importlib.resources import files

from latex2aurora.aurora.ole import build_aurora_ole, inspect_aurora_ole


def test_ole_roundtrip():
    template = files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()
    source = r"$\frac{a+b}{c}$"
    rebuilt = build_aurora_ole(template, source, font_size=12)
    info = inspect_aurora_ole(rebuilt)
    assert info.formula == source
    assert info.font_size == 12


def test_ole_roundtrip_supports_long_formula():
    template = files("latex2aurora").joinpath("assets/aurora_template.bin").read_bytes()
    source = "$" + ("x" * 5000) + "$"
    rebuilt = build_aurora_ole(template, source, font_size=12)
    info = inspect_aurora_ole(rebuilt)
    assert info.formula == source
    assert len(rebuilt) > len(template)
