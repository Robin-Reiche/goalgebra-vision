"use client";

import { Search } from "lucide-react";
import { useState } from "react";

import { CommandPalette } from "@/components/shell/command-palette";

/**
 * Topbar (46px, UX-DR2) mit dem Trigger der globalen Suche. Der Button
 * öffnet die Command-Palette und zeigt den Strg-K-Hinweis als kbd-Optik.
 */
export function Topbar() {
  const [paletteOpen, setPaletteOpen] = useState(false);

  return (
    <header
      /* role explizit: der header ist nicht top-level im DOM,
         ohne role="banner" gäbe es keine Banner-Landmark. */
      role="banner"
      className="sticky top-0 z-40 flex h-topbar-height shrink-0 items-center border-b border-hairline bg-surface-1 px-pad-page vh-short:static"
    >
      <button
        type="button"
        aria-haspopup="dialog"
        aria-keyshortcuts="Control+K"
        onClick={() => setPaletteOpen(true)}
        className="flex w-full max-w-100 min-w-0 items-center gap-s4 rounded-md border border-hairline bg-recess px-s5 py-s2 text-[12px] text-text-muted transition-colors duration-fast hover:border-hairline-strong hover:text-text-secondary max-lg:min-h-6"
      >
        <Search aria-hidden className="size-3.5 shrink-0" />
        <span className="truncate">Spieler, Vereine, Spiele suchen …</span>
        <kbd className="ml-auto shrink-0 rounded-xs border border-hairline-strong px-s2 font-mono text-[9.5px]">
          Strg K
        </kbd>
      </button>
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </header>
  );
}
