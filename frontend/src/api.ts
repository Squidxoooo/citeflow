export type Doc = {
  document_id: string;
  filename: string;
  pages: number;
  passages: number;
  warnings: string[];
  metadata: {
    title?: string;
    authors?: string;
    year?: number;
    doi?: string;
    paper?: string;
  };
};
export type Passage = {
  chunk_id: string;
  document_id: string;
  source_filename: string;
  page_number: number;
  char_start: number;
  char_end: number;
  text: string;
};
export type Claim = {
  text: string;
  passage: Passage;
  char_start: number;
  char_end: number;
};
export type Excerpt = {
  page_number: number;
  char_start: number;
  char_end: number;
  text: string;
};
export type ReadingLine = { text: string; focus?: string; source: Excerpt };
export type Summary = {
  overview: ReadingLine | null;
  points: ReadingLine[];
  document_id: string;
  source_filename: string;
  excerpts: Excerpt[];
  warnings: string[];
};
export type Hit = { passage: Passage; score: number };
export type Results = { claims?: Claim[]; hits?: Hit[]; abstained?: boolean };
export type Paper = {
  doc: Doc;
  summary: Summary;
  temporary?: { pages: string[]; url: string };
};
export type View = {
  doc: Doc;
  number: number;
  start?: number;
  end?: number;
  temporary?: Paper["temporary"];
};
export type Bench = {
  papers: number;
  passages: number;
  questions: number;
  answerable: number;
  unanswerable: number;
  retrieval: Record<
    string,
    { recall_at_5: number; mrr_at_5: number; median_ms: number }
  >;
  answer: {
    token_f1: number;
    citation_overlap_precision: number | null;
    correct_abstentions: number;
    answered_positives: number;
    median_ms: number;
  };
};
export const nameOf = (d: Doc) =>
  d.metadata.title ||
  d.filename
    .replace(/\.pdf$/i, "")
    .replace(/_+/g, " ")
    .trim() ||
  d.filename;
export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    if (res.status === 422 && path.startsWith("/api/summarize")) {
      throw new Error(
        "We couldn’t read this PDF. Try an unlocked PDF with selectable text.",
      );
    }
    const detail = await res.json().catch(() => null);
    throw new Error(
      typeof detail?.detail === "string"
        ? detail.detail
        : "Request failed (" + res.status + "). Please retry.",
    );
  }
  return res.json();
}
export const message = (e: unknown) =>
  e instanceof TypeError
    ? "Check your connection and try again."
    : e instanceof Error
      ? e.message
      : "Unable to complete request.";
