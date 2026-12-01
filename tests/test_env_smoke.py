"""环境闸门（07 第 8 节）：依赖可导入、MetPy 数值抽检、Agg 后端可用。"""

from __future__ import annotations

import csv
import io
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt  # noqa: E402
import metpy.calc as mpcalc  # noqa: E402
import numpy as np  # noqa: E402
import pint  # noqa: E402
import pytest  # noqa: E402
import scipy  # noqa: E402
import xarray  # noqa: E402
from metpy.units import units  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "docs" / "example_csv" / "2026113000-48839.csv"
KAPPA = 0.2857142857


def _load_sample() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with SAMPLE.open(newline="") as fh:
        rows = list(csv.reader(fh))[1:]
    p = np.array([float(r[3]) for r in rows])
    t = np.array([float(r[5]) for r in rows])
    td = np.array([float(r[6]) for r in rows])
    return p, t, td


def _bolton_lcl(p_hpa: float, t_c: float, td_c: float) -> tuple[float, float]:
    tk = t_c + 273.15
    tdk = td_c + 273.15
    t_lcl_k = 1.0 / (1.0 / (tdk - 56.0) + math.log(tk / tdk) / 800.0) + 56.0
    return p_hpa * (t_lcl_k / tk) ** (1.0 / KAPPA), t_lcl_k - 273.15


def test_third_party_imports() -> None:
    for module in (np, matplotlib, plt, mpcalc, scipy, xarray, pint):
        assert module is not None
    assert matplotlib.get_backend().lower() == "agg"


@pytest.mark.parametrize(
    ("level", "expected_p", "expected_t"),
    [(0, 1004.6, 22.03), (1, 978.1, 20.94), (6, 842.4, 13.66)],
)
def test_lcl_matches_bolton_closed_form(level: int, expected_p: float, expected_t: float) -> None:
    p, t, td = _load_sample()
    p_lcl, t_lcl = mpcalc.lcl(p[level] * units.hPa, t[level] * units.degC, td[level] * units.degC)
    ref_p, ref_t = _bolton_lcl(p[level], t[level], td[level])
    assert abs(p_lcl.to("hPa").m - ref_p) <= 0.5
    assert abs(t_lcl.to("degC").m - ref_t) <= 0.05
    assert abs(p_lcl.to("hPa").m - expected_p) <= 0.5
    assert abs(t_lcl.to("degC").m - expected_t) <= 0.05


def test_surface_based_cape_cin_is_finite() -> None:
    p, t, td = _load_sample()
    pressure = p * units.hPa
    temperature = t * units.degC
    dewpoint = td * units.degC
    profile = mpcalc.parcel_profile(pressure, temperature[0], dewpoint[0]).to("degC")
    cape, cin = mpcalc.surface_based_cape_cin(pressure, temperature, dewpoint)
    assert np.isfinite(profile.m).all()
    assert np.isfinite(cape.to("J/kg").m)
    assert np.isfinite(cin.to("J/kg").m)
    assert cape.to("J/kg").m >= 0.0
    assert cin.to("J/kg").m <= 0.0


def test_agg_png_export() -> None:
    fig, ax = plt.subplots(figsize=(2, 2))
    ax.plot([0, 1], [0, 1])
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    assert buf.getvalue()[:8] == b"\x89PNG\r\n\x1a\n"
