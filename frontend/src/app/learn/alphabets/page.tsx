import type { Metadata } from "next";

import { AlphabetLearningView } from "@/features/learning/components/alphabet-learning-view";

export const metadata: Metadata = {
  title: "Punjabi Alphabet — Kids Zone — LokVirsa",
  description:
    "Learn Punjabi alphabet letters in Shahmukhi, Gurmukhi, and Roman Punjabi with pronunciation notes.",
};

export default function AlphabetPage() {
  return <AlphabetLearningView />;
}
