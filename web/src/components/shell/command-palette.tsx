"use client";

import { useEffect } from "react";

import { EmptyState } from "@/components/empty-state";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandInput,
  CommandList,
} from "@/components/ui/command";

/**
 * Globale Command-Palette (UX-DR2, UX-DR17): Strg K (auch Cmd K) öffnet sie
 * von überall, Esc schließt sie. Esc-Verhalten und Fokus-Rückkehr zum
 * auslösenden Element übernimmt der Base-UI-Dialog nativ (finalFocus-Default:
 * Trigger bzw. zuvor fokussiertes Element) — nicht nachgebaut.
 */
export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.repeat) return;
      if (
        (event.ctrlKey || event.metaKey) &&
        // Kein Shift/Alt: Strg+Shift+K (Firefox-Konsole) und AltGr bleiben frei.
        !event.shiftKey &&
        !event.altKey &&
        event.key?.toLowerCase() === "k"
      ) {
        event.preventDefault();
        onOpenChange(!open);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, onOpenChange]);

  return (
    <CommandDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Globale Suche"
      description="Suche über Spieler, Vereine und Spiele"
    >
      <Command>
        <CommandInput placeholder="Spieler, Vereine, Spiele suchen …" />
        <CommandList>
          <CommandEmpty className="p-s5">
            <EmptyState
              title="Kein Suchindex"
              description="Der Suchindex entsteht mit dem ersten Snapshot. Danach durchsucht die Palette Spieler, Vereine und Spiele."
            />
          </CommandEmpty>
        </CommandList>
      </Command>
    </CommandDialog>
  );
}
