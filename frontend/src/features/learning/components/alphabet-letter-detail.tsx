import Link from "next/link";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { formatDifficultyLabel, getScriptMetadata, getScriptTextClass } from "../lib/scripts";
import type { AlphabetLetter, PunjabiScript } from "../types/learning";

interface AlphabetLetterDetailProps {
  letter: AlphabetLetter;
  activeScript: PunjabiScript;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  onClose: () => void;
}

export function AlphabetLetterDetail({
  letter,
  activeScript,
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
  onClose,
}: AlphabetLetterDetailProps) {
  const scriptMeta = getScriptMetadata(activeScript);
  const scriptTextClass = getScriptTextClass(activeScript);
  const content = letter.content;

  return (
    <section
      aria-label="Selected letter details"
      className="border-4 border-double border-neutral-400 bg-white p-5 sm:p-7"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-neutral-200 pb-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-block rounded-sm border border-black bg-brand px-2.5 py-0.5 text-xs font-semibold text-black">
            {content ? `Letter #${content.letter_order}` : "Missing Script Translation"}
          </span>
          <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-0.5 text-xs font-medium text-black">
            {formatDifficultyLabel(letter.difficulty_level)}
          </span>
          {letter.ipa ? (
            <span
              dir="ltr"
              className="rounded-sm border border-neutral-300 bg-white px-2.5 py-0.5 font-mono text-xs text-black"
            >
              IPA: {letter.ipa}
            </span>
          ) : null}
        </div>

        <Button type="button" variant="outline" size="sm" onClick={onClose}>
          Close
        </Button>
      </div>

      {content ? (
        <div className="mt-6 grid gap-6 sm:grid-cols-[180px_1fr] sm:items-center">
          <div
            lang={scriptMeta.lang}
            dir={scriptMeta.dir}
            className="flex min-h-40 items-center justify-center rounded-sm border border-neutral-300 bg-neutral-100 p-6"
          >
            <span
              className={cn(
                "text-6xl font-bold text-black sm:text-7xl",
                activeScript === "shahmukhi" ? "leading-[1.9]" : "leading-none",
              )}
            >
              {content.character}
            </span>
          </div>

          <div lang={scriptMeta.lang} dir={scriptMeta.dir} className="space-y-4 text-start">
            <div>
              <p className="text-xs font-semibold tracking-wide text-neutral-600 uppercase" dir="ltr">
                {scriptMeta.label} Letter
              </p>
              <h2
                className={cn(
                  "mt-1 text-2xl font-bold text-black sm:text-3xl",
                  activeScript === "shahmukhi" ? "leading-[2.1]" : "leading-snug",
                )}
              >
                {content.letter_name}
              </h2>
            </div>

            <div dir="ltr" className="rounded-sm border border-neutral-200 bg-neutral-100 p-4">
              <p className="text-xs font-semibold tracking-wide text-neutral-700 uppercase">
                Pronunciation & Sound Guide
              </p>
              {content.pronunciation_note ? (
                <p className={cn("mt-1.5 text-sm text-black", scriptTextClass)}>
                  {content.pronunciation_note}
                </p>
              ) : (
                <p className="mt-1.5 text-sm text-neutral-600">
                  No pronunciation note is published for this letter yet.
                </p>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-6 rounded-sm border border-neutral-200 bg-neutral-100 p-5">
          <h2 className="text-lg font-bold text-black">
            Not Yet Available in {scriptMeta.label}
          </h2>
          <p className="mt-1.5 text-sm text-neutral-700">
            This alphabet entry is published, but no {scriptMeta.label} character or pronunciation
            note has been published for it yet.
          </p>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-neutral-200 pt-4">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!hasPrevious}
          onClick={onPrevious}
        >
          Previous Letter
        </Button>

        <Link
          href={`/learn/words?script=${activeScript}&starting_letter_id=${encodeURIComponent(letter.id)}`}
          className="inline-flex min-h-9 items-center rounded-sm border border-neutral-300 bg-white px-3.5 py-2 text-xs font-semibold text-black hover:bg-neutral-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
        >
          Words Starting With This Letter
        </Link>

        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={!hasNext}
          onClick={onNext}
        >
          Next Letter
        </Button>
      </div>
    </section>
  );
}
