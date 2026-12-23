import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ChevronLeft, ChevronRight, ExternalLink, X } from "lucide-react";
import {
  type View,
  type Rewrite,
  type Bench,
  request,
  message,
  nameOf,
} from "./api";

import { SideNotes } from "./Writing";
import { PassageTools } from "./PassageTools";
const pct = (n: number) => (n * 100).toFixed(1) + "%";

export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      aria-labelledby={titleId}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="dialog-inner">
        <div className="dialog-top">
          <h2 id={titleId}>{title}</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
const PdfPage = lazy(() =>
  import("./PdfPage").catch(() => ({
    default: ({ failed }: { failed: () => void }) => {
      useEffect(failed, [failed]);
      return <></>;
    },
  })),
);
const reflow = (text: string) =>
  text
    .replace(/(\p{L})-\s*\n\s*(?=\p{Ll})/gu, "$1")
    .replace(/\s+/g, " ")
    .trim();

// Keep running headers and headings out of the first paragraph. No source
// offsets are computed from this reflowed view.
function textBlocks(page: string, number: number) {
  const lines = page.split("\n");
  const prefix: string[] = [];
  if (
    lines.length > 1 &&
    lines[0].length < 110 &&
    lines[0].trimEnd().endsWith(String(number))
  )
    prefix.push(lines.shift()!);
  if (
    lines.length > 1 &&
    /^(?:\d+\.?\s+)?(?:introduction|abstract|summary|overview|methods?|results?|discussion|conclusions?|background|references)$/i.test(
      lines[0].trim(),
    )
  )
    prefix.push(lines.shift()!);
  return [
    ...prefix,
    ...lines
      .join("\n")
      .split(
        /\n\s*\n|(?<!\b[A-Z]\.)(?<=[.!?])\s+(?=[A-Z])|(?<=[a-z]\.\d{1,2})\s+(?=[A-Z])/,
      ),
  ]
    .map(reflow)
    .filter(Boolean);
}
export function PageViewer({
  view,
  close,
  rewrite,
}: {
  view: View;
  close: () => void;
  rewrite?: Rewrite;
}) {
  const [number, setNumber] = useState(view.number);
  const [full, setFull] = useState(view.start === undefined);
  const [zoom, setZoom] = useState(1);
  const [textView, setTextView] = useState(false);
  const [fallback, setFallback] = useState(false);
  const failed = useCallback(() => setFallback(true), []);
  const [page, setPage] = useState("");
  const [error, setError] = useState("");
  const url =
    view.localUrl ||
    view.temporary?.url ||
    "/api/library/" + view.doc.document_id + "/pdf";
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const ac = new AbortController();
    setPage("");
    setError("");
    if (view.localUrl) return;
    if (view.temporary) {
      setPage(
        view.temporary.pages[number - 1] || "No selectable text on this page.",
      );
      return;
    }
    request<{ text: string }>(
      "/api/library/" + view.doc.document_id + "/pages/" + number,
      { signal: ac.signal },
    )
      .then((p) => {
        if (!ac.signal.aborted)
          setPage(p.text || "No selectable text on this page.");
      })
      .catch((e) => {
        if (!ac.signal.aborted) setError(message(e));
      });
    return () => ac.abort();
  }, [number, view]);
  useEffect(() => {
    scroll.current?.scrollTo(0, 0);
  }, [number, full, textView]);
  const quote =
    view.number !== number
      ? ""
      : (view.quote ??
        (view.start !== undefined
          ? reflow(Array.from(page).slice(view.start, view.end).join(""))
          : ""));
  const [selection, setSelection] = useState("");
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    setSelection("");
    const root = container.current!;
    const regionSelector = ".textLayer, .transcript-text, blockquote.passage";
    let timer = 0,
      dragging = false;
    const ac = new AbortController();
    const options = { signal: ac.signal };
    function commit() {
      const range = window.getSelection(),
        region = root.querySelector(regionSelector);
      if (
        dragging ||
        !range ||
        !region ||
        !region.contains(range.anchorNode) ||
        !region.contains(range.focusNode)
      )
        return;
      setSelection(range.isCollapsed ? "" : reflow(range.toString()));
    }
    // Never change toolbar height, mount tools or read the entire selection
    // as each glyph is crossed. Touch handles may move after pointerup.
    root.addEventListener(
      "pointerdown",
      (e) => {
        if ((e.target as Element).closest(regionSelector)) dragging = true;
      },
      options,
    );
    function finish() {
      if (!dragging) return;
      dragging = false;
      clearTimeout(timer);
      timer = window.setTimeout(commit, 0);
    }
    window.addEventListener("pointerup", finish, options);
    window.addEventListener("pointercancel", finish, options);
    window.addEventListener("blur", finish, options);
    document.addEventListener(
      "selectionchange",
      () => {
        if (dragging) return;
        clearTimeout(timer);
        timer = window.setTimeout(commit, 100);
      },
      options,
    );
    return () => {
      ac.abort();
      clearTimeout(timer);
    };
  }, [number, zoom, full, textView, fallback]);
  const selected = selection || (!full ? quote : "");
  return (
    <Dialog title={full ? "Full page" : "Cited passage"} close={close}>
      <div className="source" data-full={full} ref={container}>
        <p className="paper-name">{nameOf(view.doc)}</p>
        <div className="page-controls">
          {full && (
            <button
              className="icon"
              aria-label="Previous page"
              disabled={number === 1}
              onClick={() => setNumber(number - 1)}
            >
              <ChevronLeft size={18} />
            </button>
          )}
          <span>
            Page {number} of {view.doc.pages}
          </span>
          {full && (
            <button
              className="icon"
              aria-label="Next page"
              disabled={number === view.doc.pages}
              onClick={() => setNumber(number + 1)}
            >
              <ChevronRight size={18} />
            </button>
          )}
          {full && !fallback && !textView && (
            <button
              className="zoom"
              onClick={() => setZoom(zoom === 1 ? 1.5 : zoom === 1.5 ? 2 : 1)}
              aria-label="Change zoom"
            >
              {zoom * 100}%
            </button>
          )}
          {full && !fallback && !view.localUrl && (
            <button
              className="zoom"
              aria-pressed={textView}
              onClick={() => setTextView(!textView)}
            >
              {textView ? "PDF view" : "Text view"}
            </button>
          )}
          <SideNotes doc={view.doc} page={number} quote={selected} />
          <a href={url + "#page=" + number} target="_blank" rel="noreferrer">
            Original PDF <ExternalLink size={14} />
          </a>
        </div>
        {full ? (
          <div className="sheet" ref={scroll}>
            {fallback || textView ? (
              <div className="transcript">
                {fallback && (
                  <p className="notice">
                    {view.localUrl
                      ? "Preview unavailable. Open the original PDF above."
                      : "Preview unavailable. Showing extracted text."}
                  </p>
                )}
                <div className="transcript-text">
                  {error ||
                    textBlocks(page, number).map((s, i) => <p key={i}>{s}</p>)}
                </div>
              </div>
            ) : (
              <Suspense fallback={<p role="status">Opening page…</p>}>
                <PdfPage
                  url={url}
                  number={number}
                  quote={quote}
                  zoom={zoom}
                  failed={failed}
                />
              </Suspense>
            )}
          </div>
        ) : (
          <blockquote className="passage">
            {error || quote || "Loading passage…"}
          </blockquote>
        )}
        {(full || quote) && (
          <PassageTools
            rewrite={rewrite}
            key={number + ":" + full + ":" + selected}
            doc={view.doc}
            page={number}
            quote={selected}
            pageText={page}
            pages={view.temporary?.pages}
            clear={
              selection
                ? () => {
                    window.getSelection()?.removeAllRanges();
                    setSelection("");
                  }
                : undefined
            }
          />
        )}
        {view.start !== undefined && (
          <button
            className="expand-page"
            onClick={() => {
              setFull(!full);
              setNumber(view.number);
              setZoom(1);
            }}
          >
            {full ? (
              <>
                <ChevronLeft size={16} />
                Back to passage
              </>
            ) : (
              <>
                Full page <ChevronRight size={16} />
              </>
            )}
          </button>
        )}
      </div>
    </Dialog>
  );
}

