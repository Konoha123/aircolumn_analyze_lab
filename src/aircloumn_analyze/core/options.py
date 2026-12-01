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
    shear_layers_km: tuple[float, ...] = (1.0, 3.0, 6.0, 8.0)
    srh_layers_km: tuple[float, ...] = (1.0, 3.0)
    srw_layers_km: tuple[float, ...] = (1.0, 2.0, 6.0, 8.0)
    cin_top_hpa: float = 500.0

    def __post_init__(self) -> None:
        if self.storm_motion not in STORM_MOTIONS:
            raise ValueError(f"storm_motion 必须是 {STORM_MOTIONS} 之一，实际 {self.storm_motion!r}")
        if self.storm_motion == "user" and (self.storm_motion_u is None or self.storm_motion_v is None):
            raise ValueError("storm_motion='user' 时必须给出 storm_motion_u 与 storm_motion_v")

    def to_dict(self) -> dict[str, object]:
        return {
            "virtual_correction": self.virtual_correction,
            "ml_depth_hpa": self.ml_depth_hpa,
            "mu_depth_hpa": self.mu_depth_hpa,
            "pwat_top_hpa": self.pwat_top_hpa,
            "eil_cape_threshold": self.eil_cape_threshold,
            "eil_cin_threshold": self.eil_cin_threshold,
            "bunkers_deviation": self.bunkers_deviation,
            "storm_motion": self.storm_motion,
            "storm_motion_u": self.storm_motion_u,
            "storm_motion_v": self.storm_motion_v,
            "corfidi_low_top_km": self.corfidi_low_top_km,
            "corfidi_cloud_top_hpa": self.corfidi_cloud_top_hpa,
            "shear_layers_km": list(self.shear_layers_km),
            "srh_layers_km": list(self.srh_layers_km),
            "srw_layers_km": list(self.srw_layers_km),
            "cin_top_hpa": self.cin_top_hpa,
        }
