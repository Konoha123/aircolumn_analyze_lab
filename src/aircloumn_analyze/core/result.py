"""core.result：AnalysisResult 与 JSON 序列化（03 第 5 节）。"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any

from aircloumn_analyze.core.model import Warning

SCHEMA_VERSION = "1.0"
STATUS_OK = "ok"
STATUS_UNAVAILABLE = "unavailable"
STATUS_NOT_APPLICABLE = "not_applicable"
FIGURE_IDS: tuple[str, ...] = ("skewt", "hodograph", "wind_profile", "indices_table")


@dataclass(frozen=True)
class Value:
    """一个带单位与状态的量：`{value, unit, status}`；非 ok 时 value 为 None。"""

    unit: str
    value: float | None = None
    status: str = STATUS_OK

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "unit": self.unit, "status": self.status}


def ok(value: float, unit: str) -> Value:
    number = float(value)
    if not math.isfinite(number):
        return unavailable(unit)
    return Value(unit=unit, value=number)


def unavailable(unit: str) -> Value:
    return Value(unit=unit, status=STATUS_UNAVAILABLE)


def not_applicable(unit: str) -> Value:
    return Value(unit=unit, status=STATUS_NOT_APPLICABLE)


@dataclass
class AnalysisResult:
    """analyze() 的输出；`to_dict()` 只含 JSON 原生类型且不含 NaN/Inf。"""

    source: dict[str, Any]
    ground: dict[str, Any]
    profile_stats: dict[str, Any]
    levels: dict[str, dict[str, Value]]
    parcels: dict[str, dict[str, Value]]
    indices: dict[str, Value]
    wind: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[Warning, ...] = ()

    @property
    def schema_version(self) -> str:
        return SCHEMA_VERSION

    @property
    def figures(self) -> list[str]:
        return list(FIGURE_IDS)

    def to_dict(self) -> dict[str, Any]:
        data = {
            "schema_version": self.schema_version,
            "source": self.source,
            "ground": self.ground,
            "profile_stats": self.profile_stats,
            "levels": {name: {key: value.to_dict() for key, value in group.items()} for name, group in self.levels.items()},
            "parcels": {name: {key: value.to_dict() for key, value in group.items()} for name, group in self.parcels.items()},
            "indices": {key: value.to_dict() for key, value in self.indices.items()},
            "wind": _to_plain(self.wind),
            "figures": self.figures,
            "options": self.options,
            "warnings": [
                {"code": w.code, "message": w.message, "level_index": w.level_index} for w in self.warnings
            ],
        }
        _check_json(data, "$")
        return data

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, allow_nan=False)


def _to_plain(node: Any) -> Any:
    """递归把 Value 转为 `{value, unit, status}`，dict/list 原样保留。"""
    if isinstance(node, Value):
        return node.to_dict()
    if isinstance(node, dict):
        return {key: _to_plain(child) for key, child in node.items()}
    if isinstance(node, (list, tuple)):
        return [_to_plain(child) for child in node]
    return node


def _check_json(node: Any, path: str) -> None:
    if isinstance(node, dict):
        for key, child in node.items():
            _check_json(child, f"{path}.{key}")
    elif isinstance(node, (list, tuple)):
        for i, child in enumerate(node):
            _check_json(child, f"{path}[{i}]")
    elif isinstance(node, float) and not math.isfinite(node):
        raise ValueError(f"{path} 含 NaN/Inf，AnalysisResult 不得包含非有限数")
