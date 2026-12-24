import { useEffect, useState, useRef } from "react";
import {
  ArrowLeft,
  Pin,
  Plus,
  Trash2,
  X,
  Download,
  NotebookPen,
  Quote,
  Check,
} from "lucide-react";
import { type Doc, nameOf } from "./api";
import { CopyText } from "./Saved";
import {
  type Draft,
  writingKey,
  colors,
  readWriting,
  newDraft,
  draftName,
  asMarkdown,
  escapeSource,
} from "./drafts";
import { citation } from "./notebook";

type Props = { doc?: Doc; page?: number; quote?: string };
function load(doc?: Doc) {
  try {
    return readWriting(localStorage, doc?.document_id);
  } catch {
    return { drafts: [] as Draft[], damaged: true };
  }
}
function download(d: Draft) {
  const link = document.createElement("a");
  link.download =
    draftName(d)
      .replace(/[/\\:*?"<>|\s]+/g, "-")
      .slice(0, 80) + ".md";
  link.href = URL.createObjectURL(
    new Blob([asMarkdown(d)], { type: "text/markdown;charset=utf-8" }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
const changed = "citeflow-writing";
export function Writing({ doc, page, quote }: Props) {
  const [list, refresh] = useState(() => load(doc));
  const [query, search] = useState("");
  const [draft, edit] = useState<Draft | undefined>(() =>
    doc
      ? (list.drafts[0] ?? newDraft(doc.document_id, nameOf(doc)))
      : undefined,
  );
  const [confirm, ask] = useState(false);
  const [error, warn] = useState("");
  const body = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    function update(e?: Event) {
      if (e instanceof CustomEvent && e.detail === body) return;
      const next = load(doc);
      refresh(next);
      edit((d) =>
        d?.updated && !error
          ? (next.drafts.find((item) => item.id === d.id) ??
            (next.damaged ? d : undefined))
          : d,
      );
    }
    function sync(e: StorageEvent) {
      if (!e.key || e.key.startsWith(writingKey)) update();
    }
    window.addEventListener(changed, update);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(changed, update);
      window.removeEventListener("storage", sync);
    };
  }, [doc, error]);
  function change(fields: Partial<Draft>, remove = false) {
    if (!draft) return;
    const next = { ...draft, ...fields, updated: Date.now() };
    if (!remove) edit(next);
    try {
      const key = writingKey + next.id;
      if (remove || (!next.title && !next.body)) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify(next));
      if (remove) {
        refresh(load(doc));
        edit(undefined);
        ask(false);
      }
      warn("");
      window.dispatchEvent(new CustomEvent(changed, { detail: body }));
    } catch {
      warn("Couldn’t save changes. Copy or download your note before closing.");
    }
  }
  if (!draft) {
    const found = list.drafts.filter((n) =>
      [n.title, n.body, n.paper]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
    );
    return (
      <div className="draft-list">
        <div className="writing-bar">
          <input
            type="search"
            aria-label="Search written notes"
            placeholder="Search your notes"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
          <button
            onClick={() => {
              search("");
              edit(newDraft(doc?.document_id, doc && nameOf(doc)));
            }}
          >
            <Plus size={16} />
            New note
          </button>
        </div>
        {list.damaged && (
          <p role="alert">Some notes could not be read. Check site storage.</p>
        )}
        {!found.length && (
          <p>
            {query
              ? "No matching notes."
              : "Write a note here, or open Notes beside a paper to keep the two together."}
          </p>
        )}
        {found.map((n) => (
          <button
            className="draft-row"
            data-color={n.color}
            key={n.id}
            onClick={() => edit(n)}
          >
            <strong>
              {n.pinned && <Pin size={14} />} {draftName(n)}
            </strong>
            <span>{n.body}</span>
            <small>
              {new Date(n.updated).toLocaleDateString()}
              {n.paper && " · " + n.paper}
            </small>
          </button>
        ))}
      </div>
    );
  }
  const empty = !draft.body && !draft.title;
  return (
    <div className="writing-editor" data-color={draft.color}>
      <div className="writing-bar">
        <button
          aria-label="Back to notes"
          title="All notes"
          onClick={() => {
            refresh(load(doc));
            edit(undefined);
            ask(false);
            warn("");
          }}
        >
          <ArrowLeft size={18} />
        </button>
        <input
          value={draft.title}
          autoFocus={empty}
          maxLength={180}
          aria-label="Note title"
          placeholder="Title"
          onChange={(e) => change({ title: e.target.value })}
        />
        <button
          aria-label="Pin note"
          title={draft.pinned ? "Unpin note" : "Pin note"}
          aria-pressed={draft.pinned}
          onClick={() => change({ pinned: !draft.pinned })}
        >
          <Pin size={16} />
        </button>
        <button
          aria-label="Delete note"
          title="Delete note"
          onClick={() => ask(true)}
        >
          <Trash2 size={16} />
        </button>
      </div>
      <div className="colors">
        {colors.map((color) => (
          <button
            key={color}
            aria-label={color + " note color"}
            title={color}
            aria-pressed={draft.color === color}
            data-color={color}
            onClick={() => change({ color })}
          >
            {draft.color === color && <Check size={13} />}
          </button>
        ))}
        {doc && page && quote && quote.length <= 3000 && (
          <button
            className="add-quote"
            onClick={() => {
              const el = body.current!;
              const from = el.selectionEnd || draft.body.length;
              const to = from;
              const block =
                (from ? "\n\n" : "") +
                "> " +
                escapeSource(quote) +
                "\n>\n> " +
                escapeSource(citation({ doc, page, quote, kind: "Passage" })) +
                "\n\n";
              change({
                body: draft.body.slice(0, from) + block + draft.body.slice(to),
              });
              requestAnimationFrame(() => {
                el.focus();
                el.setSelectionRange(from + block.length, from + block.length);
                if (to === draft.body.length) el.scrollTop = el.scrollHeight;
              });
            }}
          >
            <Quote size={13} />
            Insert selection
          </button>
        )}
      </div>
      {draft.paper && (
        <small className="note-paper" title={draft.paper}>
          {draft.paper}
        </small>
      )}
      <textarea
        ref={body}
        aria-label="Note text"
        value={draft.body}
        onChange={(e) => change({ body: e.target.value })}
        placeholder="Write your thoughts, questions or next steps…"
      />
      {error ? (
        <p role="alert">{error}</p>
      ) : (
        <small role="status">
          {empty
            ? "Saved in this browser as you type"
            : "Saved in this browser"}
        </small>
      )}
      {confirm ? (
        <div className="note-actions">
          Delete this note?
          <button className="remove" onClick={() => change({}, true)}>
            Delete
          </button>
          <button onClick={() => ask(false)}>Cancel</button>
        </div>
      ) : (
        <div className="note-actions">
          <CopyText text={asMarkdown(draft)} label="Copy note" />
          <button
            title="Download Markdown for Obsidian or Notion"
            onClick={() => download(draft)}
          >
            <Download size={15} />
            Download .md
          </button>
        </div>
      )}
    </div>
  );
}

export function SideNotes(props: Props) {
  const [open, toggle] = useState(false);
  return (
    <>
      <button
        className="notes-toggle"
        aria-expanded={open}
        onClick={() => toggle(!open)}
      >
        <NotebookPen size={16} />
        Notes
      </button>
      {open && (
        <section className="side-notes" aria-label="Paper notes">
          <div className="writing-bar">
            <strong>Paper notes</strong>
            <button aria-label="Close notes" onClick={() => toggle(false)}>
              <X size={17} />
            </button>
          </div>
          <Writing {...props} />
        </section>
      )}
    </>
  );
}
