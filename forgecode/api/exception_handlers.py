from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse

from forgecode.core.exceptions import ForgeCodeError


async def forgecode_exception_handler(
    connection: HTTPConnection,
    exc: Exception,
) -> JSONResponse:
    """Convert domain exceptions into consistent API responses."""

    if not isinstance(exc, ForgeCodeError):
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected error occurred.",
                }
            },
        )

    request_id = getattr(
        connection.state,
        "request_id",
        None,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": str(exc),
                "request_id": request_id,
            }
        },
    )
