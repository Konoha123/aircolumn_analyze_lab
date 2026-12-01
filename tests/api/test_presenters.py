"""api.presenters：模型字段对等、线上对等与按名选取（AGENTS.md 第 13 节；DEC-41）。"""

from __future__ import annotations

import dataclasses

from pydantic import BaseModel

from aircloumn_analyze.api import schemas
from aircloumn_analyze.api.presenters import analyze_out
from aircloumn_analyze.api.schemas import FigureOut
from aircloumn_analyze.core import result as result_mod
from aircloumn_analyze.core.analyze import analyze
from aircloumn_analyze.core.result import JSONValue, Parcels
from tests.conftest import truncate_sounding

PAIRS: tuple[tuple[type, type[BaseModel]], ...] = (
    (result_mod.Value, schemas.ValueOut),
    (result_mod.SourceInfo, schemas.SourceOut),
    (result_mod.GroundInfo, schemas.GroundOut),
    (result_mod.ProfileStats, schemas.ProfileStatsOut),
    (result_mod.SurfaceValues, schemas.SurfaceOut),
    (result_mod.LevelValues, schemas.LevelOut),
    (result_mod.CclValues, schemas.CclOut),
    (result_mod.WarmNoseValues, schemas.WarmNoseOut),
    (result_mod.Levels, schemas.LevelsOut),
    (result_mod.ParcelValues, schemas.ParcelOut),
    (result_mod.Parcels, schemas.ParcelsOut),
    (result_mod.Indices, schemas.IndicesOut),
    (result_mod.VectorValues, schemas.VectorOut),
    (result_mod.SrhValues, schemas.SrhOut),
    (result_mod.EffectiveInflowLayerValues, schemas.EffectiveInflowLayerOut),
    (result_mod.Wind, schemas.WindOut),
    (result_mod.AnalysisOptions, schemas.OptionsOut),
    (result_mod.Warning, schemas.WarningOut),
)
WITHOUT_CORE_COUNTERPART = {"FigureOut", "StationOut", "StationBaseOut", "StationChangedOut", "StationSnapshotOut", "SnapshotCheckOut", "HealthOut", "ErrorDetailOut", "ErrorOut"}
FIGURES = [FigureOut(id=fid, url=f"/api/figures/key/{fid}.png", format="png") for fid in result_mod.FIGURE_IDS]


def _field_names(cls: type) -> set[str]:
    return {f.name for f in dataclasses.fields(cls)}


def test_nested_models_have_identical_fields() -> None:
    for core_cls, out_cls in PAIRS:
        assert _field_names(core_cls) == set(out_cls.model_fields), out_cls.__name__


def test_analyze_out_fields_equal_result_plus_figures() -> None:
    assert _field_names(result_mod.AnalysisResult) | {"figures"} == set(schemas.AnalyzeOut.model_fields)


def test_every_response_model_is_paired_or_listed() -> None:
    paired = {out_cls for _, out_cls in PAIRS} | {schemas.AnalyzeOut}
    for name, cls in vars(schemas).items():
        if isinstance(cls, type) and cls is not BaseModel and issubclass(cls, BaseModel) and name not in WITHOUT_CORE_COUNTERPART:
            assert cls in paired, name


def _assert_wire_parity(sounding) -> None:
    result = analyze(sounding)
    expected: dict[str, JSONValue] = result.to_dict()
    expected["figures"] = [f.model_dump() for f in FIGURES]
    assert analyze_out(result, FIGURES).model_dump() == expected


def test_wire_parity_48839(sounding_48839) -> None:
    _assert_wire_parity(sounding_48839)


def test_wire_parity_45004_without_lfc(sounding_45004) -> None:
    _assert_wire_parity(sounding_45004)


def test_wire_parity_shallow_profile(sounding_48839) -> None:
    _assert_wire_parity(truncate_sounding(sounding_48839, 550.0))


def test_parcels_items_and_by_name(sounding_48839) -> None:
    parcels: Parcels = analyze(sounding_48839).parcels
    assert [name for name, _ in parcels.items()] == ["sb", "ml", "mu"]
    assert parcels.by_name("sb") is parcels.sb
    assert parcels.by_name("ml") is parcels.ml
    assert parcels.by_name("mu") is parcels.mu
    assert parcels.by_name("unknown") is None
