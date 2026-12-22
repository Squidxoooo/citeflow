import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, X } from "lucide-react";
import { type View, type Bench, request, message, nameOf } from "./api";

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
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      aria-labelledby="dialog-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="dialog-inner">
        <div className="dialog-top">
          <h2 id="dialog-title">{title}</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function PageViewer({
  view,
  close,
  change,
}: {
  view: View;
  close: () => void;
  change: (v: View) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [page, setPage] = useState(""),
    [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setExpanded(false);
    setPage("");
    setError("");
    if (view.temporary) {
      setPage(
        view.temporary.pages[view.number - 1] ||
          "This page has no selectable text.",
      );
      return;
    }
    request<{ text: string; status: string }>(
      "/api/library/" + view.doc.document_id + "/pages/" + view.number,
    )
      .then((p) => {
        if (active) setPage(p.text || "[No extractable text on this page.]");
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, [view]);
  const highlight = useRef<HTMLElement>(null);
  useEffect(() => {
    if (page) highlight.current?.scrollIntoView({ block: "center" });
  }, [page, view, expanded]);
  const chars = Array.from(page);
  const focused = view.start !== undefined && view.end !== undefined;
  const canExpand = focused && (view.start! > 0 || view.end! < chars.length);
  // Preserve the original code points around the exact highlighted span.
  const context = (text: string) =>
    text.replace(/\n[ \t]*\n+|\s+(?=\d{1,2}[.)]\s+[A-Z]|• )/g, "\n\n");
  return (
    <Dialog title="Source page" close={close}>
      <h2 className="paper-name">{nameOf(view.doc)}</h2>
      <div className="page-controls">
        <span>
          Page {view.number} of {view.doc.pages}
        </span>
        <button
          className="icon"
          disabled={view.number === 1}
          aria-label="Previous page"
          onClick={() =>
            change({
              doc: view.doc,
              temporary: view.temporary,
              number: view.number - 1,
            })
          }
        >
          <ChevronLeft />
        </button>
        <button
          className="icon"
          disabled={view.number === view.doc.pages}
          aria-label="Next page"
          onClick={() =>
            change({
              doc: view.doc,
              temporary: view.temporary,
              number: view.number + 1,
            })
          }
        >
          <ChevronRight />
        </button>
        <a
          href={
            (view.temporary?.url ||
              "/api/library/" + view.doc.document_id + "/pdf") +
            "#page=" +
            view.number
          }
          target="_blank"
          rel="noreferrer"
        >
          Original PDF <ExternalLink size={14} />
        </a>
      </div>
      <div key={view.number} className="page-text">
        {error ||
          (page ? (
            focused ? (
              <>
                {expanded && context(chars.slice(0, view.start).join(""))}
                <mark ref={highlight}>
                  {chars.slice(view.start, view.end).join("")}
                </mark>
                {expanded && context(chars.slice(view.end).join(""))}
              </>
            ) : (
              context(page)
            )
          ) : (
            "Loading page…"
          ))}
      </div>
      {page && canExpand && (
        <button
          className="expand-page"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? "Show passage only" : "Show full page"}
        </button>
      )}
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
