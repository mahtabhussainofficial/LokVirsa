import type { Metadata } from "next";

import { KidsZoneCategoriesView } from "@/features/learning/components/kids-zone-categories-view";

export const metadata: Metadata = {
  title: "Kids Zone — LokVirsa",
  description:
    "Browse published Punjabi learning categories for children across Shahmukhi, Gurmukhi, and Roman Punjabi.",
};

export default function LearnPage() {
  return <KidsZoneCategoriesView />;
}
