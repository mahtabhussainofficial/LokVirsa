"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useMemo } from "react";

import { Button } from "@/components/ui/button";

import { useLearningAlphabets } from "../hooks/use-learning-alphabets";
import { useLearningCategories } from "../hooks/use-learning-categories";
import { useLearningWords } from "../hooks/use-learning-words";
import {
  getScriptMetadata,
  parseDifficultyLevel,
  parsePunjabiScript,
} from "../lib/scripts";
import type { DifficultyLevel, PunjabiScript } from "../types/learning";
import { DifficultyFilter } from "./difficulty-filter";
import { ScriptSwitcher } from "./script-switcher";
import { WordCard } from "./word-card";

function parseOffset(value: string | null): number {
  if (!value) {
    return 0;
  }
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : 0;
}

export function VocabularyLearningView() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const activeScript = parsePunjabiScript(searchParams.get("script"));
  const difficulty = parseDifficultyLevel(searchParams.get("difficulty"));
  const categoryId = searchParams.get("category_id") ?? "";
  const startingLetterId = searchParams.get("starting_letter_id") ?? "";
  const offset = parseOffset(searchParams.get("offset"));

  const { categories } = useLearningCategories(activeScript, "all");
  const { letters } = useLearningAlphabets(activeScript, "all");
  const { words, pagination, isLoading, errorMessage, pageLimit, reload } =
    useLearningWords({
      script: activeScript,
      categoryId: categoryId || undefined,
      difficulty,
      startingLetterId: startingLetterId || undefined,
      offset,
    });

  const scriptMeta = getScriptMetadata(activeScript);

  const selectedCategory = useMemo(
    () => categories.find((item) => item.id === categoryId) ?? null,
    [categories, categoryId],
  );

  const selectedLetter = useMemo(
    () => letters.find((item) => item.id === startingLetterId) ?? null,
    [letters, startingLetterId],
  );

  function updateFilters(updates: {
    script?: PunjabiScript;
    difficulty?: DifficultyLevel | "all";
    categoryId?: string;
    startingLetterId?: string;
    offset?: number;
  }) {
    const nextScript = updates.script ?? activeScript;
    const nextDifficulty = updates.difficulty ?? difficulty;
    const nextCategoryId = updates.categoryId ?? categoryId;
    const nextStartingLetterId = updates.startingLetterId ?? startingLetterId;
    const nextOffset = updates.offset ?? 0;

    const params = new URLSearchParams();
    params.set("script", nextScript);
    if (nextDifficulty !== "all") {
      params.set("difficulty", nextDifficulty);
    }
    if (nextCategoryId) {
      params.set("category_id", nextCategoryId);
    }
    if (nextStartingLetterId) {
      params.set("starting_letter_id", nextStartingLetterId);
    }
    if (nextOffset > 0) {
      params.set("offset", String(nextOffset));
    }

    router.replace(`/learn/words?${params.toString()}`, { scroll: false });
  }

  const hasActiveFilters =
    difficulty !== "all" || Boolean(categoryId) || Boolean(startingLetterId);
  const hasNextPage = pagination ? offset + words.length < pagination.total : false;
  const hasPrevPage = offset > 0;

  return (
    <section className="mx-auto max-w-5xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="max-w-3xl space-y-5">
        <div>
          <Link
            href="/learn"
            className="inline-flex min-h-9 items-center text-sm font-semibold text-neutral-700 underline decoration-neutral-400 underline-offset-4 hover:text-black hover:decoration-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
          >
            Back to Kids Zone Categories
          </Link>
        </div>

        <span className="inline-block rounded-sm border border-black bg-brand px-3 py-1 text-xs font-semibold tracking-wide text-black uppercase">
          Kids Zone · Vocabulary
        </span>

        <h1 className="text-3xl font-bold tracking-tight text-black sm:text-4xl">
          Punjabi Vocabulary Words
        </h1>

        <p className="text-base leading-relaxed text-neutral-700">
          Browse published Punjabi words by script, topic category, starting letter, and
          difficulty level. Select any word to see its pronunciation guide and example sentences.
        </p>

        <div className="border-4 border-double border-neutral-300 bg-neutral-100 p-4 sm:p-5">
          <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm font-semibold text-black">
              Active Script: {scriptMeta.label}{" "}
              <span className="font-normal text-neutral-700">
                ({scriptMeta.dir === "rtl" ? "Right-to-Left" : "Left-to-Right"})
              </span>
            </p>
            <p
              lang={scriptMeta.lang}
              dir={scriptMeta.dir}
              className="text-base font-bold text-black"
            >
              {scriptMeta.nativeLabel}
            </p>
          </div>
        </div>
      </div>

      <div className="mt-8 space-y-4 border-y border-neutral-200 py-5">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
            Reading Script
          </p>
          <ScriptSwitcher
            activeScript={activeScript}
            onChange={(nextScript) => updateFilters({ script: nextScript })}
          />
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
            Difficulty Level
          </p>
          <DifficultyFilter
            value={difficulty}
            onChange={(nextDifficulty) => updateFilters({ difficulty: nextDifficulty })}
          />
        </div>

        <div className="grid gap-4 pt-2 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="vocabulary-category-filter"
              className="text-xs font-semibold tracking-wide text-neutral-700 uppercase"
            >
              Category
            </label>
            <select
              id="vocabulary-category-filter"
              value={categoryId}
              onChange={(event) => updateFilters({ categoryId: event.target.value })}
              className="min-h-11 rounded-sm border border-neutral-300 bg-white px-3 py-2 text-sm font-medium text-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
            >
              <option value="">All Categories</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.content?.title ?? category.slug}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="vocabulary-letter-filter"
              className="text-xs font-semibold tracking-wide text-neutral-700 uppercase"
            >
              Starting Letter
            </label>
            <select
              id="vocabulary-letter-filter"
              value={startingLetterId}
              onChange={(event) =>
                updateFilters({ startingLetterId: event.target.value })
              }
              className="min-h-11 rounded-sm border border-neutral-300 bg-white px-3 py-2 text-sm font-medium text-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
            >
              <option value="">All Starting Letters</option>
              {letters.map((letter) => (
                <option key={letter.id} value={letter.id}>
                  {letter.content
                    ? `${letter.content.character} — ${letter.content.letter_name}`
                    : letter.ipa ?? letter.id}
                </option>
              ))}
            </select>
          </div>
        </div>

        {hasActiveFilters ? (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-3">
            <div className="flex flex-wrap items-center gap-2 text-xs text-neutral-700">
              <span className="font-semibold text-black uppercase">Active filters:</span>
              {selectedCategory ? (
                <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-1 font-medium text-black">
                  Category: {selectedCategory.content?.title ?? selectedCategory.slug}
                </span>
              ) : categoryId ? (
                <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-1 font-medium text-black">
                  Category filtered
                </span>
              ) : null}
              {selectedLetter ? (
                <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-1 font-medium text-black">
                  Starts with:{" "}
                  {selectedLetter.content
                    ? `${selectedLetter.content.character} (${selectedLetter.content.letter_name})`
                    : selectedLetter.ipa ?? "Selected letter"}
                </span>
              ) : startingLetterId ? (
                <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-1 font-medium text-black">
                  Starting letter filtered
                </span>
              ) : null}
              {difficulty !== "all" ? (
                <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-1 font-medium text-black">
                  Level: {difficulty}
                </span>
              ) : null}
            </div>

            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                updateFilters({
                  difficulty: "all",
                  categoryId: "",
                  startingLetterId: "",
                })
              }
            >
              Reset Filters
            </Button>
          </div>
        ) : null}
      </div>

      <div className="mt-8" aria-live="polite">
        {isLoading ? (
          <div role="status" aria-busy="true" aria-label="Loading Punjabi vocabulary words">
            <div className="mb-4 h-5 w-64 bg-neutral-200" />
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2, 3, 4, 5].map((slot) => (
                <div
                  key={slot}
                  className="min-h-44 rounded-sm border border-neutral-200 bg-neutral-100 p-5"
                >
                  <div className="h-4 w-20 bg-neutral-200" />
                  <div className="mt-5 h-7 w-1/2 bg-neutral-200" />
                  <div className="mt-3 h-4 w-2/3 bg-neutral-200" />
                </div>
              ))}
            </div>
          </div>
        ) : errorMessage ? (
          <div
            role="alert"
            className="border-4 border-double border-neutral-400 bg-neutral-100 p-6 sm:p-8"
          >
            <h2 className="text-lg font-bold text-black">Vocabulary Could Not Be Loaded</h2>
            <p className="mt-2 max-w-xl text-sm leading-relaxed text-neutral-700">
              {errorMessage} Ensure the LokVirsa backend API is running and accessible, then try
              again.
            </p>
            <div className="mt-5">
              <Button type="button" variant="primary" onClick={reload}>
                Try Again
              </Button>
            </div>
          </div>
        ) : words.length === 0 ? (
          <div className="border-4 border-double border-neutral-300 bg-white p-8 text-center">
            <h2 className="text-lg font-bold text-black">No Published Vocabulary Words Found</h2>
            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-neutral-700">
              No published vocabulary words matched{" "}
              <span className="font-semibold text-black">{scriptMeta.label}</span>
              {hasActiveFilters
                ? " with the selected filters."
                : ". Published words will appear here once approved in the backend catalog."}
            </p>
            {hasActiveFilters ? (
              <div className="mt-5">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() =>
                    updateFilters({
                      difficulty: "all",
                      categoryId: "",
                      startingLetterId: "",
                    })
                  }
                >
                  Clear All Filters
                </Button>
              </div>
            ) : null}
          </div>
        ) : (
          <div>
            <p className="mb-4 text-sm text-neutral-700">
              Showing <span className="font-semibold text-black">{words.length}</span>
              {pagination ? ` of ${pagination.total}` : ""} published{" "}
              {words.length === 1 ? "word" : "words"} in{" "}
              <span className="font-semibold text-black">{scriptMeta.label}</span>.
            </p>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {words.map((word) => (
                <WordCard key={word.id} word={word} activeScript={activeScript} />
              ))}
            </div>

            {hasPrevPage || hasNextPage ? (
              <div className="mt-6 flex items-center justify-between border-t border-neutral-200 pt-4">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!hasPrevPage}
                  onClick={() =>
                    updateFilters({ offset: Math.max(0, offset - pageLimit) })
                  }
                >
                  Previous Page
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!hasNextPage}
                  onClick={() => updateFilters({ offset: offset + pageLimit })}
                >
                  Next Page
                </Button>
              </div>
            ) : null}
          </div>
        )}
      </div>
    </section>
  );
}
