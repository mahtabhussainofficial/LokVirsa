export interface PaginationMeta {
  limit: number;
  offset: number;
  total: number;
}

export interface ResponseMeta {
  request_id?: string | null;
  pagination?: PaginationMeta | null;
}

export interface ApiResponse<T> {
  data: T;
  meta: ResponseMeta;
}

export interface ApiErrorDetail {
  field?: string | null;
  message: string;
}

export interface ApiErrorResponse {
  error: {
    code: string;
    message: string;
    details: ApiErrorDetail[];
  };
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  environment: string;
}
