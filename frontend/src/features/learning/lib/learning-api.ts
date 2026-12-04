import { apiGet } from "@/lib/api-client";
import type { ApiResponse } from "@/types/api";

import type { CategoryListQuery, LearningCategory } from "../types/learning";

/**
 * Fetch published Kids Zone learning categories from FastAPI.
 */
export async function fetchLearningCategories(
  query: CategoryListQuery,
  init?: RequestInit,
): Promise<ApiResponse<LearningCategory[]>> {
  const params = new URLSearchParams();
  params.set("script", query.script);

  if (query.difficulty_level) {
    params.set("difficulty_level", query.difficulty_level);
  }
  if (query.limit !== undefined) {
    params.set("limit", String(query.limit));
  }
  if (query.offset !== undefined) {
    params.set("offset", String(query.offset));
  }

  return apiGet<LearningCategory[]>(`/learning/categories?${params.toString()}`, init);
}
