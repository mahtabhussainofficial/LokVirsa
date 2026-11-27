export interface ResponseMeta {
  request_id?: string | null;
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
