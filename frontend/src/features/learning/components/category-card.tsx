import Link from "next/link";

import { cn } from "@/lib/utils";

import { formatDifficultyLabel, getScriptMetadata, getScriptTextClass } from "../lib/scripts";
import type { LearningCategory, PunjabiScript } from "../types/learning";

interface CategoryCardProps {
  category: LearningCategory;
  activeScript: PunjabiScript;
  index: number;
}

export function CategoryCard({ category, activeScript, index }: CategoryCardProps) {
  const scriptMeta = getScriptMetadata(activeScript);
  const scriptTextClass = getScriptTextClass(activeScript);
  const displayOrder = String(index + 1).padStart(2, "0");

  return (
    <article className="flex min-h-44 flex-col justify-between rounded-sm border border-neutral-300 bg-white p-5">
      <div>
        <div className="flex items-center justify-between gap-2 border-b border-neutral-200 pb-3">
          <span className="text-xs font-semibold tracking-wider text-neutral-600">
            {displayOrder}
          </span>
          <span className="rounded-sm border border-neutral-300 bg-neutral-100 px-2.5 py-0.5 text-xs font-medium text-black">
            {formatDifficultyLabel(category.difficulty_level)}
          </span>
        </div>

        {category.content ? (
          <div lang={scriptMeta.lang} dir={scriptMeta.dir} className="mt-4 text-start">
            <h2
              className={cn(
                "text-xl font-bold text-black",
                activeScript === "shahmukhi" ? "leading-[2.1]" : "leading-snug",
              )}
            >
              {category.content.title}
            </h2>
            {category.content.description ? (
              <p className={cn("mt-2.5 text-sm text-neutral-700", scriptTextClass)}>
                {category.content.description}
              </p>
            ) : null}
          </div>
        ) : (
          <div className="mt-4">
            <h2 className="text-lg font-bold text-black">{category.slug}</h2>
            <p className="mt-2 text-sm text-neutral-600">
              Content in {scriptMeta.label} is not yet published for this category.
            </p>
          </div>
        )}
      </div>

      <div className="mt-5 flex items-center justify-between border-t border-neutral-200 pt-3 text-xs text-neutral-600">
        <span>{category.slug}</span>
        {category.slug === "punjabi-alphabet" ? (
          <Link
            href="/learn/alphabets"
            className="inline-flex min-h-8 items-center rounded-sm border border-black bg-brand px-2.5 py-1 font-semibold text-black hover:bg-[#93e60d] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
          >
            Open Alphabet
          </Link>
        ) : (
          <Link
            href={`/learn/words?script=${activeScript}&category_id=${encodeURIComponent(category.id)}`}
            className="inline-flex min-h-8 items-center rounded-sm border border-black bg-brand px-2.5 py-1 font-semibold text-black hover:bg-[#93e60d] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black"
          >
            Open Words
          </Link>
        )}
      </div>
    </article>
  );
}
