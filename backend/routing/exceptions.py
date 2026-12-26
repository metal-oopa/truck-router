from __future__ import annotations

from rest_framework.response import Response
from rest_framework.views import exception_handler

from routing.providers.base import UpstreamServiceError


def custom_exception_handler(exc, context):
    if isinstance(exc, UpstreamServiceError):
        return Response(
            {
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "provider": exc.provider,
                }
            },
            status=exc.status_code,
        )

    response = exception_handler(exc, context)
    if response is not None:
        return Response(
            {
                "error": {
                    "code": "validation_error" if response.status_code == 400 else "request_error",
                    "message": "Invalid request parameters." if response.status_code == 400 else str(exc),
                    "details": response.data,
                }
            },
            status=response.status_code,
        )
    return response
