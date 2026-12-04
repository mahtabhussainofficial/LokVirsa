import { apiGet } from "@/lib/api-client";
import type { ApiResponse } from "@/types/api";

import type {
  AlphabetLetter,
  AlphabetListQuery,
  CategoryListQuery,
  LearningCategory,
  LessonDetail,
  LessonListQuery,
  LessonSummary,
  ScriptOnlyQuery,
  VocabularyWordDetail,
  VocabularyWordSummary,
  WordListQuery,
} from "../types/learning";

function buildQueryString(
  entries: Record<string, string | number | undefined>,
): string {
  const params = new URLSearchParams();

  for (const [key, value] of Object.entries(entries)) {
    if (value !== undefined) {
      params.set(key, String(value));
    }
  }

  return params.toString();
}

/**
 * Fetch published Kids Zone learning categories from FastAPI.
 */
export async function fetchLearningCategories(
  query: CategoryListQuery,
  init?: RequestInit,
): Promise<ApiResponse<LearningCategory[]>> {
  const qs = buildQueryString({
    script: query.script,
    difficulty_level: query.difficulty_level,
    limit: query.limit,
    offset: query.offset,
  });
  return apiGet<LearningCategory[]>(`/learning/categories?${qs}`, init);
}

/**
 * Fetch published Punjabi alphabet letters for the requested script.
 */
export async function fetchLearningAlphabets(
  query: AlphabetListQuery,
  init?: RequestInit,
): Promise<ApiResponse<AlphabetLetter[]>> {
  const qs = buildQueryString({
    script: query.script,
    category_id: query.category_id,
    difficulty_level: query.difficulty_level,
    limit: query.limit,
    offset: query.offset,
  });
  return apiGet<AlphabetLetter[]>(`/learning/alphabets?${qs}`, init);
}

/**
 * Fetch published Punjabi vocabulary words for the requested script.
 */
export async function fetchLearningWords(
  query: WordListQuery,
  init?: RequestInit,
): Promise<ApiResponse<VocabularyWordSummary[]>> {
  const qs = buildQueryString({
    script: query.script,
    category_id: query.category_id,
    difficulty_level: query.difficulty_level,
    starting_letter_id: query.starting_letter_id,
    limit: query.limit,
    offset: query.offset,
  });
  return apiGet<VocabularyWordSummary[]>(`/learning/words?${qs}`, init);
}

/**
 * Fetch a single published vocabulary word with its example sentences.
 */
export async function fetchLearningWordDetail(
  wordId: string,
  query: ScriptOnlyQuery,
  init?: RequestInit,
): Promise<ApiResponse<VocabularyWordDetail>> {
  const qs = buildQueryString({ script: query.script });
  return apiGet<VocabularyWordDetail>(
    `/learning/words/${encodeURIComponent(wordId)}?${qs}`,
    init,
  );
}

/**
 * Fetch published structured Kids Zone lessons for the requested script.
 */
export async function fetchLearningLessons(
  query: LessonListQuery,
  init?: RequestInit,
): Promise<ApiResponse<LessonSummary[]>> {
  const qs = buildQueryString({
    script: query.script,
    category_id: query.category_id,
    difficulty_level: query.difficulty_level,
    limit: query.limit,
    offset: query.offset,
  });
  return apiGet<LessonSummary[]>(`/learning/lessons?${qs}`, init);
}

/**
 * Fetch a single published Kids Zone lesson with its ordered published steps.
 */
export async function fetchLearningLessonDetail(
  lessonId: string,
  query: ScriptOnlyQuery,
  init?: RequestInit,
): Promise<ApiResponse<LessonDetail>> {
  const qs = buildQueryString({ script: query.script });
  return apiGet<LessonDetail>(
    `/learning/lessons/${encodeURIComponent(lessonId)}?${qs}`,
    init,
  );
}
