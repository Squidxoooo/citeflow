/// <reference types="vite/client" />
import { useEffect, useRef, useState } from "react";
import {
  GlobalWorkerOptions,
  getDocument,
  Util,
  TextLayer,
  type PDFPageProxy,
} from "pdfjs-dist/legacy/build/pdf.mjs";
import { enablePdfSelection } from "./pdfSelection";
import worker from "pdfjs-dist/legacy/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = worker;

// Only highlight unique matches. PDF.js and the server can split a line differently.
const compact = (s: string) =>
  s
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\s\u00ad-]/gu, "");
async function highlight(
  page: PDFPageProxy,
  canvas: HTMLCanvasElement,
  scale: number,
  quote: string,
) {
  const match = compact(quote);
  if (match.length < 8) return;
  const { items } = await page.getTextContent();
  let text = "";
  const spans = items.flatMap((item) => {
    if (!("str" in item)) return [];
    const start = text.length;
    text += compact(item.str);
    return text.length === start ? [] : [{ item, start, end: text.length }];
  });
  const first = text.indexOf(match);
  if (first < 0 || text.lastIndexOf(match) !== first) return;
  const last = first + match.length;
  let top: number | undefined;
  const viewport = page.getViewport({ scale });
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "rgba(161,125,255,.28)";
  for (const { item, start, end } of spans) {
    if (end <= first || start >= last || item.dir !== "ltr") continue;
    const [a, b, , , x, y] = Util.transform(viewport.transform, item.transform);
    if (b !== 0 || a <= 0) continue;
    top ??= (y - a) / canvas.height;
    const unit = (item.width * scale) / (end - start);
    ctx.fillRect(
      x + unit * Math.max(0, first - start),
      y - a * 0.88,
      unit * (Math.min(end, last) - Math.max(first, start)),
      a * 1.1,
    );
  }
  return top;
}
export default function PdfPage({
  url,
  number,
  quote,
  zoom,
  failed,
}: {
  url: string;
  number: number;
  quote: string;
  zoom: number;
  failed: () => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(true);
  const [pdf, setPdf] =
    useState<Awaited<ReturnType<typeof getDocument>["promise"]>>();
  useEffect(() => {
    const task = getDocument({ url, maxImageSize: 16000000, enableXfa: false });
    let active = true;
    task.promise
      .then((doc) => {
        if (active) setPdf(doc);
      })
      .catch(() => {
        if (active) failed();
      });
    return () => {
      active = false;
      void task.destroy();
    };
  }, [url, failed]);
  useEffect(() => {
    if (!pdf) return;
    let stopped = false;
    let layer: TextLayer | undefined;
    let unbind: (() => void) | undefined;
    let resize: ResizeObserver | undefined;
    let render: ReturnType<PDFPageProxy["render"]> | undefined;
    const el = host.current!;
    el.replaceChildren();
    setBusy(true);
    async function paint() {
      const page = await pdf!.getPage(number);
      if (stopped) return;
      const { width, height } = page.getViewport({ scale: 1 });
      const scale = Math.min(
        Math.max(
          1,
          ((el.parentElement?.clientWidth || el.clientWidth) / width) *
            Math.min(2, window.devicePixelRatio),
        ) * zoom,
        Math.sqrt(8000000 / width / height),
        8192 / Math.max(width, height),
      );
      const viewport = page.getViewport({ scale });
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      canvas.setAttribute("aria-label", "PDF page " + number);
      render = page.render({ canvas, viewport });
      await render.promise;
      const top =
        quote && !stopped
          ? await highlight(page, canvas, scale, quote).catch(() => undefined)
          : undefined;
      if (!stopped) {
        const overlay = document.createElement("div");
        overlay.className = "textLayer";
        el.replaceChildren(canvas, overlay);
        // Use CSS pixels for selection. The canvas bitmap is independently
        // scaled for device pixel ratio and capped for memory on large pages.
        const natural = page.getViewport({ scale: 1 });
        const align = () =>
          overlay.style.setProperty(
            "--total-scale-factor",
            String((canvas.clientWidth / width) * natural.userUnit),
          );
        align();
        resize = new ResizeObserver(align);
        resize.observe(canvas);
        layer = new TextLayer({
          container: overlay,
          viewport: natural,
          textContentSource: page.streamTextContent(),
        });
        await layer.render();
        if (stopped) return;
        unbind = enablePdfSelection(overlay);
        setBusy(false);
        const sheet = el.parentElement;
        if (top !== undefined && sheet)
          sheet.scrollTop = Math.max(
            0,
            top * canvas.clientHeight - sheet.clientHeight * 0.35,
          );
      }
    }
    void paint().catch(() => {
      if (!stopped) failed();
    });
    return () => {
      stopped = true;
      render?.cancel();
      layer?.cancel();
      unbind?.();
      resize?.disconnect();
    };
  }, [pdf, number, quote, zoom, failed]);
  return (
    <>
      {busy && <p role="status">Opening page…</p>}
      <div
        className="pdf-canvas"
        ref={host}
        style={{ width: zoom * 100 + "%" }}
      />
    </>
  );
}
