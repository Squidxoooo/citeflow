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
    category?: string;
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
export type ReadingLine = {
  text: string;
  focus?: string;
  glossary?: boolean;
  source: Excerpt;
};
export type Rewrite = (
  question: string,
  line: ReadingLine,
  signal: AbortSignal,
) => Promise<ReadingLine | null>;
export type Summary = {
  overview: ReadingLine | null;
  metadata?: Doc["metadata"];
  sections: { kind: string; heading: string; lines: ReadingLine[] }[];
  outline?: { page: number; heading: string; lines: ReadingLine[] }[];
  prompts: string[];
  terms: { term: string; definition: string }[];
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
  quote?: string;
  localUrl?: string;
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

export const maxMiB = 50;
export const fileHint = "Choose one non-empty PDF up to " + maxMiB + " MB.";
export function validPaper(file: File) {
  return (
    file.name.toLowerCase().endsWith(".pdf") &&
    file.size > 0 &&
    file.size <= maxMiB * 1024 * 1024
  );
}
export async function fingerprint(data: ArrayBuffer) {
  const hash = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(hash), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}
async function readPages(
  file: File,
  signal?: AbortSignal,
  progress?: (label: string) => void,
) {
  // For large PDFs avoid uploading figures and parsing the original a second time.
  if (file.size >= 1024 * 1024 && globalThis.crypto?.subtle) {
    progress?.("Opening PDF…");
    const engine = await import("./extract").catch(() => null);
    signal?.throwIfAborted();
    if (engine) {
      const paper = await engine
        .extract(file, signal, progress)
        .catch((e: unknown) => {
          signal?.throwIfAborted();
          if (e instanceof engine.PaperLimit) throw e;
          return null;
        });
      signal?.throwIfAborted();
      if (paper) {
        progress?.("Building your summary…");
        const summary = await request<Summary>("/api/summarize-text", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(paper),
          signal,
        });
        return { pages: paper.pages, ...summary };
      }
    }
  }
  signal?.throwIfAborted();
  progress?.("Reading PDF on CiteFlow…");
  const form = new FormData();
  form.append("file", file);
  return request<Summary & { pages: string[] }>(
    "/api/summarize?include_pages=true",
    { method: "POST", body: form, signal },
  );
}
export async function readTemporary(
  file: File,
  signal?: AbortSignal,
  progress?: (label: string) => void,
): Promise<Paper> {
  if (!validPaper(file)) throw new Error(fileHint);
  const { pages, ...summary } = await readPages(file, signal, progress);
  if (!pages.some((text) => text.trim()))
    throw new Error(
      "No selectable text found. Try a text-based PDF instead of a scan.",
    );
  signal?.throwIfAborted();
  return {
    doc: {
      document_id: summary.document_id,
      filename: file.name,
      pages: pages.length,
      metadata: summary.metadata ?? {},
      passages: 0,
      warnings: summary.warnings,
    },
    summary,
    temporary: {
      pages,
      url: URL.createObjectURL(file.slice(0, file.size, "application/pdf")),
    },
  };
}
