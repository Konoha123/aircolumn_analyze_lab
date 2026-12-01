"""api.rendering：进程内渲染锁与图片缓存（03 第 7 节；06 第 2.2–2.3 节）。"""

from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict

import matplotlib.pyplot as plt

from aircloumn_analyze.core.model import Sounding
from aircloumn_analyze.core.result import AnalysisResult
from aircloumn_analyze.render import figure_to_bytes, render_figure
from aircloumn_analyze.render.style import DisplayConfig

RENDER_LOCK = threading.Lock()
MEDIA_TYPES = {"png": "image/png", "svg": "image/svg+xml", "pdf": "application/pdf"}


def render_bytes(figure_id: str, sounding: Sounding, result: AnalysisResult, display: DisplayConfig) -> bytes:
    """matplotlib 非线程安全：所有渲染在进程内锁中串行执行。"""
    with RENDER_LOCK:
        fig = render_figure(figure_id, sounding, result, display)
        try:
            return figure_to_bytes(fig, display.figure_format)
        finally:
            plt.close(fig)


class AnalysisCache:
    """已分析探空的短期缓存：LRU + TTL（默认 50 条 / 600 s）。"""

    def __init__(self, max_entries: int = 50, ttl_seconds: float = 600.0) -> None:
        self._entries: OrderedDict[str, tuple[float, Sounding, AnalysisResult]] = OrderedDict()
        self._max_entries = max_entries
        self._ttl = ttl_seconds
        self._lock = threading.Lock()

    def put(self, sounding: Sounding, result: AnalysisResult) -> str:
        key = secrets.token_urlsafe(16)
        with self._lock:
            self._entries[key] = (time.monotonic() + self._ttl, sounding, result)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        return key

    def get(self, key: str) -> tuple[Sounding, AnalysisResult] | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires, sounding, result = entry
            if expires < time.monotonic():
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return sounding, result

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
