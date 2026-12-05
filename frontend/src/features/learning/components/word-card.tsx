import Link from "next/link";

import { cn } from "@/lib/utils";

import { formatDifficultyLabel, getScriptMetadata, getScriptTextClass } from "../lib/scripts";
import type { PunjabiScript, VocabularyWordSummary } from "../types/learning";

interface WordCardProps {
  word: VocabularyWordSummary;
  activeScript: PunjabiScript;
}

export function WordCard({ word, activeScript }: WordCardProps) {
  const scriptMeta = getScriptMetadata(activeScript);
  const scriptTextClass = getScriptTextClass(activeScript);
  const detailHref = `/learn/words/${encodeURIComponent(word.id)}?script=${activeScript}`;

  return (
    <article className="flex min-h-44 flex-col justify-between rounded-sm border border-neutral-300 bg-white p-5">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-neutral-200 pb-3">
          <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-0.5 text-xs font-medium text-black">
            {formatDifficultyLabel(word.difficulty_level)}
          </span>
          {word.part_of_speech ? (
            <span className="text-xs font-medium text-neutral-600 uppercase">
              {word.part_of_speech}
            </span>
          ) : null}
        </div>

        {word.content ? (
          <div lang={scriptMeta.lang} dir={scriptMeta.dir} className="mt-4 text-start">
            <h2
              className={cn(
                "text-2xl font-bold text-black",
                activeScript === "shahmukhi" ? "leading-[2.1]" : "leading-snug",
              )}
            >
              {word.content.word_text}
            </h2>
            {word.content.pronunciation_note ? (
              <p dir="ltr" className={cn("mt-2 text-xs text-neutral-600", scriptTextClass)}>
                {word.content.pronunciation_note}
              </p>
            ) : null}
          </div>
        ) : (
          <div className="mt-4">
            <p className="text-sm font-medium text-neutral-600">
              Word text in {scriptMeta.label} is not yet published.
            </p>
          </div>
        )}

        <p className="mt-3 text-base font-semibold text-black">{word.english_meaning}</p>

        {word.ipa ? (
          <p dir="ltr" className="mt-1 font-mono text-xs text-neutral-600">
            IPA: {word.ipa}
          </p>
        ) : null}
      </div>

      <div className="mt-5 flex items-center justify-between border-t border-neutral-200 pt-3">
        <span className="text-xs text-neutral-600">{scriptMeta.label}</span>
        <Link
          href={detailHref}
          className="inline-flex min-h-9 items-center rounded-sm border border-black bg-brand px-3 py-1.5 text-xs font-semibold text-black hover:bg-[#93e60d] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
        >
          View Word
        </Link>
      </div>
    </article>
  );
}
