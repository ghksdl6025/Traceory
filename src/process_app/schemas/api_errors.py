from typing import Any

from pydantic import BaseModel


class ApiError(BaseModel):
    error_code: str
    message: str
    details: dict[str, Any] | None = None