export function Evaluation() {
  const [data, setData] = useState<Bench | null>(null),
    [error, setError] = useState("");
  useEffect(() => {
    request<Bench>("/api/evaluation")
      .then(setData)
      .catch((e) => setError(message(e)));
  }, []);
  if (!data) return <p role="status">{error || "Loading evaluation…"}</p>;
  return (
    <>
      <div className="intro">
        <p>
          Library benchmark on five papers. Single-paper Ask uses a separate
          reader.
        </p>
      </div>
      <section className="benchmark">
        <h2>Retrieval comparison</h2>
        <p>
          {data.answerable} answerable questions · {data.passages} passages ·
          top five results
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Retriever</th>
                <th>Recall@5</th>
                <th>MRR@5</th>
                <th>Median</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(data.retrieval).map(([k, v]) => (
                <tr key={k}>
                  <td>
                    {k === "bm25" ? "BM25" : k === "dense" ? "Dense" : "Hybrid"}
                  </td>
                  <td>{pct(v.recall_at_5)}</td>
                  <td>{v.mrr_at_5.toFixed(3)}</td>
                  <td>{v.median_ms.toFixed(2)} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="benchmark">
        <h2>Library answer quality</h2>
        <dl className="metrics">
          <div>
            <dt>Answer token F1</dt>
            <dd>{data.answer.token_f1.toFixed(3)}</dd>
          </div>
          <div>
            <dt>Gold citation overlap</dt>
            <dd>
              {data.answer.citation_overlap_precision === null
                ? "—"
                : pct(data.answer.citation_overlap_precision)}
            </dd>
          </div>
          <div>
            <dt>Correct abstentions</dt>
            <dd>
              {data.answer.correct_abstentions} / {data.unanswerable}
            </dd>
          </div>
        </dl>
        <p>
          The reader returned answers for {data.answer.answered_positives} of{" "}
          {data.answerable} answerable questions. Each accepted quote maps back
          to a page. The overlap score checks whether that quote intersects the
          labeled evidence.
        </p>
        <a href="/api/evaluation" target="_blank" rel="noreferrer">
          Inspect individual predictions <ExternalLink size={14} />
        </a>
      </section>
    </>
  );
}
