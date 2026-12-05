import type { DifficultyLevel, PunjabiScript, ScriptMetadata } from "../types/learning";

const SHAHMUKHI_SCRIPT: ScriptMetadata = {
  id: "shahmukhi",
  label: "Shahmukhi",
  nativeLabel: "شاہ مکھی",
  dir: "rtl",
  lang: "pa-Arab",
};

const GURMUKHI_SCRIPT: ScriptMetadata = {
  id: "gurmukhi",
  label: "Gurmukhi",
  nativeLabel: "ਗੁਰਮੁਖੀ",
  dir: "ltr",
  lang: "pa-Guru",
};

const ROMAN_SCRIPT: ScriptMetadata = {
  id: "roman",
  label: "Roman Punjabi",
  nativeLabel: "Roman",
  dir: "ltr",
  lang: "pa-Latn",
};

export const DEFAULT_PUNJABI_SCRIPT: PunjabiScript = "shahmukhi";

export const PUNJABI_SCRIPTS: readonly ScriptMetadata[] = [
  SHAHMUKHI_SCRIPT,
  GURMUKHI_SCRIPT,
  ROMAN_SCRIPT,
] as const;

export const DIFFICULTY_OPTIONS: readonly {
  value: DifficultyLevel | "all";
  label: string;
}[] = [
  { value: "all", label: "All Levels" },
  { value: "beginner", label: "Beginner" },
  { value: "intermediate", label: "Intermediate" },
  { value: "advanced", label: "Advanced" },
] as const;

export function getScriptMetadata(script: PunjabiScript): ScriptMetadata {
  switch (script) {
    case "shahmukhi":
      return SHAHMUKHI_SCRIPT;
    case "gurmukhi":
      return GURMUKHI_SCRIPT;
    case "roman":
      return ROMAN_SCRIPT;
  }
}

/**
 * Return script-aware reading rhythm classes per DESIGN_SYSTEM.md.
 * Shahmukhi Nastaliq requires taller line-height and slightly wider word spacing.
 */
export function getScriptTextClass(script: PunjabiScript): string {
  switch (script) {
    case "shahmukhi":
      return "leading-[2.2] [word-spacing:0.15em]";
    case "gurmukhi":
      return "leading-[1.75]";
    case "roman":
      return "leading-[1.7]";
  }
}

export function parsePunjabiScript(value: string | null): PunjabiScript {
  if (value === "shahmukhi" || value === "gurmukhi" || value === "roman") {
    return value;
  }
  return DEFAULT_PUNJABI_SCRIPT;
}

export function parseDifficultyLevel(value: string | null): DifficultyLevel | "all" {
  if (value === "beginner" || value === "intermediate" || value === "advanced") {
    return value;
  }
  return "all";
}

export function formatDifficultyLabel(level: DifficultyLevel): string {
  switch (level) {
    case "beginner":
      return "Beginner";
    case "intermediate":
      return "Intermediate";
    case "advanced":
      return "Advanced";
  }
}
