"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import type { PaginationMeta } from "@/types/api";

import { fetchLearningCategories } from "../lib/learning-api";
import type { DifficultyLevel, LearningCategory, PunjabiScript } from "../types/learning";

interface CachedCategoryResult {
  categories: LearningCategory[];
  pagination: PaginationMeta | null;
}

interface UseLearningCategoriesState extends CachedCategoryResult {
  isLoading: boolean;
  errorMessage: string | null;
}

function buildCacheKey(script: PunjabiScript, difficulty: DifficultyLevel | "all"): string {
  return `${script}:${difficulty}`;
}

export function useLearningCategories(
  script: PunjabiScript,
  difficulty: DifficultyLevel | "all",
) {
  const cacheRef = useRef<Map<string, CachedCategoryResult>>(new Map());
  const [reloadToken, setReloadToken] = useState(0);
  const [state, setState] = useState<UseLearningCategoriesState>({
    categories: [],
    pagination: null,
    isLoading: true,
    errorMessage: null,
  });

  const reload = useCallback(() => {
    cacheRef.current.delete(buildCacheKey(script, difficulty));
    setReloadToken((prev) => prev + 1);
  }, [script, difficulty]);

  useEffect(() => {
    const cacheKey = buildCacheKey(script, difficulty);
    const cached = cacheRef.current.get(cacheKey);
    if (cached) {
      setState({
        categories: cached.categories,
        pagination: cached.pagination,
        isLoading: false,
        errorMessage: null,
      });
      return;
    }

    const controller = new AbortController();

    async function loadCategories() {
      setState((prev) => ({
        ...prev,
        isLoading: true,
        errorMessage: null,
      }));

      try {
        const response = await fetchLearningCategories(
          {
            script,
            difficulty_level: difficulty === "all" ? undefined : difficulty,
            limit: 20,
            offset: 0,
          },
          { signal: controller.signal },
        );

        if (controller.signal.aborted) {
          return;
        }

        const result: CachedCategoryResult = {
          categories: response.data,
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
            : "Unable to reach the LokVirsa learning service right now.";

        setState({
          categories: [],
          pagination: null,
          isLoading: false,
          errorMessage: message,
        });
      }
    }

    void loadCategories();

    return () => {
      controller.abort();
    };
  }, [script, difficulty, reloadToken]);

  return {
    ...state,
    reload,
  };
}
