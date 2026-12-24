export const writingKey = "citeflow:writing:v1:";
export const colors = ["Default", "Amber", "Rose", "Mint", "Lavender"] as const;
export type Draft = {
  id: string;
  title: string;
  body: string;
  updated: number;
  pinned: boolean;
  color: (typeof colors)[number];
  paper?: string;
  paperId?: string;
};
export function newDraft(paperId?: string, paper?: string): Draft {
  return {
    id: crypto.randomUUID(),
    title: "",
    body: "",
    updated: 0,
    pinned: false,
    color: "Default",
    paperId,
    paper,
  };
}
export function readWriting(storage: Storage, paperId?: string) {
  const drafts: Draft[] = [];
  let damaged = false;
  for (let i = 0; i < storage.length; i++) {
    const k = storage.key(i);
    if (!k?.startsWith(writingKey)) continue;
    try {
      const d = JSON.parse(storage.getItem(k) ?? "");
      if (
        typeof d?.id !== "string" ||
        writingKey + d.id !== k ||
        typeof d.title !== "string" ||
        typeof d.body !== "string" ||
        !Number.isFinite(d.updated) ||
        typeof d.pinned !== "boolean" ||
        !colors.includes(d.color) ||
        (d.paper != null && typeof d.paper !== "string") ||
        (d.paperId != null && typeof d.paperId !== "string")
      )
        throw new Error();
      if (!paperId || paperId === d.paperId) drafts.push(d);
    } catch {
      damaged = true;
    }
  }
  return {
    drafts: drafts.sort(
      (a, b) => Number(b.pinned) - Number(a.pinned) || b.updated - a.updated,
    ),
    damaged,
  };
}
export function draftName(d: Draft) {
  return (
    d.title.trim() ||
    d.body.trim().split("\n")[0].slice(0, 60) ||
    "Untitled note"
  );
}
// Only escape paper-supplied text. Keep the user's Markdown formatting.
export function escapeSource(text: string) {
  return text
    .replace(/[\\<>*_\x60#[\]~!|&]/g, "\\$&")
    .replace(/\s+/g, " ")
    .trim();
}
export function asMarkdown(d: Draft) {
  return (
    [
      "# " + (d.title.trim() || "Untitled note"),
      d.paper && "*" + escapeSource(d.paper) + "*",
      d.body,
    ]
      .filter(Boolean)
      .join("\n\n") + "\n"
  );
}
