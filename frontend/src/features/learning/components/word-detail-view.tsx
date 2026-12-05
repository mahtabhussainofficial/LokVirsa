"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { useLearningWordDetail } from "../hooks/use-learning-word-detail";
import {
  formatDifficultyLabel,
  getScriptMetadata,
  getScriptTextClass,
  parsePunjabiScript,
} from "../lib/scripts";
import type { PunjabiScript } from "../types/learning";
import { ScriptSwitcher } from "./script-switcher";

interface WordDetailViewProps {
  wordId: string;
}

export function WordDetailView({ wordId }: WordDetailViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeScript = parsePunjabiScript(searchParams.get("script"));

  const { word, isLoading, isNotFound, errorMessage, reload } = useLearningWordDetail(
    wordId,
    activeScript,
  );

  const scriptMeta = getScriptMetadata(activeScript);
  const scriptTextClass = getScriptTextClass(activeScript);

  function handleScriptChange(nextScript: PunjabiScript) {
    router.replace(`/learn/words/${encodeURIComponent(wordId)}?script=${nextScript}`, {
      scroll: false,
    });
  }

  return (
    <section className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-4">
          <Link
            href={`/learn/words?script=${activeScript}`}
            className="inline-flex min-h-9 items-center text-sm font-semibold text-neutral-700 underline decoration-neutral-400 underline-offset-4 hover:text-black hover:decoration-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
          >
            Back to Vocabulary Words
          </Link>
        </div>

        <div className="flex flex-col gap-3 border-y border-neutral-200 py-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
            Reading Script
          </p>
          <ScriptSwitcher activeScript={activeScript} onChange={handleScriptChange} />
        </div>
      </div>

      <div className="mt-8" aria-live="polite">
        {isLoading ? (
          <div
            role="status"
            aria-busy="true"
            aria-label="Loading vocabulary word details"
            className="border-4 border-double border-neutral-300 bg-white p-6 sm:p-8"
          >
            <div className="h-5 w-32 bg-neutral-200" />
            <div className="mt-6 h-12 w-1/2 bg-neutral-200" />
            <div className="mt-4 h-6 w-1/3 bg-neutral-200" />
            <div className="mt-8 h-24 w-full bg-neutral-100" />
          </div>
        ) : isNotFound ? (
          <div className="border-4 border-double border-neutral-400 bg-white p-6 sm:p-8">
            <h1 className="text-xl font-bold text-black">Word Not Found</h1>
            <p className="mt-2 max-w-lg text-sm leading-relaxed text-neutral-700">
              This vocabulary word is not published or does not exist in the Kids Zone catalog.
            </p>
            <div className="mt-5">
              <Link
                href={`/learn/words?script=${activeScript}`}
                className="inline-flex min-h-11 items-center justify-center rounded-sm border border-black bg-brand px-4 py-2 text-sm font-semibold text-black hover:bg-[#93e60d] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
              >
                Browse Published Words
              </Link>
            </div>
          </div>
        ) : errorMessage || !word ? (
          <div
            role="alert"
            className="border-4 border-double border-neutral-400 bg-neutral-100 p-6 sm:p-8"
          >
            <h1 className="text-lg font-bold text-black">Word Could Not Be Loaded</h1>
            <p className="mt-2 max-w-xl text-sm leading-relaxed text-neutral-700">
              {errorMessage ?? "Unable to load this vocabulary word."} Ensure the LokVirsa backend
              API is running and accessible, then try again.
            </p>
            <div className="mt-5">
              <Button type="button" variant="primary" onClick={reload}>
                Try Again
              </Button>
            </div>
          </div>
        ) : (
          <div className="space-y-8">
            <article className="border-4 border-double border-neutral-400 bg-white p-6 sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 pb-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-block rounded-sm border border-black bg-brand px-2.5 py-0.5 text-xs font-semibold text-black">
                    {formatDifficultyLabel(word.difficulty_level)}
                  </span>
                  {word.part_of_speech ? (
                    <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-0.5 text-xs font-medium text-black uppercase">
                      {word.part_of_speech}
                    </span>
                  ) : null}
                  {word.ipa ? (
                    <span
                      dir="ltr"
                      className="rounded-sm border border-neutral-300 bg-white px-2.5 py-0.5 font-mono text-xs text-black"
                    >
                      IPA: {word.ipa}
                    </span>
                  ) : null}
                </div>

                {word.content?.starting_letter_id ? (
                  <Link
                    href={`/learn/words?script=${activeScript}&starting_letter_id=${encodeURIComponent(word.content.starting_letter_id)}`}
                    className="text-xs font-semibold text-black underline decoration-neutral-400 underline-offset-4 hover:decoration-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
                  >
                    More words with this starting letter
                  </Link>
                ) : null}
              </div>

              {word.content ? (
                <div lang={scriptMeta.lang} dir={scriptMeta.dir} className="mt-6 text-start">
                  <p
                    dir="ltr"
                    className="text-xs font-semibold tracking-wide text-neutral-600 uppercase"
                  >
                    {scriptMeta.label} Word
                  </p>
                  <h1
                    className={cn(
                      "mt-2 text-4xl font-bold text-black sm:text-5xl",
                      activeScript === "shahmukhi" ? "leading-[2.1]" : "leading-tight",
                    )}
                  >
                    {word.content.word_text}
                  </h1>
                </div>
              ) : (
                <div className="mt-6 rounded-sm border border-neutral-200 bg-neutral-100 p-4">
                  <h1 className="text-lg font-bold text-black">
                    Not Yet Available in {scriptMeta.label}
                  </h1>
                  <p className="mt-1 text-sm text-neutral-700">
                    This word is published, but no {scriptMeta.label} spelling has been published
                    for it yet.
                  </p>
                </div>
              )}

              <div className="mt-6 grid gap-4 sm:grid-cols-2">
                <div className="rounded-sm border border-neutral-200 bg-neutral-100 p-4">
                  <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
                    English Meaning
                  </p>
                  <p className="mt-1.5 text-lg font-bold text-black">{word.english_meaning}</p>
                </div>

                <div className="rounded-sm border border-neutral-200 bg-neutral-100 p-4">
                  <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
                    Pronunciation Guide
                  </p>
                  {word.content?.pronunciation_note ? (
                    <p className={cn("mt-1.5 text-sm text-black", scriptTextClass)}>
                      {word.content.pronunciation_note}
                    </p>
                  ) : (
                    <p className="mt-1.5 text-sm text-neutral-600">
                      No pronunciation note is published for this word in {scriptMeta.label}.
                    </p>
                  )}
                </div>
              </div>
            </article>

            <section aria-label="Example sentences" className="space-y-4">
              <div className="border-b border-neutral-200 pb-3">
                <h2 className="text-xl font-bold text-black">Example Sentences</h2>
                <p className="mt-1 text-sm text-neutral-700">
                  Published sentences showing how this word is used in {scriptMeta.label}.
                </p>
              </div>

              {word.example_sentences.length === 0 ? (
                <div className="rounded-sm border border-neutral-300 bg-neutral-100 p-6 text-sm text-neutral-700">
                  No published example sentences are available for this word yet.
                </div>
              ) : (
                <ol className="space-y-3">
                  {word.example_sentences.map((sentence, index) => (
                    <li
                      key={sentence.id}
                      className="rounded-sm border border-neutral-300 bg-white p-5"
                    >
                      <div className="flex items-center justify-between gap-2 border-b border-neutral-200 pb-2.5 text-xs">
                        <span className="font-semibold tracking-wider text-neutral-600">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2 py-0.5 font-medium text-black">
                          {formatDifficultyLabel(sentence.difficulty_level)}
                        </span>
                      </div>

                      {sentence.content ? (
                        <div
                          lang={scriptMeta.lang}
                          dir={scriptMeta.dir}
                          className="mt-3 text-start"
                        >
                          <p
                            className={cn(
                              "text-xl font-bold text-black",
                              scriptTextClass,
                            )}
                          >
                            {sentence.content.sentence_text}
                          </p>
                          {sentence.content.pronunciation_note ? (
                            <p dir="ltr" className="mt-1.5 text-xs text-neutral-600">
                              {sentence.content.pronunciation_note}
                            </p>
                          ) : null}
                        </div>
                      ) : (
                        <p className="mt-3 text-sm text-neutral-600">
                          Sentence text in {scriptMeta.label} is not yet published.
                        </p>
                      )}

                      <p className="mt-3 text-sm font-medium text-neutral-800">
                        {sentence.english_translation}
                      </p>
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </div>
        )}
      </div>
    </section>
  );
}
