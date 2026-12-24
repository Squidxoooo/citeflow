import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  NotebookPen,
  CircleHelp,
  ExternalLink,
  Github,
  LibraryBig,
  LoaderCircle,
  LockKeyhole,
  Upload,
  ArrowLeft,
  Search,
  ArrowRight,
} from "lucide-react";
import {
  type Doc,
  type Paper,
  type Summary,
  readTemporary,
  validPaper,
  fileHint,
  maxMiB,
  message,
  nameOf,
  request,
} from "./api";
import { ThemeSwitch } from "./ThemeSwitch";
import { Dialog, Evaluation } from "./Inspect";
import { Reader } from "./Reader";
import "@fontsource/dm-sans/latin-400.css";
import "@fontsource/dm-sans/latin-500.css";
import "@fontsource/dm-sans/latin-600.css";
import "@fontsource/dm-sans/latin-700.css";
import "@fontsource/source-serif-4/latin-400.css";
import "@fontsource/source-serif-4/latin-400-italic.css";
import { Samples } from "./Samples";
import { NotebookProvider } from "./Saved";
import { Notebook } from "./Notebook";
import "./style.css";
import "./research.css";

type Library = { documents: Doc[]; uploads_enabled: boolean };
type Screen = "home" | "library" | "paper";

function App() {
  const [screen, setScreen] = useState<Screen>("home");
  const [library, setLibrary] = useState<Library>();
  const [paper, setPaper] = useState<Paper>();
  const [dialog, setDialog] = useState<"help" | "evaluation" | "notebook">();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState("");
  const [topic, setTopic] = useState("");
  const [dragging, setDragging] = useState(false);
  const job = useRef<AbortController | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const docs = library?.documents ?? [];
  const saves = library?.uploads_enabled;
  const locked = !!loading || !library;

  async function refresh() {
    setError("");
    try {
      const data = await request<Library>("/api/library");
      setLibrary(data);
      return data.documents;
    } catch (e) {
      setError(message(e));
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(
    () => () => {
      if (paper?.temporary) URL.revokeObjectURL(paper.temporary.url);
    },
    [paper],
  );
  useEffect(() => {
    window.scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, [screen]);
  useEffect(() => {
    function stop(e: DragEvent) {
      e.preventDefault();
    }
    window.addEventListener("dragover", stop);
    window.addEventListener("drop", stop);
    return () => {
      window.removeEventListener("dragover", stop);
      window.removeEventListener("drop", stop);
    };
  }, []);
  function navigate(next: Screen) {
    if (loading || !library) return;
    if (next === "home") {
      setPaper(undefined);
      setTopic("");
    }
    setDragging(false);
    setError("");
    setScreen(next);
  }
  async function openSaved(doc: Doc) {
    const summary = await request<Summary>(
      "/api/library/" + doc.document_id + "/summary",
    );
    setPaper({ doc, summary });
    setScreen("paper");
  }
  async function open(doc: Doc) {
    if (locked) return;
    setError("");
    setLoading("Opening paper…");
    try {
      await openSaved(doc);
    } catch (e) {
      setError(message(e));
    } finally {
      setLoading("");
    }
  }
  async function upload(files: FileList | null) {
    if (locked || !files?.length) return;
    const file = files[0];
    if (files.length > 1 || !validPaper(file)) {
      setError(fileHint);
      return;
    }
    setError("");
    const controller = new AbortController();
    if (!saves) job.current = controller;
    setLoading(saves ? "Saving paper…" : "Reading your paper…");
    try {
      if (saves) {
        const form = new FormData();
        form.append("file", file);
        const init = { method: "POST", body: form };
        const saved = await request<{ document_id: string }>(
          "/api/library",
          init,
        );
        const updated = await refresh();
        const doc = updated?.find((d) => d.document_id === saved.document_id);
        if (!doc)
          throw new Error("The paper was saved. Reopen it from your library.");
        await openSaved(doc);
      } else {
        setPaper(await readTemporary(file, controller.signal, setLoading));
        setScreen("paper");
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(message(e));
    } finally {
      job.current = null;
      setLoading("");
    }
  }

  return (
    <div className="app">
      <header>
        <div className="bar">
          <button
            className="brand"
            onClick={() => navigate("home")}
            aria-label="CiteFlow home"
          >
            <img src="/mark.svg" width="36" height="36" alt="" />
            CiteFlow
          </button>
          <nav aria-label="Main">
            <button
              disabled={locked}
              onClick={() => navigate("library")}
              aria-current={screen === "library" ? "page" : undefined}
            >
              <LibraryBig size={17} />
              Library
            </button>
            <button
              onClick={() => setDialog("notebook")}
              aria-label="Notebook"
              className="notebook-link"
            >
              <NotebookPen size={17} />
              <span>Notebook</span>
            </button>
            <button
              onClick={() => setDialog("help")}
              aria-label="How it works"
              className="help-link"
            >
              <CircleHelp size={18} />
              <span>How it works</span>
            </button>
            <span className="divider" />
            <ThemeSwitch />
          </nav>
        </div>
      </header>
      <main className={screen === "home" ? "home" : "workspace"}>
        {screen === "home" && (
          <section className="landing">
            <h1 tabIndex={-1} ref={title}>
              Make sense of <em>research papers.</em>
            </h1>
            <p className="subtitle">
              Read the main findings, check the evidence on each page and
              compare studies side by side.
            </p>
            <input
              hidden
              ref={picker}
              type="file"
              accept=".pdf,application/pdf"
              aria-label="Upload PDF"
              onChange={(e) => {
                void upload(e.target.files);
                e.target.value = "";
              }}
            />
            {loading && job.current ? (
              <div className="drop processing">
                <img src="/papers.svg" width="104" height="74" alt="" />
                <strong role="status">{loading}</strong>
                <button
                  className="cancel-read"
                  onClick={() => job.current?.abort()}
                >
                  Cancel
                </button>
              </div>
            ) : (
              <button
                type="button"
                className={"drop" + (dragging ? " dragging" : "")}
                disabled={locked}
                aria-label="Open a research paper"
                aria-describedby="limits"
                onClick={() => picker.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  e.dataTransfer.dropEffect = "copy";
                  setDragging(true);
                }}
                onDragLeave={(e) => {
                  if (!e.currentTarget.contains(e.relatedTarget as Node | null))
                    setDragging(false);
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  void upload(e.dataTransfer.files);
                }}
              >
                <img
                  src="/papers.svg"
                  width="104"
                  height="74"
                  alt=""
                  draggable={false}
                />
                <span className="drop-copy">
                  <strong>
                    {dragging
                      ? "Release to open"
                      : "Drop a research paper here"}
                  </strong>
                  <span id="limits">
                    PDF with selectable text · Up to {maxMiB} MB
                  </span>
                </span>
                <span className="primary">
                  {locked ? <LoaderCircle className="spin" /> : <Upload />}
                  {loading ||
                    (!library
                      ? error
                        ? "Unavailable"
                        : "Connecting…"
                      : "Choose paper")}
                </span>
              </button>
            )}
            {error && (
              <div role="alert">
                {error}{" "}
                {!library && (
                  <button onClick={() => void refresh()}>Retry</button>
                )}
              </div>
            )}
            <form
              className="discover"
              onSubmit={(e) => {
                e.preventDefault();
                navigate("library");
              }}
            >
              <Search size={21} />
              <input
                type="search"
                aria-label="Search the library by topic"
                placeholder={
                  !saves && docs.length
                    ? "Search " + docs.length + " library papers by topic"
                    : "Search the library by topic"
                }
                value={topic}
                maxLength={500}
                onChange={(e) => setTopic(e.target.value)}
              />
              <button disabled={locked || !topic.trim()} className="find-topic">
                Search
                <ArrowRight size={16} />
              </button>
            </form>
            <Samples
              docs={docs}
              locked={locked}
              open={open}
              library={() => navigate("library")}
            />
          </section>
        )}
        {screen !== "home" && (
          <div className="workspace-head">
            <button
              className="back"
              disabled={locked}
              onClick={() =>
                navigate(screen === "library" && paper ? "paper" : "home")
              }
            >
              {screen === "library" && paper ? (
                <BookOpen size={16} />
              ) : (
                <ArrowLeft size={16} />
              )}
              {screen === "library" && paper ? "Back to paper" : "Home"}
            </button>
            {loading && <span role="status">{loading}</span>}
            {screen === "paper" && paper ? (
              <>
                <h1 ref={title} tabIndex={-1}>
                  {nameOf(paper.doc)}
                </h1>
                <div className="byline">
                  <span>
                    {[
                      paper.doc.metadata.category,
                      paper.doc.metadata.authors,
                      paper.doc.metadata.year,
                      paper.doc.pages +
                        (paper.doc.pages === 1 ? " page" : " pages"),
                      paper.temporary
                        ? "Temporary upload"
                        : paper.doc.metadata.paper
                          ? "Journal of Open Source Software"
                          : "Saved in library",
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                  <a
                    href={
                      paper.temporary?.url ||
                      "/api/library/" + paper.doc.document_id + "/pdf"
                    }
                    target="_blank"
                    rel="noreferrer"
                  >
                    Original PDF <ExternalLink size={15} />
                  </a>
                </div>
              </>
            ) : (
              <>
                <h1 ref={title} tabIndex={-1}>
                  Library
                </h1>
                <p className="hint">
                  {docs.length} {docs.length === 1 ? "paper" : "papers"} in this
                  collection. Find related work by topic or look for a specific
                  passage.
                </p>
              </>
            )}
          </div>
        )}
        {screen !== "home" && error && (
          <div role="alert">
            {error}{" "}
            {!library && <button onClick={() => void refresh()}>Retry</button>}
          </div>
        )}
        {paper && (
          <div hidden={screen !== "paper"}>
            <Reader
              key={paper.temporary?.url ?? paper.doc.document_id}
              paper={paper}
              docs={docs}
              open={open}
            />
          </div>
        )}
        {screen === "library" && (
          <Reader docs={docs} open={open} initialTopic={topic.trim()} />
        )}
      </main>
      <footer>
        <div className="bar">
          <span className="privacy">
            <LockKeyhole size={14} />
            {!library
              ? "Connecting to CiteFlow…"
              : saves
                ? "Uploads are saved to this workspace’s library."
                : "Temporary papers stay out of the shared library."}
          </span>
          <div className="foot-links">
            <button onClick={() => setDialog("evaluation")}>Benchmark</button>
            <a
              href="https://github.com/Squidxoooo/citeflow"
              target="_blank"
              rel="noreferrer"
            >
              <Github size={15} />
              GitHub
            </a>
          </div>
        </div>
      </footer>
      {dialog === "notebook" && (
        <Notebook
          paper={paper}
          docs={docs}
          close={() => setDialog(undefined)}
        />
      )}
      {dialog === "help" && (
        <Dialog title="How CiteFlow works" close={() => setDialog(undefined)}>
          <div className="instructions">
            <h3>Find a paper</h3>
            <p>
              Search by topic across the papers in the library or open a PDF
              with selectable text. Scans need text recognition first.
            </p>
            <h3>Read the summary</h3>
            <p>
              Start with the overview. Longer papers also have a section guide
              when enough text is available. Select a page link to check the
              exact wording. Choose Full page to see figures and tables in their
              original layout.
            </p>
            <h3>Ask or search</h3>
            <p>
              Ask about a method, result or limitation, then follow up. CiteFlow
              links answers to the open paper. Check the cited passages for
              context. Local AI can rephrase answers on your device. Search
              finds passages by wording and meaning. Google Scholar Labs opens
              in a separate tab without your question or paper.
            </p>
            <h3>Highlight and save</h3>
            <p>
              Choose Read &amp; highlight to select text on a PDF page. CiteFlow
              can simplify supported phrases, define terms or answer a question
              about just that selection. These actions send the selection to
              CiteFlow. Use the bookmark beside any finding to keep it with its
              source. Switch to Text view for a reflowed, selectable page.
            </p>
            <h3>Write alongside a paper</h3>
            <p>
              Choose Notes next to the summary or PDF. Insert a selection to
              include its citation. Start a separate note under Notebook → My
              notes. Writing saves automatically in this browser. Anyone with
              access to the profile can read it. Download Markdown for a backup
              or to continue in Obsidian or Notion.
            </p>
            <h3>Connect studies</h3>
            <p>
              Choose a second PDF or a related library paper. Read the two
              summaries side by side and check the original pages. A topic match
              alone doesn’t mean the studies agree.
            </p>
            <h3>What happens to my PDF?</h3>
            <p>
              {saves
                ? "This workspace saves PDFs and extracted text in its shared library."
                : "For large PDFs, your browser extracts the text and sends it to CiteFlow with the filename, title and file fingerprint. For small files or if local extraction fails, CiteFlow reads the PDF on the server and deletes the temporary file. Your tab holds the pages and sends their text back for each question or search. Compare sends a short topic from your paper to CiteFlow. Closing or refreshing clears the paper. Temporary files can contain up to 500 pages and 1,000,000 characters."}{" "}
              Questions and papers stay between your browser and CiteFlow. Avoid
              sensitive documents.
            </p>
            <a
              href="/citeflow-field-guide.pdf"
              target="_blank"
              rel="noreferrer"
            >
              Read the technical guide <ExternalLink size={15} />
            </a>
          </div>
        </Dialog>
      )}
      {dialog === "evaluation" && (
        <Dialog title="Library benchmark" close={() => setDialog(undefined)}>
          <Evaluation />
        </Dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <NotebookProvider>
    <App />
  </NotebookProvider>,
);
