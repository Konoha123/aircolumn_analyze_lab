"""core.options：分析选项（02 第 7 节）。"""

from __future__ import annotations

from dataclasses import dataclass

STORM_MOTIONS = ("bunkers_rm", "bunkers_lm", "corfidi_up", "corfidi_down", "user")


@dataclass(frozen=True)
class AnalysisOptions:
    """算法参数；全部指标口径见 02 与 docs/references/指标定义对照.md。"""

    virtual_correction: bool = True
    ml_depth_hpa: float = 100.0
    mu_depth_hpa: float = 300.0
    pwat_top_hpa: float | None = None
    eil_cape_threshold: float = 100.0
    eil_cin_threshold: float = -250.0
    bunkers_deviation: float = 7.5
    storm_motion: str = "bunkers_rm"
    storm_motion_u: float | None = None
    storm_motion_v: float | None = None
    corfidi_low_top_km: float = 1.5
    corfidi_cloud_top_hpa: float = 300.0
    cin_top_hpa: float = 500.0

    def __post_init__(self) -> None:
        if self.storm_motion not in STORM_MOTIONS:
            raise ValueError(f"storm_motion 必须是 {STORM_MOTIONS} 之一，实际 {self.storm_motion!r}")
        if self.storm_motion == "user" and (self.storm_motion_u is None or self.storm_motion_v is None):
            raise ValueError("storm_motion='user' 时必须给出 storm_motion_u 与 storm_motion_v")
