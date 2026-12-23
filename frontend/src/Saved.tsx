import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { Bookmark, BookmarkCheck, Check, Copy } from "lucide-react";
import {
  type Evidence,
  type Note,
  sameEvidence,
  readNotes,
  createNote,
  prefix,
} from "./notebook";

type Store = {
  notes: Note[];
  warning: string;
  commit: (note: Note, remove?: boolean) => boolean;
};
const Context = createContext<Store | null>(null);
export function useNotes() {
  return useContext(Context)!;
}
function load() {
  try {
    const { notes, damaged } = readNotes(localStorage);
    return {
      notes,
      warning: damaged ? "Some notes could not be read in this browser." : "",
    };
  } catch {
    return {
      notes: [],
      warning: "Allow site storage to use the notebook in this browser.",
    };
  }
}
export function NotebookProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState(load);
  useEffect(() => {
    function sync(e: StorageEvent) {
      if (!e.key || e.key.startsWith(prefix)) setState(load());
    }
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  function commit(note: Note, remove = false) {
    try {
      if (remove) localStorage.removeItem(prefix + note.id);
      else localStorage.setItem(prefix + note.id, JSON.stringify(note));
      setState(load());
      return true;
    } catch {
      return false;
    }
  }
  return (
    <Context.Provider value={{ ...state, commit }}>{children}</Context.Provider>
  );
}
export function Save({
  item,
  compact = false,
}: {
  item: Evidence;
  compact?: boolean;
}) {
  const { notes, commit } = useNotes();
  const saved = notes.some((n) => sameEvidence(n, item));
  const [failed, setFailed] = useState(false);
  const label = saved ? "Saved to notebook" : "Save to notebook";
  return (
    <>
      <button
        type="button"
        className={compact ? "save-mark" : "save-note"}
        title={label}
        aria-label={label}
        aria-pressed={saved}
        aria-disabled={saved}
        onClick={() => {
          if (saved) return;
          try {
            setFailed(!commit(createNote(item)));
          } catch {
            setFailed(true);
          }
        }}
      >
        {saved ? <BookmarkCheck size={16} /> : <Bookmark size={16} />}
        {!compact && (saved ? "Saved" : "Save")}
      </button>
      {failed && !saved && (
        <span role="alert">
          Couldn’t save. Check browser storage and free space.
        </span>
      )}
    </>
  );
}
export function CopyText({ label, text }: { label: string; text: string }) {
  const [status, setStatus] = useState("");
  useEffect(() => {
    if (!status) return;
    const timer = setTimeout(() => setStatus(""), 2200);
    return () => clearTimeout(timer);
  }, [status]);
  return (
    <button
      type="button"
      aria-live="polite"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setStatus("Copied");
        } catch {
          setStatus("Clipboard unavailable");
        }
      }}
    >
      {status === "Copied" ? <Check size={15} /> : <Copy size={15} />}
      {status || label}
    </button>
  );
}
