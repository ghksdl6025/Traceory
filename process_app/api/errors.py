from typing import Any

from process_app.schemas.api_errors import ApiError

def error_detail(error_code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return ApiError(error_code=error_code, message=message, details=details).model_dump(
        exclude_none=True
    )
