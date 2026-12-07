import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

export function ThemeSwitch() {
  const [dark, setDark] = useState(
    document.documentElement.dataset.theme === "dark",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(() => {
    const system = window.matchMedia("(prefers-color-scheme: dark)");
    const sync = () => {
      try {
        const saved = localStorage.getItem("citeflow-theme");
        setDark(saved === "dark" || (saved !== "light" && system.matches));
      } catch {
        setDark(system.matches);
      }
    };
    system.addEventListener("change", sync);
    window.addEventListener("storage", sync);
    return () => {
      system.removeEventListener("change", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return (
    <button
      className="theme-switch"
      type="button"
      aria-label="Dark mode"
      aria-pressed={dark}
      title={dark ? "Switch to light mode" : "Switch to dark mode"}
      onClick={() => {
        setDark(!dark);
        try {
          localStorage.setItem("citeflow-theme", dark ? "light" : "dark");
        } catch {
          /* This tab still switches when storage is unavailable. */
        }
      }}
    >
      {dark ? <Moon size={16} /> : <Sun size={16} />}
      <span>Dark mode</span>
      <i aria-hidden="true" className="toggle-track">
        <i />
      </i>
    </button>
  );
}
