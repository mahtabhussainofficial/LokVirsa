"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiClientError } from "@/lib/api-client";
import type { PaginationMeta } from "@/types/api";

import { fetchLearningAlphabets } from "../lib/learning-api";
import type { AlphabetLetter, DifficultyLevel, PunjabiScript } from "../types/learning";

const ALPHABET_PAGE_LIMIT = 100;

interface CachedAlphabetResult {
  letters: AlphabetLetter[];
  pagination: PaginationMeta | null;
}

interface UseLearningAlphabetsState extends CachedAlphabetResult {
  isLoading: boolean;
  errorMessage: string | null;
}

function buildCacheKey(
  script: PunjabiScript,
  difficulty: DifficultyLevel | "all",
  offset: number,
): string {
  return `${script}:${difficulty}:${offset}`;
}

export function useLearningAlphabets(
  script: PunjabiScript,
  difficulty: DifficultyLevel | "all",
  offset = 0,
) {
  const cacheRef = useRef<Map<string, CachedAlphabetResult>>(new Map());
  const [reloadToken, setReloadToken] = useState(0);
  const [state, setState] = useState<UseLearningAlphabetsState>({
    letters: [],
    pagination: null,
    isLoading: true,
    errorMessage: null,
  });

  const reload = useCallback(() => {
    cacheRef.current.delete(buildCacheKey(script, difficulty, offset));
    setReloadToken((prev) => prev + 1);
  }, [script, difficulty, offset]);

  useEffect(() => {
    const cacheKey = buildCacheKey(script, difficulty, offset);
    const cached = cacheRef.current.get(cacheKey);
    if (cached) {
      setState({
        letters: cached.letters,
        pagination: cached.pagination,
        isLoading: false,
        errorMessage: null,
      });
      return;
    }

    const controller = new AbortController();

    async function loadAlphabets() {
      setState((prev) => ({
        ...prev,
        isLoading: true,
        errorMessage: null,
      }));

      try {
        const response = await fetchLearningAlphabets(
          {
            script,
            difficulty_level: difficulty === "all" ? undefined : difficulty,
            limit: ALPHABET_PAGE_LIMIT,
            offset,
          },
          { signal: controller.signal },
        );

        if (controller.signal.aborted) {
          return;
        }

        const result: CachedAlphabetResult = {
          letters: response.data,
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
            : "Unable to reach the LokVirsa alphabet service right now.";

        setState({
          letters: [],
          pagination: null,
          isLoading: false,
          errorMessage: message,
        });
      }
    }

    void loadAlphabets();

    return () => {
      controller.abort();
    };
  }, [script, difficulty, offset, reloadToken]);

  return {
    ...state,
    pageLimit: ALPHABET_PAGE_LIMIT,
    reload,
  };
}
