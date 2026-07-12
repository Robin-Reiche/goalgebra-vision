"use client";

import { ChevronLeft, ChevronRight, CalendarDays } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { de } from "react-day-picker/locale";

import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { cn } from "@/lib/utils";

// Reine Datums-Arithmetik auf ISO-Strings (UTC-verankert, kein TZ-Versatz):
// hier wird nur das ausgewählte Kalenderdatum bewegt, nie ein Spielstatus
// abgeleitet.
function alsUtcDate(iso: string): Date {
  return new Date(`${iso}T00:00:00Z`);
}

function alsIso(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function addTage(iso: string, tage: number): string {
  const d = alsUtcDate(iso);
  d.setUTCDate(d.getUTCDate() + tage);
  return alsIso(d);
}

/** Montag bis Sonntag der Woche, in der das Datum liegt. */
function wochenTage(iso: string): string[] {
  const d = alsUtcDate(iso);
  const abstandZuMontag = (d.getUTCDay() + 6) % 7;
  const montag = addTage(iso, -abstandZuMontag);
  return Array.from({ length: 7 }, (_, i) => addTage(montag, i));
}

const wochentagFormat = new Intl.DateTimeFormat("de-DE", {
  weekday: "short",
  timeZone: "UTC",
});
const tagMonatFormat = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "UTC",
});
const langFormat = new Intl.DateTimeFormat("de-DE", {
  dateStyle: "full",
  timeZone: "UTC",
});

/**
 * Datums-Navigation der Tagesliste: Vor/Zurück, Wochentabs (roving
 * tabindex, Pfeiltasten wechseln den Tag) und Kalender-Popover. Der
 * Eigentümer des Datums ist die Tagesliste, hier wird nur navigiert.
 */
export function DatumsNavigation({
  datum,
  onDatumChange,
}: {
  datum: string;
  onDatumChange: (iso: string) => void;
}) {
  const [kalenderOffen, setKalenderOffen] = useState(false);
  const tabRefs = useRef(new Map<string, HTMLButtonElement>());
  // Fokus folgt der Pfeiltasten-Auswahl: erst nach dem Re-Render existiert
  // der Button des neuen Datums (Wochenwechsel), deshalb per Effekt.
  const fokusNachWechsel = useRef(false);
  useEffect(() => {
    if (fokusNachWechsel.current) {
      fokusNachWechsel.current = false;
      tabRefs.current.get(datum)?.focus();
    }
  }, [datum]);

  const perTastatur = (delta: number) => {
    fokusNachWechsel.current = true;
    onDatumChange(addTage(datum, delta));
  };

  const woche = wochenTage(datum);
  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      perTastatur(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      perTastatur(1);
    } else if (event.key === "Home") {
      event.preventDefault();
      // Guard gegen No-op: bleibt das Datum gleich, rendert nichts neu und
      // ein gesetztes Flag wuerde beim naechsten Wechsel den Fokus stehlen.
      if (woche[0] !== datum) {
        fokusNachWechsel.current = true;
        onDatumChange(woche[0]);
      }
    } else if (event.key === "End") {
      event.preventDefault();
      if (woche[6] !== datum) {
        fokusNachWechsel.current = true;
        onDatumChange(woche[6]);
      }
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-s4">
      <Button
        variant="outline"
        size="icon-sm"
        aria-label="Vorheriger Tag"
        onClick={() => onDatumChange(addTage(datum, -1))}
      >
        <ChevronLeft aria-hidden />
      </Button>
      <div
        role="group"
        aria-label="Tag der Woche wählen"
        onKeyDown={onKeyDown}
        className="flex items-center gap-s1"
      >
        {woche.map((tag) => {
          const aktiv = tag === datum;
          const d = alsUtcDate(tag);
          return (
            <button
              key={tag}
              type="button"
              ref={(el) => {
                if (el) {
                  tabRefs.current.set(tag, el);
                } else {
                  tabRefs.current.delete(tag);
                }
              }}
              tabIndex={aktiv ? 0 : -1}
              aria-label={langFormat.format(d)}
              aria-current={aktiv ? "date" : undefined}
              onClick={() => onDatumChange(tag)}
              className={cn(
                "flex min-w-11 flex-col items-center rounded-sm border px-s3 py-s2 transition-colors duration-fast",
                aktiv
                  ? "border-accent bg-accent/15 text-accent-text"
                  : "border-transparent text-text-secondary hover:bg-recess hover:text-text-primary"
              )}
            >
              <span className="text-label-micro uppercase">
                {wochentagFormat.format(d)}
              </span>
              <span className={cn("num text-meta", aktiv && "font-medium")}>
                {tagMonatFormat.format(d)}
              </span>
            </button>
          );
        })}
      </div>
      <Button
        variant="outline"
        size="icon-sm"
        aria-label="Nächster Tag"
        onClick={() => onDatumChange(addTage(datum, 1))}
      >
        <ChevronRight aria-hidden />
      </Button>
      <Popover open={kalenderOffen} onOpenChange={setKalenderOffen}>
        <PopoverTrigger
          render={<Button variant="outline" size="sm" aria-label="Datum im Kalender wählen" />}
        >
          <CalendarDays aria-hidden />
          <span className="num">{tagMonatFormat.format(alsUtcDate(datum))}</span>
        </PopoverTrigger>
        <PopoverContent align="start" className="w-auto">
          <Calendar
            mode="single"
            locale={de}
            selected={alsUtcDate(datum)}
            defaultMonth={alsUtcDate(datum)}
            timeZone="UTC"
            onSelect={(gewaehlt) => {
              if (gewaehlt) {
                onDatumChange(alsIso(gewaehlt));
                setKalenderOffen(false);
              }
            }}
          />
        </PopoverContent>
      </Popover>
    </div>
  );
}
