from pydantic import BaseModel, Field


class PaginationMeta(BaseModel):
    """Pagination metadata attached to list API responses."""

    limit: int
    offset: int
    total: int


class ResponseMeta(BaseModel):
    """Metadata attached to API responses."""

    request_id: str | None = None
    pagination: PaginationMeta | None = None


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
