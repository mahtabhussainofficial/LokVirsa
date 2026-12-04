import { cn } from "@/lib/utils";

import { PUNJABI_SCRIPTS } from "../lib/scripts";
import type { PunjabiScript } from "../types/learning";

interface ScriptSwitcherProps {
  activeScript: PunjabiScript;
  onChange: (script: PunjabiScript) => void;
}

export function ScriptSwitcher({ activeScript, onChange }: ScriptSwitcherProps) {
  return (
    <div role="group" aria-label="Choose Punjabi script" className="flex flex-wrap gap-2">
      {PUNJABI_SCRIPTS.map((script) => {
        const isActive = script.id === activeScript;
        return (
          <button
            key={script.id}
            type="button"
            aria-pressed={isActive}
            onClick={() => {
              if (!isActive) {
                onChange(script.id);
              }
            }}
            className={cn(
              "inline-flex min-h-11 items-center gap-2.5 rounded-sm border px-4 py-2 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black",
              isActive
                ? "border-black bg-brand text-black"
                : "border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100 hover:text-black",
            )}
          >
            <span>{script.label}</span>
            <span
              lang={script.lang}
              dir={script.dir}
              className="text-xs font-normal text-neutral-800"
            >
              {script.nativeLabel}
            </span>
          </button>
        );
      })}
    </div>
  );
}
