from latex2aurora.aurora.ole import DEFAULT_PREAMBLE
from latex2aurora.preview.emf import EmfRenderer, emf_size_points


def test_preview_and_metrics(tmp_path):
    out = tmp_path / "formula.emf"
    result = EmfRenderer(cache_dir=tmp_path / "cache").render(
        r"\frac{a+b}{c}", "inline", 12.0, out, preamble=DEFAULT_PREAMBLE
    )
    assert out.exists()
    assert result.width_pt > 0
    assert result.height_pt > 0
    assert result.depth_pt >= 0
    assert emf_size_points(out)[0] == result.width_pt
