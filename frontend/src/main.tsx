import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  ChartNoAxesCombined,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  ExternalLink,
  FileText,
  FolderOpen,
  Layers3,
  LibraryBig,
  ListFilter,
  LoaderCircle,
  MessageSquareText,
  Quote,
  Search,
  Upload,
  X,
} from "lucide-react";
import "@fontsource/dm-sans/latin-400.css";
import "@fontsource/dm-sans/latin-600.css";
import "@fontsource/source-serif-4/latin-400.css";
import { ThemeSwitch } from "./ThemeSwitch";
import "./style.css";

type Doc = {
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
type Passage = {
  chunk_id: string;
  document_id: string;
  source_filename: string;
  page_number: number;
  char_start: number;
  char_end: number;
  text: string;
};
type Claim = {
  text: string;
  passage: Passage;
  char_start: number;
  char_end: number;
};
type Excerpt = {
  page_number: number;
  char_start: number;
  char_end: number;
  text: string;
};
type Summary = {
  document_id: string;
  source_filename: string;
  excerpts: Excerpt[];
  warnings: string[];
};
type Hit = { passage: Passage; score: number };
type Results = { claims?: Claim[]; hits?: Hit[]; abstained?: boolean };
type View = { doc: Doc; number: number; start?: number; end?: number };
type Bench = {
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
type Tab = "Research desk" | "Paper library" | "Evaluation";
const examples = [
  "Which outlier detector does the hdbscan library support?",
  "What do UMAP and hdbscan offer for dimensionality reduction and grouping data?",
  "Where can UMAP project new observations?",
];
const pct = (n: number) => (100 * n).toFixed(1) + "%";
const nameOf = (d: Doc) => d.metadata.title || d.filename;
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    throw new Error(
      typeof detail?.detail === "string"
        ? detail.detail
        : "Request failed (" + res.status + "). Please retry.",
    );
  }
  return res.json();
}
const message = (e: unknown) =>
  e instanceof Error ? e.message : "Unable to complete request.";

function PaperMark({ doc }: { doc: Doc }) {
  return (
    <span
      aria-hidden="true"
      className={"paper-mark mark-" + (doc.metadata.paper || "custom")}
    >
      <FileText size={22} strokeWidth={1.3} />
    </span>
  );
}

function PageViewer({
  view,
  close,
  change,
}: {
  view: View;
  close: () => void;
  change: (v: View) => void;
}) {
  const [page, setPage] = useState(""),
    [error, setError] = useState("");
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  useEffect(() => {
    let active = true;
    setPage("");
    setError("");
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
  }, [page, view]);
  const chars = Array.from(page);
  return (
    <dialog ref={ref} onCancel={close} aria-labelledby="source-title">
      <div className="dialog-top">
        <span className="eyebrow">Source inspection</span>
        <button className="icon" aria-label="Close source" onClick={close}>
          <X />
        </button>
      </div>
      <h2 id="source-title">{nameOf(view.doc)}</h2>
      <div className="page-controls">
        <span>
          Physical page {view.number} of {view.doc.pages}
        </span>
        <button
          className="icon"
          disabled={view.number === 1}
          aria-label="Previous page"
          onClick={() => change({ doc: view.doc, number: view.number - 1 })}
        >
          <ChevronLeft />
        </button>
        <button
          className="icon"
          disabled={view.number === view.doc.pages}
          aria-label="Next page"
          onClick={() => change({ doc: view.doc, number: view.number + 1 })}
        >
          <ChevronRight />
        </button>
        <a
          href={
            "/api/library/" + view.doc.document_id + "/pdf#page=" + view.number
          }
          target="_blank"
          rel="noreferrer"
        >
          Original PDF <ExternalLink size={14} />
        </a>
      </div>
      {view.start !== undefined && (
        <p className="offset">
          Highlighted characters {view.start}–{view.end} · end exclusive
        </p>
      )}
      <div className="page-text">
        {error ||
          (page ? (
            view.start !== undefined ? (
              <>
                {chars.slice(0, view.start).join("")}
                <mark ref={highlight}>
                  {chars.slice(view.start, view.end).join("")}
                </mark>
                {chars.slice(view.end).join("")}
              </>
            ) : (
              page
            )
          ) : (
            "Loading page…"
          ))}
      </div>
    </dialog>
  );
}

