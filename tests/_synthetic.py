"""合成测试数据工具：从样本逐项注入 01 第 3.5–3.7 节的异常。"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from aircloumn_analyze.core import model
from aircloumn_analyze.io import load_sounding


def read_rows(path: Path) -> list[list[str]]:
    with path.open(newline="") as fh:
        return [row for row in csv.reader(fh)]


def to_csv(rows: list[list[str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def make_sounding(rows: list[list[str]], **kwargs) -> model.Sounding:
    return load_sounding(to_csv(rows), **kwargs)


def with_cell(rows: list[list[str]], row: int, column: str, value: str) -> list[list[str]]:
    """返回把第 `row` 行（1 为首条数据行）第 `column` 列改为 `value` 的副本。"""
    copy = [list(r) for r in rows]
    copy[row][copy[0].index(column)] = value
    return copy


def with_rows_removed(rows: list[list[str]], count: int) -> list[list[str]]:
    return [rows[0], *rows[1 : count + 1]]
