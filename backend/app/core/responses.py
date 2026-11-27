from pydantic import BaseModel, Field


class ResponseMeta(BaseModel):
    """Metadata attached to API responses."""

    request_id: str | None = None


class ApiResponse[T](BaseModel):
    """Standard API success response envelope."""

    data: T
    meta: ResponseMeta = Field(default_factory=ResponseMeta)


class ErrorDetail(BaseModel):
    """Field-level or contextual error detail."""

    field: str | None = None
    message: str


class ErrorBody(BaseModel):
    """Structured API error payload."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Standard API error response envelope."""

    error: ErrorBody
