from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    """Return a consistent JSON error envelope without leaking internal details."""
    response = exception_handler(exc, context)

    if response is None:
        return Response(
            {
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected error occurred.",
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = getattr(exc, "default_code", "error")
    if isinstance(response.data, dict) and "detail" in response.data:
        message = str(response.data["detail"])
        details = None
    else:
        message = "Request validation failed."
        details = response.data

    payload = {
        "error": {
            "code": str(code),
            "message": message,
        }
    }
    if details is not None:
        payload["error"]["details"] = details

    response.data = payload
    return response
