import type { Metadata } from "next";
import { Suspense } from "react";

import { VocabularyLearningView } from "@/features/learning/components/vocabulary-learning-view";

export const metadata: Metadata = {
  title: "Punjabi Vocabulary — Kids Zone — LokVirsa",
  description:
    "Browse published Punjabi vocabulary words across Shahmukhi, Gurmukhi, and Roman Punjabi with category and starting-letter filters.",
};

export default function VocabularyPage() {
  return (
    <Suspense
      fallback={
        <section className="mx-auto max-w-5xl px-4 py-10 sm:px-6 sm:py-14">
          <p className="text-sm text-neutral-600">Loading Punjabi vocabulary...</p>
        </section>
      }
    >
      <VocabularyLearningView />
    </Suspense>
  );
}
