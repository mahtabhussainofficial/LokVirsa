"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import type { PaginationMeta } from "@/types/api";

import { fetchLearningCategories } from "../lib/learning-api";
import type { DifficultyLevel, LearningCategory, PunjabiScript } from "../types/learning";

interface UseLearningCategoriesState {
  categories: LearningCategory[];
  pagination: PaginationMeta | null;
  isLoading: boolean;
  errorMessage: string | null;
}

export function useLearningCategories(
  script: PunjabiScript,
  difficulty: DifficultyLevel | "all",
) {
  const [reloadToken, setReloadToken] = useState(0);
  const [state, setState] = useState<UseLearningCategoriesState>({
    categories: [],
    pagination: null,
    isLoading: true,
    errorMessage: null,
  });

  const reload = useCallback(() => {
    setReloadToken((prev) => prev + 1);
  }, []);

  useEffect(() => {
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

        setState({
          categories: response.data,
          pagination: response.meta.pagination ?? null,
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
