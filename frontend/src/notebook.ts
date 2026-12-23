import type { Doc } from "./api";

export type Evidence = {
  doc: Doc;
  page: number;
  quote: string;
  question?: string;
  answer?: string;
  kind: "Finding" | "Passage" | "Answer" | "Explanation" | "Glossary";
};
export type Note = Evidence & {
  id: string;
  created: number;
  memo: string;
  tags: string[];
};

export const prefix = "citeflow:note:v1:";
export function citation({ doc, page }: Evidence) {
  const { authors, title, year, doi } = doc.metadata;
  return [
    authors,
    year && "(" + year + ").",
    title || doc.filename,
    "p. " + page,
    doi && /^10\.\d{4,9}\/\S+$/.test(doi) ? "https://doi.org/" + doi : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

export function sameEvidence(a: Evidence, b: Evidence) {
  return (
    a.doc.document_id === b.doc.document_id &&
    a.page === b.page &&
    a.quote.replace(/\s+/g, " ").trim() ===
      b.quote.replace(/\s+/g, " ").trim() &&
    a.kind === b.kind &&
    a.answer === b.answer &&
    a.question === b.question
  );
}

// Copy only the cited material. A View or Paper may also hold a blob URL and every page.
export function createNote({
  doc,
  page,
  quote,
  answer,
  question,
  kind,
}: Evidence): Note {
  const { document_id, filename, pages, metadata } = doc;
  const { title, authors, year, doi } = metadata;
  return {
    id: crypto.randomUUID(),
    created: Date.now(),
    page,
    quote,
    answer,
    question,
    kind,
    doc: {
      document_id,
      filename,
      pages,
      metadata: { title, authors, year, doi },
      warnings: [],
      passages: 0,
    },
    memo: "",
    tags: [],
  };
}

export function readNotes(storage: Storage) {
  const notes: Note[] = [];
  let damaged = false;
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i);
    if (!key?.startsWith(prefix)) continue;
    try {
      const n = JSON.parse(storage.getItem(key) ?? "");
      if (
        !n ||
        prefix + n.id !== key ||
        typeof n.id !== "string" ||
        typeof n.doc?.document_id !== "string" ||
        !/^[a-f\d]{64}$/.test(n.doc.document_id) ||
        typeof n.doc.filename !== "string" ||
        !n.doc.metadata ||
        !["title", "authors", "doi"].every(
          (k) =>
            n.doc.metadata[k] == null || typeof n.doc.metadata[k] === "string",
        ) ||
        !Number.isInteger(n.page) ||
        n.page < 1 ||
        n.page > n.doc.pages ||
        !Number.isInteger(n.doc.pages) ||
        !Number.isFinite(n.created) ||
        !Array.isArray(n.tags) ||
        !n.tags.every((t: unknown) => typeof t === "string") ||
        ![n.memo, n.quote, n.kind, n.question ?? "", n.answer ?? ""].every(
          (v) => typeof v === "string",
        )
      )
        throw Error();
      notes.push(n);
    } catch {
      damaged = true;
    }
  }
  return { notes: notes.sort((a, b) => b.created - a.created), damaged };
}
export function splitTags(input: string) {
  return [
    ...new Set(
      input
        .split(",")
        .map((t) => t.trim().replace(/^#/, "").toLowerCase())
        .filter(Boolean),
    ),
  ];
}
export function filterNotes(notes: Note[], query: string) {
  const terms = query.trim().toLowerCase().split(/\s+/);
  return notes.filter((n) => {
    const text = [
      citation(n),
      n.quote,
      n.question,
      n.answer,
      n.memo,
      n.kind,
      ...n.tags,
    ]
      .join(" ")
      .toLowerCase();
    return terms.every((t) =>
      t.startsWith("#") ? n.tags.includes(t.slice(1)) : text.includes(t),
    );
  });
}

// Escaping keeps content pasted from untrusted PDFs inert in Markdown previews.
function plain(s: string) {
  return s
    .replace(/[\\<>*_\x60#[\]~!|&]/g, "\\$&")
    .replace(/\s+/g, " ")
    .trim();
}
export function markdown(notes: Note[]) {
  return (
    [
      "# CiteFlow research notebook",
      ...notes.map((n) =>
        [
          "## " + plain(citation(n)),
          n.question && "**Question** " + plain(n.question),
          n.answer && "**" + n.kind + "** " + plain(n.answer),
          "> " + plain(n.quote),
          n.memo && "**My note** " + n.memo.split("\n").map(plain).join("  \n"),
          n.tags.map((t) => "#" + plain(t)).join(" "),
        ]
          .filter(Boolean)
          .join("\n\n"),
      ),
    ].join("\n\n") + "\n"
  );
}
