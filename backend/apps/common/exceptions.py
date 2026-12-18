"""Consistent JSON error formatting and domain exceptions."""

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class BusinessRuleError(APIException):
    """Raised when an operation violates a domain workflow or state transition rule."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Operation violates a business rule."
    default_code = "business_rule_error"


def custom_exception_handler(exc, context):
    """Wrap DRF errors in a uniform {error: {code, message, details}} envelope."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail:
        message = str(detail["detail"])
    elif isinstance(detail, dict) and detail:
        first_key, first_val = next(iter(detail.items()))
        if isinstance(first_val, list) and first_val:
            message = f"{first_key}: {first_val[0]}"
        else:
            message = f"{first_key}: {first_val}"
    elif isinstance(detail, list) and detail:
        message = str(detail[0])
    else:
        message = "Request validation or processing error."

    response.data = {
        "error": {
            "status_code": response.status_code,
            "message": message,
            "details": detail,
        }
    }
    return response
