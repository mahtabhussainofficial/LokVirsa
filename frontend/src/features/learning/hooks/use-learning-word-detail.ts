"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiClientError } from "@/lib/api-client";

import { fetchLearningWordDetail } from "../lib/learning-api";
import type { PunjabiScript, VocabularyWordDetail } from "../types/learning";

interface UseLearningWordDetailState {
  word: VocabularyWordDetail | null;
  isLoading: boolean;
  isNotFound: boolean;
  errorMessage: string | null;
}

function buildCacheKey(wordId: string, script: PunjabiScript): string {
  return `${wordId}:${script}`;
}

export function useLearningWordDetail(wordId: string, script: PunjabiScript) {
  const cacheRef = useRef<Map<string, VocabularyWordDetail>>(new Map());
  const [reloadToken, setReloadToken] = useState(0);
  const [state, setState] = useState<UseLearningWordDetailState>({
    word: null,
    isLoading: true,
    isNotFound: false,
    errorMessage: null,
  });

  const reload = useCallback(() => {
    cacheRef.current.delete(buildCacheKey(wordId, script));
    setReloadToken((prev) => prev + 1);
  }, [wordId, script]);

  useEffect(() => {
    const cacheKey = buildCacheKey(wordId, script);
    const cached = cacheRef.current.get(cacheKey);
    if (cached) {
      setState({
        word: cached,
        isLoading: false,
        isNotFound: false,
        errorMessage: null,
      });
      return;
    }

    const controller = new AbortController();

    async function loadWordDetail() {
      setState((prev) => ({
        ...prev,
        isLoading: true,
        isNotFound: false,
        errorMessage: null,
      }));

      try {
        const response = await fetchLearningWordDetail(
          wordId,
          { script },
          { signal: controller.signal },
        );

        if (controller.signal.aborted) {
          return;
        }

        cacheRef.current.set(cacheKey, response.data);
        setState({
          word: response.data,
          isLoading: false,
          isNotFound: false,
          errorMessage: null,
        });
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }

        if (error instanceof ApiClientError && error.status === 404) {
          setState({
            word: null,
            isLoading: false,
            isNotFound: true,
            errorMessage: error.message,
          });
          return;
        }

        const message =
          error instanceof ApiClientError
            ? error.message
            : "Unable to reach the LokVirsa vocabulary service right now.";

        setState({
          word: null,
          isLoading: false,
          isNotFound: false,
          errorMessage: message,
        });
      }
    }

    void loadWordDetail();

    return () => {
      controller.abort();
    };
  }, [wordId, script, reloadToken]);

  return {
    ...state,
    reload,
  };
}
