export type PunjabiScript = "shahmukhi" | "gurmukhi" | "roman";

export type DifficultyLevel = "beginner" | "intermediate" | "advanced";

export type LessonStepType = "letter_intro" | "word_card" | "sentence_practice";

export interface ScriptMetadata {
  id: PunjabiScript;
  label: string;
  nativeLabel: string;
  dir: "rtl" | "ltr";
  lang: string;
}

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

export interface AlphabetScriptContent {
  script: PunjabiScript;
  character: string;
  letter_name: string;
  letter_order: number;
  pronunciation_note: string | null;
}

export interface AlphabetLetter {
  id: string;
  category_id: string;
  ipa: string | null;
  difficulty_level: DifficultyLevel;
  audio_path: string | null;
  image_path: string | null;
  content: AlphabetScriptContent | null;
}

export interface WordScriptContent {
  script: PunjabiScript;
  word_text: string;
  starting_letter_id: string | null;
  pronunciation_note: string | null;
}

export interface VocabularyWordSummary {
  id: string;
  category_id: string;
  difficulty_level: DifficultyLevel;
  part_of_speech: string | null;
  english_meaning: string;
  ipa: string | null;
  audio_path: string | null;
  image_path: string | null;
  content: WordScriptContent | null;
}

export interface ExampleSentenceScriptContent {
  script: PunjabiScript;
  sentence_text: string;
  pronunciation_note: string | null;
}

export interface ExampleSentence {
  id: string;
  difficulty_level: DifficultyLevel;
  sort_order: number;
  english_translation: string;
  audio_path: string | null;
  content: ExampleSentenceScriptContent | null;
}

export interface VocabularyWordDetail extends VocabularyWordSummary {
  example_sentences: ExampleSentence[];
}

export interface LessonScriptContent {
  script: PunjabiScript;
  title: string;
  summary: string | null;
}

export interface LessonSummary {
  id: string;
  category_id: string;
  slug: string;
  difficulty_level: DifficultyLevel;
  sort_order: number;
  estimated_minutes: number;
  content: LessonScriptContent | null;
}

export interface LessonStep {
  id: string;
  step_order: number;
  step_type: LessonStepType;
  letter: AlphabetLetter | null;
  word: VocabularyWordSummary | null;
  sentence: ExampleSentence | null;
}

export interface LessonDetail extends LessonSummary {
  steps: LessonStep[];
}

export interface CategoryListQuery {
  script: PunjabiScript;
  difficulty_level?: DifficultyLevel;
  limit?: number;
  offset?: number;
}

export interface AlphabetListQuery {
  script: PunjabiScript;
  category_id?: string;
  difficulty_level?: DifficultyLevel;
  limit?: number;
  offset?: number;
}

export interface WordListQuery {
  script: PunjabiScript;
  category_id?: string;
  difficulty_level?: DifficultyLevel;
  starting_letter_id?: string;
  limit?: number;
  offset?: number;
}

export interface LessonListQuery {
  script: PunjabiScript;
  category_id?: string;
  difficulty_level?: DifficultyLevel;
  limit?: number;
  offset?: number;
}

export interface ScriptOnlyQuery {
  script: PunjabiScript;
}
