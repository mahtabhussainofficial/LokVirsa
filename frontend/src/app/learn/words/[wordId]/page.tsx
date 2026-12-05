import type { Metadata } from "next";
import { Suspense } from "react";

import { WordDetailView } from "@/features/learning/components/word-detail-view";

export const metadata: Metadata = {
  title: "Word Detail — Kids Zone — LokVirsa",
  description:
    "Inspect a published Punjabi vocabulary word, pronunciation guide, and example sentences.",
};

interface WordDetailPageProps {
  params: Promise<{
    wordId: string;
  }>;
}

export default async function WordDetailPage({ params }: WordDetailPageProps) {
  const { wordId } = await params;

  return (
    <Suspense
      fallback={
        <section className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
          <p className="text-sm text-neutral-600">Loading vocabulary word...</p>
        </section>
      }
    >
      <WordDetailView wordId={wordId} />
    </Suspense>
  );
}