function Evaluation() {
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
        <h1>Evaluation</h1>
        <p>Held-out questions on a fixed collection of research papers.</p>
      </div>
      <section className="card">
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
      <section className="card">
        <h2>Answer quality</h2>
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

function App() {
  const [tab, setTab] = useState<Tab>("Research desk"),
    [docs, setDocs] = useState<Doc[]>([]),
    [uploads, setUploads] = useState(false),
    [loaded, setLoaded] = useState(false),
    [libraryError, setLibraryError] = useState("");
  const [mode, setMode] = useState<"ask" | "search">("ask"),
    [method, setMethod] = useState("hybrid"),
    [q, setQ] = useState(""),
    [busy, setBusy] = useState(false),
    [results, setResults] = useState<Results | null>(null),
    [error, setError] = useState(""),
    [last, setLast] = useState(""),
    [view, setView] = useState<View | null>(null),
    [status, setStatus] = useState(""),
    [importing, setImporting] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [localPdf, setLocalPdf] = useState("");
  useEffect(
    () => () => {
      if (localPdf) URL.revokeObjectURL(localPdf);
    },
    [localPdf],
  );
  const picker = useRef<HTMLInputElement>(null);
  async function refresh() {
    try {
      const d = await request<{ documents: Doc[]; uploads_enabled: boolean }>(
        "/api/library",
      );
      setDocs(d.documents);
      setUploads(d.uploads_enabled);
      setLibraryError("");
      setLoaded(true);
    } catch (e) {
      setLibraryError(message(e));
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  async function run(question = q) {
    if (busy || !question.trim()) return;
    setQ(question);
    setBusy(true);
    setResults(null);
    setError("");
    setLast(question.trim());
    try {
      setResults(
        await request<Results>("/api/" + mode, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: question.trim(), method, k: 5 }),
        }),
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function summarizeSaved(doc: Doc) {
    setTab("Research desk");
    setSummary(null);
    setLocalPdf("");
    setStatus("Summarizing " + doc.filename + "…");
    setImporting(true);
    window.scrollTo(0, 0);
    try {
      setSummary(
        await request<Summary>("/api/library/" + doc.document_id + "/summary"),
      );
      setStatus("");
    } catch (e) {
      setStatus(message(e));
    } finally {
      setImporting(false);
    }
  }
  async function upload(file?: File) {
    if (!file) return;
    if (picker.current) picker.current.value = "";
    setTab("Research desk");
    setSummary(null);
    setLocalPdf("");
    if (
      !file.name.toLowerCase().endsWith(".pdf") ||
      file.size > 8 * 1024 * 1024
    ) {
      setStatus("Choose a PDF file of up to 8 MiB.");
      return;
    }
    setImporting(true);
    setStatus("Reading " + file.name + "…");
    try {
      const form = new FormData();
      form.append("file", file);
      const init = { method: "POST", body: form };
      if (uploads) {
        const saved = await request<{ document_id: string; inserted: boolean }>(
          "/api/library",
          init,
        );
        await refresh();
        setStatus("Preparing the summary…");
        const result = await request<Summary>(
          "/api/library/" + saved.document_id + "/summary",
        );
        setSummary(result);
        setStatus(
          saved.inserted
            ? "Added to your paper library."
            : "This paper is already in your library.",
        );
      } else {
        setSummary(await request<Summary>("/api/summarize", init));
        setStatus("This upload was processed temporarily.");
      }
      setLocalPdf(URL.createObjectURL(file));
    } catch (e) {
      setStatus(message(e));
    } finally {
      setImporting(false);
    }
  }
  const summaryPaper = docs.find((d) => d.document_id === summary?.document_id);
  const uploadButton = (
    <button
      className="primary"
      disabled={!loaded || importing}
      onClick={() => picker.current?.click()}
    >
      {importing ? (
        <LoaderCircle size={17} className="spin" />
      ) : (
        <Upload size={17} />
      )}
      Upload &amp; summarize
    </button>
  );
  function inspect(p: Passage, start: number, end: number) {
    const doc = docs.find((d) => d.document_id === p.document_id);
    if (doc) setView({ doc, number: p.page_number, start, end });
  }
  const count = docs.reduce((n, d) => n + d.passages, 0);
  const tabs = [
    ["Research desk", MessageSquareText],
    ["Paper library", LibraryBig],
    ["Evaluation", ChartNoAxesCombined],
  ] as const;
  return (
    <div className="shell">
      <aside className="nav">
        <div className="brand">
          <span className="brand-mark">
            <Layers3 size={28} />
          </span>
          CiteFlow
        </div>
        <nav aria-label="Workspace">
          {tabs.map(([name, Icon]) => (
            <button
              key={name}
              onClick={() => setTab(name)}
              aria-current={tab === name ? "page" : undefined}
            >
              <Icon size={19} />
              {name}
            </button>
          ))}
        </nav>
        <div className="nav-foot">
          <BookOpen size={19} />
          <div>
            Collection
            <small>
              {loaded ? docs.length + " indexed papers" : "Loading…"}
            </small>
          </div>
        </div>
      </aside>
      <main>
        <input
          hidden
          aria-label="Upload PDF"
          ref={picker}
          type="file"
          accept="application/pdf,.pdf"
          onChange={(e) => void upload(e.target.files?.[0])}
        />
        <header>
          <span>
            <FolderOpen size={17} /> Workspace <ChevronRight size={14} />{" "}
            <strong>{tab}</strong>
          </span>
          <div className="header-actions">
            <ThemeSwitch />
            <a
              href="https://github.com/Squidxoooo/citeflow"
              target="_blank"
              rel="noreferrer"
            >
              GitHub <ExternalLink size={14} />
            </a>
          </div>
        </header>
        <div className="content">
          {libraryError && (
            <div className="notice" role="alert">
              {libraryError}{" "}
              <button onClick={() => void refresh()}>Reload library</button>
            </div>
          )}
          {tab === "Research desk" && (
            <>
              <div className="intro">
                <h1>Research desk</h1>
                <p>
                  Summarize a PDF or ask a question across your paper library.
                </p>
              </div>
              <div className="desk">
                <div>
                  <section
                    className="card upload-card"
                    aria-labelledby="upload-title"
                  >
                    <div className="upload-top">
                      <div>
                        <h2 id="upload-title">Summarize a paper</h2>
                        <p>
                          Get a short overview with links to the source pages.
                        </p>
                      </div>
                      {uploadButton}
                    </div>
                    <small>
                      PDF · Up to 8 MiB
                      {loaded &&
                        (uploads
                          ? " · Saved to this workspace library"
                          : " · Temporary upload")}
                    </small>
                    {status && (
                      <p className="upload-status" role="status">
                        {status}
                      </p>
                    )}
                    {summary && (
                      <div aria-live="polite" className="paper-summary">
                        <h3>{summary.source_filename}</h3>
                        {summary.excerpts.length ? (
                          <>
                            <p>Selected sentences from the paper</p>
                            <ul>
                              {summary.excerpts.map((e) => (
                                <li key={e.page_number + "-" + e.char_start}>
                                  {e.text}{" "}
                                  {summaryPaper ? (
                                    <button
                                      className="cite"
                                      onClick={() =>
                                        setView({
                                          doc: summaryPaper,
                                          number: e.page_number,
                                          start: e.char_start,
                                          end: e.char_end,
                                        })
                                      }
                                    >
                                      Page {e.page_number}
                                    </button>
                                  ) : (
                                    localPdf && (
                                      <a
                                        className="cite"
                                        href={
                                          localPdf + "#page=" + e.page_number
                                        }
                                        target="_blank"
                                        rel="noreferrer"
                                      >
                                        Page {e.page_number}
                                      </a>
                                    )
                                  )}
                                </li>
                              ))}
                            </ul>
                          </>
                        ) : (
                          <p>
                            No usable sentences were found. Try a PDF with
                            selectable body text.
                          </p>
                        )}
                        {summary.warnings.map((w) => (
                          <p className="muted" key={w}>
                            {w}
                          </p>
                        ))}
                      </div>
                    )}
                  </section>
                  <section className="card composer">
                    <div className="switch" aria-label="Research mode">
                      {(["ask", "search"] as const).map((m) => (
                        <button
                          disabled={busy}
                          key={m}
                          aria-pressed={mode === m}
                          onClick={() => {
                            setMode(m);
                            setResults(null);
                            setError("");
                          }}
                        >
                          {m === "ask" ? (
                            <MessageSquareText size={17} />
                          ) : (
                            <Search size={17} />
                          )}{" "}
                          {m === "ask" ? "Ask a question" : "Search passages"}
                        </button>
                      ))}
                    </div>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void run();
                      }}
                    >
                      <label htmlFor="query">
                        {mode === "ask" ? "Research question" : "Search query"}
                      </label>
                      <textarea
                        id="query"
                        maxLength={500}
                        required
                        value={q}
                        onChange={(e) => setQ(e.target.value)}
                        placeholder={
                          mode === "ask"
                            ? "What would you like to learn from these papers?"
                            : "Find a term, method, or research topic…"
                        }
                      />
                      <div className="actions">
                        <label className="retriever">
                          <ListFilter size={16} />
                          <select
                            aria-label="Retrieval method"
                            disabled={busy}
                            value={method}
                            onChange={(e) => {
                              setMethod(e.target.value);
                              setResults(null);
                            }}
                          >
                            <option value="hybrid">Hybrid retrieval</option>
                            <option value="bm25">BM25 lexical</option>
                            <option value="dense">Dense semantic</option>
                          </select>
                        </label>
                        <button
                          className="primary"
                          disabled={
                            busy || !q.trim() || !loaded || !docs.length
                          }
                        >
                          {busy ? (
                            <LoaderCircle size={16} className="spin" />
                          ) : mode === "ask" ? (
                            <Quote size={15} />
                          ) : (
                            <Search size={15} />
                          )}{" "}
                          {busy
                            ? "Working…"
                            : mode === "ask"
                              ? "Find answer"
                              : "Search"}
                        </button>
                      </div>
                    </form>
                  </section>
                  <div aria-live="polite">
                    {busy && (
                      <p className="notice">Reading the indexed passages…</p>
                    )}
                    {error && (
                      <p role="alert" className="notice">
                        {error}
                      </p>
                    )}
                    {results && (
                      <section className="card result">
                        <p className="eyebrow">
                          {results.hits ? "Retrieved passages" : "Cited answer"}
                        </p>
                        <h2>{last}</h2>
                        {results.abstained && (
                          <p>
                            The retrieved passages did not yield a supported
                            quote. Try searching the passages or narrowing the
                            question.
                          </p>
                        )}
                        {results.hits?.length === 0 && (
                          <p>No matching passages were found.</p>
                        )}
                        {results.claims?.map((c) => (
                          <article className="claim" key={c.passage.chunk_id}>
                            <blockquote>{c.text}</blockquote>
                            <button
                              className="cite"
                              onClick={() =>
                                inspect(c.passage, c.char_start, c.char_end)
                              }
                            >
                              <BookOpen size={15} />
                              {c.passage.source_filename} · p.{" "}
                              {c.passage.page_number}
                            </button>
                          </article>
                        ))}
                        {results.hits?.map((h) => (
                          <article className="hit" key={h.passage.chunk_id}>
                            <p>{h.passage.text}</p>
                            <button
                              className="cite"
                              onClick={() =>
                                inspect(
                                  h.passage,
                                  h.passage.char_start,
                                  h.passage.char_end,
                                )
                              }
                            >
                              <FileText size={15} />
                              {h.passage.source_filename} · p.{" "}
                              {h.passage.page_number}
                            </button>
                          </article>
                        ))}
                      </section>
                    )}
                  </div>
                  {!results && !busy && (
                    <section className="examples">
                      <h2>
                        <CircleHelp size={18} /> Try a question
                      </h2>
                      {examples.map((e) => (
                        <button
                          key={e}
                          disabled={!loaded || !docs.length}
                          onClick={() => void run(e)}
                        >
                          {e}
                          <ChevronRight size={16} />
                        </button>
                      ))}
                    </section>
                  )}
                </div>
                <aside className="card shelf">
                  <div className="shelf-head">
                    <LibraryBig size={19} />
                    <h2>Source library</h2>
                  </div>
                  <p className="muted">
                    {loaded
                      ? docs.length + " papers · " + count + " passages"
                      : "Loading library…"}
                  </p>
                  {docs.slice(0, 5).map((d) => (
                    <button
                      className="paper-row"
                      key={d.document_id}
                      onClick={() => setView({ doc: d, number: 1 })}
                    >
                      <PaperMark doc={d} />
                      <span>
                        <b>{d.metadata.paper || d.filename}</b>
                        <small>
                          {d.metadata.year ? d.metadata.year + " · " : ""}
                          {d.pages} pages
                        </small>
                      </span>
                    </button>
                  ))}
                  <button
                    className="text-btn"
                    onClick={() => setTab("Paper library")}
                  >
                    View library <ChevronRight size={15} />
                  </button>
                </aside>
              </div>
            </>
          )}
          {tab === "Paper library" && (
            <>
              <div className="intro">
                <h1>Paper library</h1>
                <p>
                  {loaded
                    ? docs.length +
                      " papers and " +
                      count +
                      " traceable passages."
                    : "Loading library…"}{" "}
                  {loaded && !uploads && "The public collection is read-only."}
                </p>
              </div>
              {uploadButton}
              <div className="library-grid">
                {docs.map((d) => (
                  <article className="card library-item" key={d.document_id}>
                    <PaperMark doc={d} />
                    <p className="eyebrow">
                      {d.metadata.paper || "Imported PDF"}{" "}
                      {d.metadata.year && " / " + d.metadata.year}
                    </p>
                    <h2>{nameOf(d)}</h2>
                    <p>{d.metadata.authors || d.filename}</p>
                    <p className="muted">
                      {d.pages} pages · {d.passages} passages
                    </p>
                    {d.warnings.map((w) => (
                      <small key={w}>{w}</small>
                    ))}
                    <button
                      className="text-btn"
                      disabled={importing}
                      onClick={() => void summarizeSaved(d)}
                    >
                      Summarize paper
                    </button>
                    <button
                      className="text-btn"
                      onClick={() => setView({ doc: d, number: 1 })}
                    >
                      Read paper <ChevronRight size={15} />
                    </button>
                  </article>
                ))}
              </div>
            </>
          )}
          {tab === "Evaluation" && <Evaluation />}
        </div>
        <footer>
          <a href="/citeflow-field-guide.pdf" target="_blank" rel="noreferrer">How CiteFlow works (PDF)</a>
          <span>
            <a href="https://joss.theoj.org/" target="_blank" rel="noreferrer">
              Demo papers from JOSS
            </a>
          </span>
        </footer>
      </main>
      {view && (
        <PageViewer view={view} close={() => setView(null)} change={setView} />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
