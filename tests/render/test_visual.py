"""视觉回归（04 第 8 节）：两样本 × 四图 × 默认显示配置，dpi=100，compare_images tol=1.0。"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pytest
from matplotlib.testing.compare import compare_images

from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.result import FIGURE_IDS
from aircloumn_analyze.render import figure_to_bytes, render_figure
from aircloumn_analyze.render.style import DisplayConfig

BASELINES = Path(__file__).resolve().parent / "baselines"
DIFF_DIR = Path(__file__).resolve().parents[2] / "outputs" / "visual_diff"
STATIONS = {"sounding_48839": "48839", "sounding_45004": "45004"}
TOLERANCE = 1.0


def _baseline_path(figure_id: str, station: str) -> Path:
    return BASELINES / f"{figure_id}__{station}__zh__ms.png"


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
        BASELINES.mkdir(parents=True, exist_ok=True)
        baseline.write_bytes(actual.read_bytes())
        if not regenerate:
            pytest.fail(f"基线缺失，已生成 {baseline.name}；请人工目检后提交")
        return

    diff = compare_images(str(baseline), str(actual), tol=TOLERANCE)
    if isinstance(diff, str):
        DIFF_DIR.mkdir(parents=True, exist_ok=True)
        target = DIFF_DIR / f"{figure_id}__{station}.png"
        Path(diff).replace(target)
        pytest.fail(f"视觉基线不一致，差异图见 {target}；确认无误后用 --regenerate-baselines 更新")
