"use client";

import { Moon, Sun } from "lucide-react";
import { useState } from "react";

// Muss zum Schlüssel des Theme-Inline-Scripts in layout.tsx passen.
const THEME_STORAGE_KEY = "theme";

type Theme = "dark" | "light";

/**
 * Icon-Button für die Theme-Umschaltung: schreibt data-theme ans html-Element
 * plus localStorage (Mechanik aus Story 1.1). Die Icons folgen dem Theme rein
 * per CSS (dark:-Variante), damit SSR und Client nie auseinanderlaufen.
 */
export function ThemeToggle() {
  // Quelle der Wahrheit ist das data-theme-Attribut, das das Inline-Script
  // vor dem ersten Paint gesetzt hat. Der Lazy-Initializer liest es direkt,
  // SSR (kein document) fällt auf Dark zurück; suppressHydrationWarning am
  // Button deckt die aria-label-Differenz bei Light-Präferenz ab.
  const [theme, setTheme] = useState<Theme>(() =>
    typeof document !== "undefined" &&
    document.documentElement.getAttribute("data-theme") === "light"
      ? "light"
      : "dark"
  );

  function toggleTheme() {
    const current: Theme =
      document.documentElement.getAttribute("data-theme") === "light"
        ? "light"
        : "dark";
    const next: Theme = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // localStorage nicht verfügbar: Umschaltung gilt für die Sitzung.
    }
    setTheme(next);
  }

  return (
    <button
      type="button"
      suppressHydrationWarning
      onClick={toggleTheme}
      aria-label={
        theme === "dark" ? "Helles Theme aktivieren" : "Dunkles Theme aktivieren"
      }
      className="flex size-8 shrink-0 items-center justify-center rounded-md text-text-secondary transition-colors duration-fast hover:bg-recess hover:text-text-primary"
    >
      <Sun aria-hidden className="hidden size-4 dark:block" />
      <Moon aria-hidden className="size-4 dark:hidden" />
    </button>
  );
}
