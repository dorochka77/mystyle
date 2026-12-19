export type SeoCategory = "strizhki" | "okrashivanie" | "blog" | "service";

export interface SeoSubsection {
  heading: string;
  paragraphs: string[];
  bullets?: string[];
}

export interface SeoSection {
  id: string;
  heading: string;
  paragraphs: string[];
  bullets?: string[];
  subsections?: SeoSubsection[];
}

export interface FitRow {
  criteria: string;
  fits: string;
  alternative: string;
}

export interface MasterPhrase {
  label: string;
  phrase: string;
}

export interface SeoFaqItem {
  q: string;
  a: string;
}

export interface QuickFact {
  label: string;
  value: string;
}

export interface SeoPageData {
  slug: string;
  path: string;
  category: SeoCategory;
  schemaType: "Article" | "Service";
  title: string;
  description: string;
  h1: string;
  shortTitle: string;
  cardSummary: string;
  badge: string;
  lead: string;
  quickFacts: QuickFact[];
  sections: SeoSection[];
  fitTableTitle: string;
  fitTable: FitRow[];
  masterTitle: string;
  masterIntro: string;
  masterPhrases: MasterPhrase[];
  faq: SeoFaqItem[];
  relatedPaths: string[];
  ctaHeading: string;
  ctaText: string;
  updatedAt: string;
}

export interface HubPageData {
  path: "/strizhki" | "/okrashivanie" | "/blog";
  category: "strizhki" | "okrashivanie" | "blog";
  title: string;
  description: string;
  h1: string;
  badge: string;
  lead: string;
  introParagraphs: string[];
  faq: SeoFaqItem[];
  ctaHeading: string;
  ctaText: string;
  updatedAt: string;
}
