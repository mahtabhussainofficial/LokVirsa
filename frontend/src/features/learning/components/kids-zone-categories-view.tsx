"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { useLearningCategories } from "../hooks/use-learning-categories";
import {
  DEFAULT_PUNJABI_SCRIPT,
  DIFFICULTY_OPTIONS,
  getScriptMetadata,
} from "../lib/scripts";
import type { DifficultyLevel, PunjabiScript } from "../types/learning";
import { CategoryCard } from "./category-card";
import { ScriptSwitcher } from "./script-switcher";

export function KidsZoneCategoriesView() {
  const [activeScript, setActiveScript] = useState<PunjabiScript>(DEFAULT_PUNJABI_SCRIPT);
  const [difficulty, setDifficulty] = useState<DifficultyLevel | "all">("all");

  const { categories, pagination, isLoading, errorMessage, reload } = useLearningCategories(
    activeScript,
    difficulty,
  );

  const scriptMeta = getScriptMetadata(activeScript);

  return (
    <section className="mx-auto max-w-5xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="max-w-3xl space-y-5">
        <span className="inline-block rounded-sm border border-black bg-brand px-3 py-1 text-xs font-semibold tracking-wide text-black uppercase">
          Kids Zone
        </span>

        <h1 className="text-3xl font-bold tracking-tight text-black sm:text-4xl">
          Punjabi Learning Categories
        </h1>

        <p className="text-base leading-relaxed text-neutral-700">
          Choose a Punjabi script below to explore published Kids Zone topics designed for young
          learners.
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
          <ScriptSwitcher activeScript={activeScript} onChange={setActiveScript} />
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
            Difficulty Level
          </p>
          <div role="group" aria-label="Filter by difficulty level" className="flex flex-wrap gap-2">
            {DIFFICULTY_OPTIONS.map((option) => {
              const isSelected = difficulty === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setDifficulty(option.value)}
                  className={cn(
                    "min-h-11 rounded-sm border px-3.5 py-2 text-xs font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black",
                    isSelected
                      ? "border-black bg-black text-white"
                      : "border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100 hover:text-black",
                  )}
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <div className="mt-8" aria-live="polite">
        {isLoading ? (
          <div
            role="status"
            aria-busy="true"
            aria-label="Loading learning categories"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
          >
            {[0, 1, 2].map((slot) => (
              <div
                key={slot}
                className="h-44 rounded-sm border border-neutral-200 bg-neutral-100 p-5"
              >
                <div className="h-4 w-20 bg-neutral-200" />
                <div className="mt-5 h-6 w-3/4 bg-neutral-200" />
                <div className="mt-3 h-4 w-full bg-neutral-200" />
              </div>
            ))}
          </div>
        ) : errorMessage ? (
          <div
            role="alert"
            className="border-4 border-double border-neutral-400 bg-neutral-100 p-6 sm:p-8"
          >
            <h2 className="text-lg font-bold text-black">Categories Could Not Be Loaded</h2>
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
        ) : categories.length === 0 ? (
          <div className="border-4 border-double border-neutral-300 bg-white p-8 text-center">
            <h2 className="text-lg font-bold text-black">No Published Categories Yet</h2>
            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-neutral-700">
              No published learning categories were returned for{" "}
              <span className="font-semibold text-black">{scriptMeta.label}</span>
              {difficulty !== "all" ? ` at the ${difficulty} level` : ""}. Published topics will
              appear here once approved in the backend catalog.
            </p>
          </div>
        ) : (
          <div>
            <p className="mb-4 text-sm text-neutral-700">
              Showing{" "}
              <span className="font-semibold text-black">{categories.length}</span>
              {pagination ? ` of ${pagination.total}` : ""} published{" "}
              {categories.length === 1 ? "category" : "categories"} in{" "}
              <span className="font-semibold text-black">{scriptMeta.label}</span>.
            </p>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {categories.map((category, index) => (
                <CategoryCard
                  key={category.id}
                  category={category}
                  activeScript={activeScript}
                  index={index}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
