"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";

import { useLearningAlphabets } from "../hooks/use-learning-alphabets";
import { DEFAULT_PUNJABI_SCRIPT, getScriptMetadata } from "../lib/scripts";
import type { DifficultyLevel, PunjabiScript } from "../types/learning";
import { AlphabetLetterDetail } from "./alphabet-letter-detail";
import { AlphabetLetterTile } from "./alphabet-letter-tile";
import { DifficultyFilter } from "./difficulty-filter";
import { ScriptSwitcher } from "./script-switcher";

export function AlphabetLearningView() {
  const [activeScript, setActiveScript] = useState<PunjabiScript>(DEFAULT_PUNJABI_SCRIPT);
  const [difficulty, setDifficulty] = useState<DifficultyLevel | "all">("all");
  const [offset, setOffset] = useState(0);
  const [selectedLetterId, setSelectedLetterId] = useState<string | null>(null);

  const { letters, pagination, isLoading, errorMessage, pageLimit, reload } =
    useLearningAlphabets(activeScript, difficulty, offset);

  const scriptMeta = getScriptMetadata(activeScript);

  const selectedIndex = useMemo(() => {
    if (!selectedLetterId) {
      return -1;
    }
    return letters.findIndex((item) => item.id === selectedLetterId);
  }, [letters, selectedLetterId]);

  const selectedLetter = selectedIndex >= 0 ? (letters[selectedIndex] ?? null) : null;

  function handleScriptChange(nextScript: PunjabiScript) {
    setActiveScript(nextScript);
    setOffset(0);
    setSelectedLetterId(null);
  }

  function handleDifficultyChange(nextDifficulty: DifficultyLevel | "all") {
    setDifficulty(nextDifficulty);
    setOffset(0);
    setSelectedLetterId(null);
  }

  function handleSelectLetter(letterId: string) {
    setSelectedLetterId((current) => (current === letterId ? null : letterId));
  }

  const hasNextPage = pagination ? offset + letters.length < pagination.total : false;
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
          Kids Zone · Alphabet
        </span>

        <h1 className="text-3xl font-bold tracking-tight text-black sm:text-4xl">
          Punjabi Alphabet
        </h1>

        <p className="text-base leading-relaxed text-neutral-700">
          Explore published Punjabi letters in reading order. Select any letter to inspect its
          name, phonetic notation, and pronunciation guide.
        </p>

        <div className="border-4 border-double border-neutral-300 bg-neutral-100 p-4 sm:p-5">
          <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm font-semibold text-black">
              Active Script: {scriptMeta.label}{" "}
              <span className="font-normal text-neutral-700">
                (Grid flows {scriptMeta.dir === "rtl" ? "Right-to-Left" : "Left-to-Right"})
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
          <ScriptSwitcher activeScript={activeScript} onChange={handleScriptChange} />
        </div>

        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
            Difficulty Level
          </p>
          <DifficultyFilter value={difficulty} onChange={handleDifficultyChange} />
        </div>
      </div>

      <div className="mt-8 space-y-8" aria-live="polite">
        {selectedLetter ? (
          <AlphabetLetterDetail
            letter={selectedLetter}
            activeScript={activeScript}
            hasPrevious={selectedIndex > 0}
            hasNext={selectedIndex >= 0 && selectedIndex < letters.length - 1}
            onPrevious={() => {
              const prevLetter = letters[selectedIndex - 1];
              if (prevLetter) {
                setSelectedLetterId(prevLetter.id);
              }
            }}
            onNext={() => {
              const nextLetter = letters[selectedIndex + 1];
              if (nextLetter) {
                setSelectedLetterId(nextLetter.id);
              }
            }}
            onClose={() => setSelectedLetterId(null)}
          />
        ) : null}

        {isLoading ? (
          <div role="status" aria-busy="true" aria-label="Loading Punjabi alphabet letters">
            <div className="mb-4 h-5 w-64 bg-neutral-200" />
            <div
              dir={scriptMeta.dir}
              className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-6"
            >
              {Array.from({ length: 12 }, (_, slot) => (
                <div
                  key={slot}
                  className="min-h-36 rounded-sm border border-neutral-200 bg-neutral-100 p-3.5"
                >
                  <div className="h-3 w-8 bg-neutral-200" />
                  <div className="mx-auto mt-5 h-10 w-10 bg-neutral-200" />
                  <div className="mx-auto mt-4 h-3 w-16 bg-neutral-200" />
                </div>
              ))}
            </div>
          </div>
        ) : errorMessage ? (
          <div
            role="alert"
            className="border-4 border-double border-neutral-400 bg-neutral-100 p-6 sm:p-8"
          >
            <h2 className="text-lg font-bold text-black">Alphabet Could Not Be Loaded</h2>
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
        ) : letters.length === 0 ? (
          <div className="border-4 border-double border-neutral-300 bg-white p-8 text-center">
            <h2 className="text-lg font-bold text-black">No Published Alphabet Letters Yet</h2>
            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-neutral-700">
              No published alphabet letters were returned for{" "}
              <span className="font-semibold text-black">{scriptMeta.label}</span>
              {difficulty !== "all" ? ` at the ${difficulty} level` : ""}. Published letters will
              appear here once approved in the backend catalog.
            </p>
          </div>
        ) : (
          <div>
            <p className="mb-4 text-sm text-neutral-700">
              Showing{" "}
              <span className="font-semibold text-black">{letters.length}</span>
              {pagination ? ` of ${pagination.total}` : ""} published{" "}
              {letters.length === 1 ? "letter" : "letters"} in{" "}
              <span className="font-semibold text-black">{scriptMeta.label}</span>.
            </p>

            <div
              dir={scriptMeta.dir}
              className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-6"
            >
              {letters.map((letter) => (
                <AlphabetLetterTile
                  key={letter.id}
                  letter={letter}
                  activeScript={activeScript}
                  isSelected={letter.id === selectedLetterId}
                  onSelect={handleSelectLetter}
                />
              ))}
            </div>

            {hasPrevPage || hasNextPage ? (
              <div className="mt-6 flex items-center justify-between border-t border-neutral-200 pt-4">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!hasPrevPage}
                  onClick={() => {
                    setOffset((prev) => Math.max(0, prev - pageLimit));
                    setSelectedLetterId(null);
                  }}
                >
                  Previous Page
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!hasNextPage}
                  onClick={() => {
                    setOffset((prev) => prev + pageLimit);
                    setSelectedLetterId(null);
                  }}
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
