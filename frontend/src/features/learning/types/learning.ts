export type PunjabiScript = "shahmukhi" | "gurmukhi" | "roman";

export type DifficultyLevel = "beginner" | "intermediate" | "advanced";

export interface CategoryScriptContent {
  script: PunjabiScript;
  title: string;
  description: string | null;
}

export interface LearningCategory {
  id: string;
  slug: string;
  difficulty_level: DifficultyLevel;
  sort_order: number;
  icon_path: string | null;
  content: CategoryScriptContent | null;
}

export interface CategoryListQuery {
  script: PunjabiScript;
  difficulty_level?: DifficultyLevel;
  limit?: number;
  offset?: number;
}

export interface ScriptMetadata {
  id: PunjabiScript;
  label: string;
  nativeLabel: string;
  dir: "rtl" | "ltr";
  lang: string;
}
