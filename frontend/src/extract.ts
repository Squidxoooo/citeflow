/// <reference types="vite/client" />
import {
  GlobalWorkerOptions,
  getDocument,
} from "pdfjs-dist/legacy/build/pdf.mjs";
import worker from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = worker;

export class PaperLimit extends Error {}

// arXiv exports frequently have an empty Title. Only use a prominent
// first-page heading if it is clearly larger than the body of the paper.
type Fragment = { str: string; height: number; hasEOL: boolean };
function displayTitle(items: Fragment[]) {
  const heights = items
    .filter((item) => item.str.trim())
    .map((item) => item.height)
    .sort((a, b) => a - b);
  const body = heights[Math.floor(heights.length / 2)];
  const largest = heights[heights.length - 1];
  if (!body || largest < 1.23 * body) return "";
  let title = "";
  for (const item of items.slice(0, 100)) {
    if (item.str.trim() && item.height < largest * 0.95) {
      if (title.trim()) break;
      continue;
    }
    title += item.str + (item.hasEOL ? " " : "");
  }
  return title.trim();
}

// PDF.js transfers the buffer to its worker. Hash it first for Compare's
// duplicate check. The original File remains available to the page viewer.
export async function extract(
  file: File,
  signal: AbortSignal | undefined,
  progress?: (label: string) => void,
) {
  const data = await file.arrayBuffer();
  signal?.throwIfAborted();
  const hash = await crypto.subtle.digest("SHA-256", data);
  const fingerprint = Array.from(new Uint8Array(hash), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  signal?.throwIfAborted();
  const job = getDocument({ data, enableXfa: false, maxImageSize: 16000000 });
  let stopping: Promise<void> | undefined;
  const stop = () => {
    stopping ??= job.destroy();
  };
  signal?.addEventListener("abort", stop, { once: true });
  try {
    const pdf = await job.promise;
    if (pdf.numPages > 500)
      throw new PaperLimit("Choose a PDF with up to 500 pages.");
    const metadata = await pdf.getMetadata().catch(() => null);
    const info = metadata?.info as { Title?: unknown } | undefined;
    let title = typeof info?.Title === "string" ? info.Title.trim() : "";
    if (title.length > 260) title = "";
    let size = 0;
    const pages: string[] = [];
    for (let n = 1; n <= pdf.numPages; n++) {
      signal?.throwIfAborted();
      progress?.(`Reading page ${n} of ${pdf.numPages}`);
      const page = await pdf.getPage(n);
      const { items } = await page.getTextContent();
      if (n === 1 && (!title || !title.includes(" "))) {
        const first = displayTitle(
          items.flatMap((item) =>
            "str" in item &&
            item.transform[0] > 0 &&
            !item.str.startsWith("arXiv:")
              ? [item]
              : [],
          ),
        );
        if (first.length <= 260) title = first;
      }
      // Keep PDF.js spacing and physical page boundaries intact. All citation
      // offsets refer to these exact strings, including empty pages.
      const text = items
        .map((item) =>
          "str" in item ? item.str + (item.hasEOL ? "\n" : "") : "",
        )
        .join("")
        .trim();
      page.cleanup();
      size += Array.from(text).length;
      if (size > 1_000_000)
        throw new PaperLimit(
          "Choose a PDF with up to 1,000,000 extracted characters.",
        );
      pages.push(text);
    }
    if (!size) throw new Error("No text available");
    return { filename: file.name, pages, title, fingerprint };
  } finally {
    signal?.removeEventListener("abort", stop);
    stop();
    await stopping?.catch(() => {});
  }
}
