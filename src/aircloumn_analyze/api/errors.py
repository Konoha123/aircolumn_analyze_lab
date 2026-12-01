"""api.errors：统一错误体与异常映射（03 第 6 节；06 第 3 节）。"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from aircloumn_analyze import __version__
from aircloumn_analyze.api.options import OptionError
from aircloumn_analyze.api.schemas import ErrorDetailOut, ErrorOut, HealthOut
from aircloumn_analyze.core.model import DataValidationError, SoundingError
from aircloumn_analyze.io.sources.wyoming import WyomingError

KIND_TO_STATUS = {"timeout": 504, "rate_limited": 503, "not_found": 404}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Iterable[str] = ()) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.details = list(details)


def error_model(code: str, message: str, details: Iterable[str] = ()) -> ErrorOut:
    return ErrorOut(error=ErrorDetailOut(code=code, message=message, details=[str(d) for d in details]))


def error_response(status: int, code: str, message: str, details: Iterable[str] = ()) -> JSONResponse:
    return JSONResponse(status_code=status, content=error_model(code, message, details).model_dump())


def _wyoming(exc: WyomingError) -> JSONResponse:
    status = KIND_TO_STATUS.get(exc.kind, 502)
    code = {
        "timeout": "source_timeout",
        "rate_limited": "source_rate_limited",
        "not_found": "sounding_not_found",
        "unreachable": "source_unreachable",
    }.get(exc.kind, "source_unreachable")
    return error_response(status, code, str(exc))


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, str(exc), exc.details)

    @app.exception_handler(OptionError)
    async def _option_error(request: Request, exc: OptionError) -> JSONResponse:
        return error_response(422, "invalid_option", str(exc), [exc.name])

    @app.exception_handler(DataValidationError)
    async def _data_error(request: Request, exc: DataValidationError) -> JSONResponse:
        return error_response(422, "data_validation", f"CSV 校验失败：{exc}")

    @app.exception_handler(WyomingError)
    async def _wyoming_error(request: Request, exc: WyomingError) -> JSONResponse:
        return _wyoming(exc)

    @app.exception_handler(SoundingError)
    async def _sounding_error(request: Request, exc: SoundingError) -> JSONResponse:
        return error_response(502, "source_unreachable", str(exc))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        if any("file" in [str(loc) for loc in e.get("loc", ())] and e.get("type") in ("missing", "missing_field") for e in errors):
            return error_response(400, "missing_file", "请求未携带文件字段 file")
        details = [f"{'.'.join(str(loc) for loc in e.get('loc', ()))}: {e.get('msg', '')}" for e in errors]
        return error_response(422, "invalid_request", "请求参数不合法", details)

    def _status_error(code: str):
        async def handler(request: Request, exc: Exception) -> JSONResponse:
            status = getattr(exc, "status_code", 500)
            return error_response(status, code, str(getattr(exc, "detail", code)))

        return handler

    for status, code in ((404, "not_found"), (405, "method_not_allowed"), (413, "payload_too_large")):
        app.add_exception_handler(status, _status_error(code))

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        return error_response(500, "internal_error", f"未预期错误：{type(exc).__name__}")


def health_body() -> HealthOut:
    return HealthOut(status="ok", version=__version__)
