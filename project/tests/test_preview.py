from latex2aurora.preview import MicroTexRenderer, emf_size_points


def test_microtex_preview_and_exact_metrics(tmp_path, fake_microtex, fake_microtex_metrics):
    out = tmp_path / "formula.emf"
    result = MicroTexRenderer(
        microtex=str(fake_microtex),
        metrics_executable=str(fake_microtex_metrics),
        cache_dir=tmp_path / "cache",
    ).render(r"\frac{a+b}{c}", "inline", 12.0, out)
    assert out.exists()
    assert result.width_pt > 0
    assert result.height_pt > 0
    assert result.depth_pt == 12.0 * 0.18
    assert emf_size_points(out)[0] == result.width_pt


def test_microtex_preview_fallback_depth(tmp_path, fake_microtex):
    out = tmp_path / "formula.emf"
    result = MicroTexRenderer(
        microtex=str(fake_microtex),
        metrics_executable=None,
        fallback_depth_ratio=0.2,
    ).render(r"x_i", "inline", 10.0, out)
    assert result.depth_pt == 2.0
