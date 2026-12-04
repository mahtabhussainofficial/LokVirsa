import { cn } from "@/lib/utils";

import { getScriptMetadata } from "../lib/scripts";
import type { AlphabetLetter, PunjabiScript } from "../types/learning";

interface AlphabetLetterTileProps {
  letter: AlphabetLetter;
  activeScript: PunjabiScript;
  isSelected: boolean;
  onSelect: (letterId: string) => void;
}

export function AlphabetLetterTile({
  letter,
  activeScript,
  isSelected,
  onSelect,
}: AlphabetLetterTileProps) {
  const scriptMeta = getScriptMetadata(activeScript);
  const content = letter.content;
  const orderLabel = content ? String(content.letter_order).padStart(2, "0") : "—";

  const accessibleLabel = content
    ? `Letter ${content.letter_order}: ${content.letter_name}${letter.ipa ? `, sound ${letter.ipa}` : ""}`
    : `Letter without ${scriptMeta.label} translation${letter.ipa ? `, sound ${letter.ipa}` : ""}`;

  return (
    <button
      type="button"
      aria-pressed={isSelected}
      aria-label={accessibleLabel}
      onClick={() => onSelect(letter.id)}
      className={cn(
        "flex min-h-36 flex-col justify-between rounded-sm border p-3.5 text-start transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black",
        isSelected
          ? "border-black bg-brand text-black"
          : "border-neutral-300 bg-white text-black hover:bg-neutral-100",
      )}
    >
      <div className="flex w-full items-center justify-between gap-2 text-xs">
        <span
          className={cn(
            "font-semibold tracking-wider",
            isSelected ? "text-black" : "text-neutral-600",
          )}
        >
          {orderLabel}
        </span>
        {letter.ipa ? (
          <span
            dir="ltr"
            className={cn(
              "rounded-sm border px-1.5 py-0.5 font-mono text-[11px]",
              isSelected
                ? "border-black bg-white text-black"
                : "border-neutral-200 bg-neutral-100 text-neutral-700",
            )}
          >
            {letter.ipa}
          </span>
        ) : null}
      </div>

      {content ? (
        <div
          lang={scriptMeta.lang}
          dir={scriptMeta.dir}
          className="flex w-full flex-col items-center py-2 text-center"
        >
          <span
            className={cn(
              "text-4xl font-bold text-black sm:text-5xl",
              activeScript === "shahmukhi" ? "leading-[1.9]" : "leading-tight",
            )}
          >
            {content.character}
          </span>
          <span
            className={cn(
              "mt-2 text-xs font-semibold",
              isSelected ? "text-black" : "text-neutral-800",
              activeScript === "shahmukhi" ? "leading-[1.9]" : "leading-snug",
            )}
          >
            {content.letter_name}
          </span>
        </div>
      ) : (
        <div className="flex w-full flex-col items-center py-4 text-center">
          <span className="text-2xl font-bold text-neutral-500" aria-hidden="true">
            —
          </span>
          <span className="mt-2 text-xs text-neutral-600">
            No {scriptMeta.label} text
          </span>
        </div>
      )}
    </button>
  );
}
