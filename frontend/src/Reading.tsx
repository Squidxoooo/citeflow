import { useEffect, useState, useRef } from "react";
import {
  ArrowUpRight,
  Upload,
  Check,
  Copy,
  ExternalLink,
  ChevronRight,
} from "lucide-react";
import {
  type Doc,
  type Paper,
  type ReadingLine,
  type Results,
  type Summary,
  type View,
  nameOf,
  readTemporary,
  maxMiB,
  message,
  request,
} from "./api";

export type PaperProps = { paper: Paper; inspect: (v: View) => void };

export function CitedLine({
  paper,
  inspect,
  line,
}: PaperProps & { line: ReadingLine }) {
  const { page_number, char_start, char_end } = line.source;
  const i = line.focus ? line.text.indexOf(line.focus) : -1;
  return (
    <>
      {line.focus && i >= 0 ? (
        <>
          {line.text.slice(0, i)}
          <strong>{line.focus}</strong>
          {line.text.slice(i + line.focus.length)}
        </>
      ) : (
        line.text
      )}
      {"\u00a0"}
      <button
        className="page-link"
        aria-label={"View source on page " + page_number}
        title="Read the cited passage"
        onClick={() =>
          inspect({
            doc: paper.doc,
            temporary: paper.temporary,
            number: page_number,
            start: char_start,
            end: char_end,
          })
        }
      >
        p. {page_number}
      </button>
    </>
  );
}

function CopyText({ label, text }: { label: string; text: string }) {
  const [status, setStatus] = useState("");
  useEffect(() => {
    if (!status) return;
    const id = setTimeout(() => setStatus(""), 2600);
    return () => clearTimeout(id);
  }, [status]);
  return (
    <button
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setStatus("Copied");
        } catch {
          setStatus("Clipboard unavailable");
        }
      }}
      aria-live="polite"
    >
      {status === "Copied" ? <Check size={15} /> : <Copy size={15} />}
      {status || label}
    </button>
  );
}

