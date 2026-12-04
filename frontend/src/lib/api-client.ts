import { getPublicEnv } from "@/lib/env";
import type { ApiErrorDetail, ApiErrorResponse, ApiResponse } from "@/types/api";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: readonly ApiErrorDetail[];

  constructor(
    message: string,
    status: number,
    code: string,
    details: readonly ApiErrorDetail[] = [],
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

/**
 * Perform a typed GET request against the FastAPI backend.
 * Keeps HTTP communication and error parsing separate from UI components.
 */
export async function apiGet<T>(path: string, init?: RequestInit): Promise<ApiResponse<T>> {
  const { apiBaseUrl } = getPublicEnv();
  const normalizedBaseUrl = apiBaseUrl.replace(/\/+$/, "");
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const response = await fetch(`${normalizedBaseUrl}${normalizedPath}`, {
    ...init,
    method: "GET",
    headers: {
      Accept: "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let errorBody: ApiErrorResponse | null = null;
    try {
      errorBody = (await response.json()) as ApiErrorResponse;
    } catch {
      errorBody = null;
    }

    throw new ApiClientError(
      errorBody?.error?.message ?? "Request failed.",
      response.status,
      errorBody?.error?.code ?? "HTTP_ERROR",
      errorBody?.error?.details ?? [],
    );
  }

  return (await response.json()) as ApiResponse<T>;
}
