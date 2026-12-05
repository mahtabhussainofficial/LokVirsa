"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import type { PaginationMeta } from "@/types/api";

import { fetchLearningWords } from "../lib/learning-api";
import type {
  DifficultyLevel,
  PunjabiScript,
  VocabularyWordSummary,
} from "../types/learning";

const WORD_PAGE_LIMIT = 24;

interface UseLearningWordsParams {
  script: PunjabiScript;
  categoryId?: string;
  difficulty: DifficultyLevel | "all";
  startingLetterId?: string;
  offset?: number;
}

interface CachedWordListResult {
  words: VocabularyWordSummary[];
  pagination: PaginationMeta | null;
}

interface UseLearningWordsState extends CachedWordListResult {
  isLoading: boolean;
  errorMessage: string | null;
}

function buildCacheKey({
  script,
  categoryId,
  difficulty,
  startingLetterId,
  offset = 0,
}: UseLearningWordsParams): string {
  return `${script}:${categoryId ?? "all"}:${difficulty}:${startingLetterId ?? "all"}:${offset}`;
}

export function useLearningWords({
  script,
  categoryId,
  difficulty,
  startingLetterId,
  offset = 0,
}: UseLearningWordsParams) {
  const cacheRef = useRef<Map<string, CachedWordListResult>>(new Map());
  const [reloadToken, setReloadToken] = useState(0);
  const [state, setState] = useState<UseLearningWordsState>({
    words: [],
    pagination: null,
    isLoading: true,
    errorMessage: null,
  });

  const reload = useCallback(() => {
    cacheRef.current.delete(
      buildCacheKey({ script, categoryId, difficulty, startingLetterId, offset }),
    );
    setReloadToken((prev) => prev + 1);
  }, [script, categoryId, difficulty, startingLetterId, offset]);

  useEffect(() => {
    const cacheKey = buildCacheKey({
      script,
      categoryId,
      difficulty,
      startingLetterId,
      offset,
    });
    const cached = cacheRef.current.get(cacheKey);
    if (cached) {
      setState({
        words: cached.words,
        pagination: cached.pagination,
        isLoading: false,
        errorMessage: null,
      });
      return;
    }

    const controller = new AbortController();

    async function loadWords() {
      setState((prev) => ({
        ...prev,
        isLoading: true,
        errorMessage: null,
      }));

      try {
        const response = await fetchLearningWords(
          {
            script,
            category_id: categoryId || undefined,
            difficulty_level: difficulty === "all" ? undefined : difficulty,
            starting_letter_id: startingLetterId || undefined,
            limit: WORD_PAGE_LIMIT,
            offset,
          },
          { signal: controller.signal },
        );

        if (controller.signal.aborted) {
          return;
        }

        const result: CachedWordListResult = {
          words: response.data,
          pagination: response.meta.pagination ?? null,
        };
        cacheRef.current.set(cacheKey, result);

        setState({
          ...result,
          isLoading: false,
          errorMessage: null,
        });
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }

        const message =
          error instanceof ApiClientError
            ? error.message
            : "Unable to reach the LokVirsa vocabulary service right now.";

        setState({
          words: [],
          pagination: null,
          isLoading: false,
          errorMessage: message,
        });
      }
    }

    void loadWords();

    return () => {
      controller.abort();
    };
  }, [script, categoryId, difficulty, startingLetterId, offset, reloadToken]);

  return {
    ...state,
    pageLimit: WORD_PAGE_LIMIT,
    reload,
  };
}
