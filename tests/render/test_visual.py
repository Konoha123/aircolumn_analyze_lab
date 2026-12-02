"""视觉回归（04 第 8 节）：两样本 × 四图 × 默认显示配置，dpi=100，compare_images tol=1.0；基线按生成字体分目录（DEC-56）。"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from matplotlib.testing.compare import compare_images, make_test_filename

from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.result import FIGURE_IDS
from aircloumn_analyze.render import figure_to_bytes, render_figure
from aircloumn_analyze.render.style import DisplayConfig, resolve_font

BASELINES = Path(__file__).resolve().parent / "baselines"
DIFF_DIR = Path(__file__).resolve().parents[2] / "outputs" / "visual_diff"
STATIONS = {"sounding_48839": "48839", "sounding_45004": "45004"}
TOLERANCE = 1.0
FAILED_DIFF = "failed-diff"


def font_tag(family: str) -> str:
    """字体目录名：matplotlib 字体族名小写、空格换 `-`（04 第 8 节）。"""
    return family.lower().replace(" ", "-")


def _baseline_path(figure_id: str, station: str) -> Path:
    return BASELINES / font_tag(resolve_font().family) / f"{figure_id}__{station}__zh__ms.png"


def test_font_tag() -> None:
    assert font_tag("Noto Sans CJK SC") == "noto-sans-cjk-sc"
    assert font_tag("Microsoft YaHei") == "microsoft-yahei"
    assert font_tag("AR PL UMing CN") == "ar-pl-uming-cn"


def test_baseline_path_follows_resolved_font(monkeypatch: pytest.MonkeyPatch) -> None:
    """DEC-56：基线目录随 resolve_font() 的族名变化；每种字体各自比对，不跨字体。"""
    import sys

    from aircloumn_analyze.render.style import FontResolution

    module = sys.modules[__name__]
    monkeypatch.setattr(module, "resolve_font", lambda: FontResolution(family="Microsoft YaHei", cjk_available=True))
    assert _baseline_path("skewt", "45004") == BASELINES / "microsoft-yahei" / "skewt__45004__zh__ms.png"
    monkeypatch.setattr(module, "resolve_font", lambda: FontResolution(family="Noto Sans CJK SC", cjk_available=True))
    assert _baseline_path("skewt", "45004").parent.name == "noto-sans-cjk-sc"
    assert _baseline_path("skewt", "45004").exists()


def publish_diff(actual: Path, target: Path) -> Path:
    """把 compare_images 写在 actual 旁边的差异图移到 target 并返回 target（路径由 make_test_filename 推导，不用其返回值；DEC-58）。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    Path(make_test_filename(str(actual), FAILED_DIFF)).replace(target)
    return target


def test_publish_diff_moves_failed_diff_image(tmp_path: Path) -> None:
    actual = tmp_path / "skewt__45004.png"
    actual.write_bytes(b"\x89PNG\r\n\x1a\n")
    diff = tmp_path / "skewt__45004-failed-diff.png"
    diff.write_bytes(b"diff")
    target = tmp_path / "visual_diff" / "skewt__45004.png"
    assert publish_diff(actual, target) == target
    assert target.read_bytes() == b"diff" and not diff.exists()


@pytest.mark.visual
@pytest.mark.parametrize("figure_id", FIGURE_IDS)
@pytest.mark.parametrize("sample", sorted(STATIONS))
def test_visual_baseline(sample: str, figure_id: str, request, tmp_path: Path) -> None:
    station = STATIONS[sample]
    sounding = request.getfixturevalue(sample)
    fig = render_figure(figure_id, sounding, analyze(sounding), DisplayConfig(dpi=100))
    actual = tmp_path / f"{figure_id}__{station}.png"
    actual.write_bytes(figure_to_bytes(fig, "png"))
    plt.close(fig)

    baseline = _baseline_path(figure_id, station)
    regenerate = request.config.getoption("--regenerate-baselines")
    if regenerate or not baseline.exists():
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_bytes(actual.read_bytes())
        if not regenerate:
            pytest.fail(f"基线缺失（字体目录 {baseline.parent.name}），已生成 {baseline.relative_to(BASELINES)}；请人工目检后提交")
        return

    if compare_images(str(baseline), str(actual), tol=TOLERANCE) is not None:
        target = publish_diff(actual, DIFF_DIR / f"{figure_id}__{station}.png")
        pytest.fail(f"视觉基线不一致，差异图见 {target}；确认无误后用 --regenerate-baselines 更新")
