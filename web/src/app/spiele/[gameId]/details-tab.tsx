"use client";

import { EmptyState } from "@/components/empty-state";
import { cn } from "@/lib/utils";
import type {
  FormAusgang,
  GameDetailData,
  H2hEntry,
  TeamForm,
} from "@/lib/api/use-games";

import { formatDatum } from "./format";

const AUSGANG_LABELS: Record<FormAusgang, string> = {
  S: "Sieg",
  U: "Unentschieden",
  N: "Niederlage",
};

// Zweikanal-Regel (DESIGN.md Chart-Encodings): S auf hit-Tint mit hit-text,
// N auf r-bad-Tint mit r-bad-text, U neutral — der Buchstabe ist immer
// sichtbar, Farbe ist nie der einzige Kanal.
const AUSGANG_CLASSES: Record<FormAusgang, string> = {
  S: "border-hit/35 bg-hit/10 text-hit-text",
  N: "border-r-bad/35 bg-r-bad/10 text-r-bad-text",
  U: "border-hairline-strong text-text-secondary",
};

function FormChip({ ausgang, datum }: { ausgang: FormAusgang; datum: string | null }) {
  return (
    <li
      className={cn(
        "num flex size-5 items-center justify-center rounded-xs border text-meta font-medium",
        AUSGANG_CLASSES[ausgang]
      )}
    >
      <span aria-hidden>{ausgang}</span>
      <span className="sr-only">
        {AUSGANG_LABELS[ausgang]}
        {datum ? ` am ${formatDatum(datum)}` : ""}
      </span>
    </li>
  );
}

/** Form eines Teams: bis zu 5 Chips, chronologisch (jüngstes rechts). */
function FormZeile({ form }: { form: TeamForm }) {
  return (
    <div className="flex items-center justify-between gap-s4 py-s2">
      <span className="truncate text-body text-text-primary">
        {form.name ?? "Unbekannt"}
      </span>
      {form.spiele.length > 0 ? (
        <ol
          aria-label={`Form ${form.name ?? "Unbekannt"}: letzte ${form.spiele.length} Spiele`}
          className="m-0 flex list-none gap-s2 p-0"
        >
          {form.spiele.map((eintrag) => (
            <FormChip
              key={eintrag.game_id}
              ausgang={eintrag.ausgang}
              datum={eintrag.datum}
            />
          ))}
        </ol>
      ) : (
        <span className="text-meta text-text-muted">
          keine beendeten Spiele im Datenbestand
        </span>
      )}
    </div>
  );
}

function H2hZeile({ duell }: { duell: H2hEntry }) {
  const mitErgebnis = duell.home_goals !== null && duell.away_goals !== null;
  return (
    <li className="grid grid-cols-[5.5rem_1fr_auto_1fr] items-center gap-s4 border-b border-hairline py-s2">
      <span className="num text-meta text-text-secondary">
        {duell.datum ? formatDatum(duell.datum) : "–"}
      </span>
      <span className="truncate text-right text-body text-text-primary">
        {duell.home_name ?? "Unbekannt"}
      </span>
      <span
        className={cn(
          "num min-w-9 text-center text-body",
          mitErgebnis ? "font-medium text-text-primary" : "text-text-muted"
        )}
      >
        {mitErgebnis ? `${duell.home_goals}:${duell.away_goals}` : "–:–"}
      </span>
      <span className="truncate text-body text-text-primary">
        {duell.away_name ?? "Unbekannt"}
      </span>
    </li>
  );
}

/**
 * Details-Tab (Story 2.2): H2H (bis zu 5 frühere Duelle mit Datum und
 * Ergebnis, ohne Auffüllung) und die Form beider Teams als S/U/N-Chips.
 */
export function DetailsTab({ data }: { data: GameDetailData }) {
  return (
    <div className="flex flex-col gap-s7">
      <section aria-label="Direkter Vergleich">
        <h2 className="border-b border-hairline-strong pb-s2 text-heading-panel">
          Direkter Vergleich
        </h2>
        {data.h2h.length > 0 ? (
          <ul className="m-0 list-none p-0">
            {data.h2h.map((duell) => (
              <H2hZeile key={duell.game_id} duell={duell} />
            ))}
          </ul>
        ) : (
          <EmptyState
            className="mt-s4"
            title="Keine früheren Duelle"
            description="Für diese Begegnung liegen im Datenbestand keine früheren Duelle vor."
          />
        )}
      </section>
      <section aria-label="Form">
        <h2 className="border-b border-hairline-strong pb-s2 text-heading-panel">
          Form
          <span className="ml-s3 text-meta font-normal text-text-muted">
            letzte 5 Spiele, jüngstes rechts
          </span>
        </h2>
        {/* form_heim/form_auswaerts sind laut Schema nie null: beide Zeilen
            rendern immer, leere Chip-Listen zeigt FormZeile als gedämpften
            Hinweis — die Sektion ist nie nur eine Überschrift. */}
        <div className="mt-s2 divide-y divide-hairline">
          <FormZeile form={data.form_heim} />
          <FormZeile form={data.form_auswaerts} />
        </div>
      </section>
    </div>
  );
}
