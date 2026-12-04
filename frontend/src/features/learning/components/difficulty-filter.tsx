import { cn } from "@/lib/utils";

import { DIFFICULTY_OPTIONS } from "../lib/scripts";
import type { DifficultyLevel } from "../types/learning";

interface DifficultyFilterProps {
  value: DifficultyLevel | "all";
  onChange: (value: DifficultyLevel | "all") => void;
}

export function DifficultyFilter({ value, onChange }: DifficultyFilterProps) {
  return (
    <div role="group" aria-label="Filter by difficulty level" className="flex flex-wrap gap-2">
      {DIFFICULTY_OPTIONS.map((option) => {
        const isSelected = value === option.value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={isSelected}
            onClick={() => {
              if (!isSelected) {
                onChange(option.value);
              }
            }}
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
  );
}