export function Brief({ paper, inspect }: PaperProps) {
  const { sections, terms, outline = [] } = paper.summary;
  const [detailed, setDetailed] = useState(false);
  const hasGuide = outline.length > 1;
  const [page, setPage] = useState("");
  const guideTop = useRef<HTMLButtonElement>(null);
  const chapters = useRef<(HTMLElement | null)[]>([]);
  const visible = detailed ? outline : sections;
  function jump(number: number) {
    inspect({ doc: paper.doc, temporary: paper.temporary, number });
  }
  const [size, setSize] = useState(() => {
    try {
      return localStorage.getItem("citeflow-type") === "large"
        ? "large"
        : "normal";
    } catch {
      return "normal";
    }
  });
  const { authors, year, doi } = paper.doc.metadata;
  const doiUrl =
    doi && /^10\.\d{4,9}\/[^\s]+$/.test(doi) ? "https://doi.org/" + doi : "";
  const citation = [
    authors,
    year && "(" + year + ").",
    nameOf(paper.doc),
    doiUrl,
  ]
    .filter(Boolean)
    .join(" ");
  const notes = visible
    .map(
      (s) =>
        s.heading +
        "\n" +
        s.lines
          .map((l) => l.text + " (p. " + l.source.page_number + ")")
          .join("\n"),
    )
    .join("\n\n");
  return (
    <div className="brief" data-size={size}>
      <div className="narrative">
        {hasGuide && (
          <div className="summary-mode" role="group" aria-label="Summary depth">
            <button aria-pressed={!detailed} onClick={() => setDetailed(false)}>
              Overview
            </button>
            <button
              ref={guideTop}
              aria-pressed={detailed}
              onClick={() => setDetailed(true)}
            >
              Detailed guide <span>{outline.length}</span>
            </button>
          </div>
        )}
        {hasGuide && (
          <div className="guide-note">
            {detailed
              ? "Selected passages from the paper. Check the original page for figures, tables and exact wording before citing."
              : "A quick read of the main findings. The detailed guide covers " +
                outline.length +
                " sections."}
          </div>
        )}
        {detailed && (
          <select
            className="chapter-picker"
            aria-label="Jump to a section"
            value=""
            onChange={(e) => {
              const section = chapters.current[Number(e.target.value)];
              section?.focus({ preventScroll: true });
              section?.scrollIntoView({ block: "start" });
            }}
          >
            <option disabled value="">
              Jump to a section
            </option>
            {outline.map((part, i) => (
              <option key={i} value={i}>
                {part.heading} · p. {part.page}
              </option>
            ))}
          </select>
        )}
        {visible.map(({ heading, lines }, i) => (
          <section
            key={i}
            ref={(el) => {
              chapters.current[i] = el;
            }}
            tabIndex={detailed ? -1 : undefined}
            className={detailed ? "long-guide" : i === 0 ? "intro-line" : ""}
          >
            <h2>
              {heading}
              {detailed && (
                <button
                  className="open-section"
                  aria-label={"Open section on page " + outline[i].page}
                  onClick={() => jump(outline[i].page)}
                >
                  p. {outline[i].page} <ArrowUpRight size={14} />
                </button>
              )}
            </h2>
            {lines.map((line, j) => (
              <p key={j}>
                <CitedLine line={line} paper={paper} inspect={inspect} />
              </p>
            ))}
          </section>
        ))}
        {detailed && (
          <button
            className="guide-top"
            onClick={() => {
              guideTop.current?.focus({ preventScroll: true });
              guideTop.current?.scrollIntoView({ block: "center" });
            }}
          >
            Back to sections ↑
          </button>
        )}
      </div>
      <aside>
        {paper.doc.pages >= 12 && (
          <form
            className="jump"
            onSubmit={(e) => {
              e.preventDefault();
              const n = Number(page);
              if (Number.isInteger(n) && n >= 1 && n <= paper.doc.pages)
                jump(n);
            }}
          >
            <label htmlFor="page-number">Open original page</label>
            <div>
              <input
                id="page-number"
                type="number"
                inputMode="numeric"
                min={1}
                max={paper.doc.pages}
                placeholder="1"
                value={page}
                onChange={(e) => setPage(e.target.value)}
                required
              />
              <span>of {paper.doc.pages}</span>
              <button aria-label="Open page" disabled={!page}>
                <ChevronRight size={18} />
              </button>
            </div>
          </form>
        )}
        {!!terms.length && (
          <div className="glossary">
            <h2>Key terms</h2>
            {terms.map(({ term, definition }) => (
              <details key={term}>
                <summary>
                  {term}
                  <ChevronRight size={14} />
                </summary>
                <p>{definition}</p>
              </details>
            ))}
          </div>
        )}
        <div className="paper-tools">
          <button
            aria-pressed={size === "large"}
            onClick={() => {
              const value = size === "normal" ? "large" : "normal";
              setSize(value);
              try {
                localStorage.setItem("citeflow-type", value);
              } catch {
                /* Keep this preference for the session. */
              }
            }}
          >
            <span className="font-control" aria-hidden="true">
              Aa
            </span>
            {size === "normal" ? "Larger text" : "Standard text"}
          </button>
          <CopyText
            text={citation + "\n\n" + notes}
            label={detailed ? "Copy guide" : "Copy summary"}
          />
          {doiUrl && (
            <>
              <CopyText text={citation} label="Copy citation" />
              <a href={doiUrl} target="_blank" rel="noreferrer">
                <ExternalLink size={15} />
                View publication
              </a>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

type Collection = { docs: Doc[]; open: (doc: Doc) => void };
function useRelated(topic: string, exclude?: string) {
  const [ids, setIds] = useState<string[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    setIds(undefined);
    setError("");
    if (!topic) return;
    const ac = new AbortController();
    request<Results>("/api/related", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: ac.signal,
      body: JSON.stringify({
        question: topic.slice(0, 500),
        document_id: exclude,
      }),
    })
      .then(({ hits }) => {
        if (!ac.signal.aborted)
          setIds((hits ?? []).map((h) => h.passage.document_id));
      })
      .catch((e) => {
        if (!ac.signal.aborted) setError(message(e));
      });
    return () => ac.abort();
  }, [topic, exclude]);
  return { ids, error };
}
export function Papers({
  docs,
  open,
  initialTopic = "",
}: Collection & { initialTopic?: string }) {
  const [input, setInput] = useState(initialTopic);
  const [topic, setTopic] = useState(initialTopic);
  const { ids, error } = useRelated(topic);
  const rows = topic
    ? (ids ?? []).flatMap((id) => docs.filter((d) => d.document_id === id))
    : docs;
  return (
    <section className="shelf query">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setTopic(input.trim());
        }}
      >
        <div className="query-row">
          <input
            type="search"
            aria-label="Find papers by topic"
            maxLength={500}
            value={input}
            placeholder="Find papers by topic, like clustering"
            onChange={(e) => {
              setInput(e.target.value);
              if (!e.target.value.trim()) setTopic("");
            }}
          />
          <button className="primary" disabled={!input.trim()}>
            Find papers
          </button>
        </div>
      </form>
      {topic && (
        <div className="topic-state">
          <span role="status">
            {error ||
              (!ids
                ? "Finding papers…"
                : rows.length
                  ? "Closest matches for “" + topic + "”"
                  : "No close matches in this library.")}
          </span>
          <button
            onClick={() => {
              setInput("");
              setTopic("");
            }}
          >
            Clear
          </button>
        </div>
      )}
      {rows.map((doc) => (
        <button
          className="paper-row"
          key={doc.document_id}
          onClick={() => open(doc)}
        >
          <span>
            {nameOf(doc)}
            <small>
              {[
                doc.metadata.authors,
                doc.metadata.year,
                doc.pages + (doc.pages === 1 ? " page" : " pages"),
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </span>
          <ArrowUpRight size={17} />
        </button>
      ))}
      {!docs.length && (
        <p>Your library is empty. Open a paper to get started.</p>
      )}
    </section>
  );
}

export function Compare({
  paper,
  docs,
  inspect,
}: PaperProps & { docs: Doc[] }) {
  const id = paper.summary.document_id;
  const topic = paper.summary.overview?.text || nameOf(paper.doc);
  const { ids, error } = useRelated(topic, id);
  const [other, setOther] = useState<Paper>();
  const [loading, setLoading] = useState("");
  const [progress, setProgress] = useState("");
  const [failure, setFailure] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const job = useRef<AbortController | null>(null);
  useEffect(() => () => job.current?.abort(), []);
  useEffect(
    () => () => {
      if (other?.temporary) URL.revokeObjectURL(other.temporary.url);
    },
    [other],
  );
  async function upload(file?: File) {
    if (!file || loading) return;
    setLoading("upload");
    setProgress("Reading…");
    setFailure("");
    const controller = new AbortController();
    job.current = controller;
    try {
      const next = await readTemporary(file, controller.signal, setProgress);
      if (controller.signal.aborted || next.summary.document_id === id) {
        URL.revokeObjectURL(next.temporary!.url);
        if (!controller.signal.aborted)
          setFailure(
            "This is the paper you already have open. Choose a different PDF.",
          );
      } else setOther(next);
    } catch (e) {
      if (!controller.signal.aborted) setFailure(message(e));
    } finally {
      setLoading("");
    }
  }
  const available = docs.filter((d) => d.document_id !== id);
  const matches =
    ids?.flatMap((key) => available.filter((d) => d.document_id === key)) ?? [];
  async function choose(doc: Doc) {
    if (loading) return;
    setLoading(doc.document_id);
    setFailure("");
    try {
      const summary = await request<Summary>(
        "/api/library/" + doc.document_id + "/summary",
      );
      setOther({ doc, summary });
    } catch (e) {
      setFailure(message(e));
    } finally {
      setLoading("");
    }
  }
  if (!other)
    return (
      <section className="compare selection">
        <div className="section-label">
          <h2>Choose a second paper</h2>
          <input
            hidden
            type="file"
            accept=".pdf,application/pdf"
            ref={input}
            aria-label="Comparison PDF"
            onChange={(e) => {
              void upload(e.target.files?.[0]);
              e.currentTarget.value = "";
            }}
          />
          <button disabled={!!loading} onClick={() => input.current?.click()}>
            <Upload size={15} />
            {loading === "upload" ? "Reading…" : "Open a PDF"}
          </button>
        </div>
        {loading === "upload" && (
          <div className="hint">
            <span role="status">{progress}</span>{" "}
            <button
              className="cancel-read"
              onClick={() => job.current?.abort()}
            >
              Cancel
            </button>
          </div>
        )}
        <p className="hint" role="status">
          {!available.length
            ? ""
            : error
              ? "Suggestions unavailable. Choose a paper below."
              : !ids
                ? "Looking for related work…"
                : matches.length
                  ? "Suggestions use passages similar to your paper’s summary."
                  : "Choose a library paper or open a temporary PDF."}
        </p>
        {failure && <p role="alert">{failure}</p>}
        {matches
          .concat(available.filter((d) => !matches.includes(d)))
          .map((doc) => (
            <button
              key={doc.document_id}
              disabled={!!loading}
              className="paper-row"
              onClick={() => void choose(doc)}
            >
              <span>
                {nameOf(doc)}
                <small>
                  {[doc.metadata.authors, doc.metadata.year]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </span>
              {loading === doc.document_id
                ? "Opening…"
                : matches.includes(doc) && (
                    <small className="match">Suggested</small>
                  )}
              <ChevronRight size={16} />
            </button>
          ))}
        {!available.length && (
          <p>Choose a PDF with selectable text up to {maxMiB} MB.</p>
        )}
      </section>
    );
  const pair = [paper, other];
  const kinds = [
    "purpose",
    "method",
    "results",
    "use",
    "discussion",
    "limits",
    "other",
  ];
  const headings = new Map(
    pair.flatMap((p) =>
      p.summary.sections.map((s) => [s.kind, s.heading] as const),
    ),
  );
  return (
    <section className="compare">
      <div className="section-label">
        <h2>Compare papers</h2>
        <button onClick={() => setOther(undefined)}>Change paper</button>
      </div>
      <div className="pair pair-head">
        {pair.map((p, i) => (
          <div key={i}>
            <small>Paper {i + 1}</small>
            <h3>{nameOf(p.doc)}</h3>
            <a
              href={
                p.temporary?.url || "/api/library/" + p.doc.document_id + "/pdf"
              }
              target="_blank"
              rel="noreferrer"
            >
              Original PDF <ExternalLink size={12} />
            </a>
          </div>
        ))}
      </div>
      {!headings.size && (
        <p className="notice">
          No sections detected. Check the original papers.
        </p>
      )}
      {kinds
        .filter((k) => headings.has(k))
        .map((k) => (
          <div className="pair-row" key={k}>
            <h3>{headings.get(k)}</h3>
            <div className="pair">
              {pair.map((p, i) => {
                const lines = p.summary.sections.find(
                  (s) => s.kind === k,
                )?.lines;
                return (
                  <div key={i}>
                    <small>Paper {i + 1}</small>
                    {lines?.map((l, j) => (
                      <p key={j}>
                        <CitedLine paper={p} line={l} inspect={inspect} />
                      </p>
                    )) ?? <p className="hint">No clear passage identified.</p>}
                  </div>
                );
              })}
            </div>
          </div>
        ))}
    </section>
  );
}
