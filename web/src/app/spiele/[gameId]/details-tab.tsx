"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { ArrowLeftRight, Goal, RectangleVertical } from "lucide-react";
import type { ComponentType } from "react";

import { EmptyState } from "@/components/empty-state";
import { Skeleton } from "@/components/skeleton";
import { Wappen } from "@/components/wappen";
import { cn } from "@/lib/utils";
import type {
  FormAusgang,
  GameDetailData,
  H2hEntry,
  SpielerRef,
  TeamForm,
  TimelineEvent,
} from "@/lib/api/use-games";

import { formatDatum } from "./format";

// Momentum-Chart lazy (next/dynamic): recharts bleibt aus dem Details-
// Bundle, bis die Sektion wirklich rendert; bis dahin steht das Skeleton
// in Ziel-Geometrie (kein Layout-Sprung).
const MomentumChart = dynamic(
  () =>
    import("@/components/charts/momentum-chart").then(
      (modul) => modul.MomentumChart
    ),
  { loading: () => <MomentumSkeleton /> }
);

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
      <span className="flex min-w-0 items-center gap-s3">
        <Wappen clubId={form.club_id} groesse={16} />
        <span className="truncate text-body text-text-primary">
          {form.name ?? "Unbekannt"}
        </span>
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
      {/* Fixture-Muster wie in der Tagesliste: Wappen an der Ergebnis-Seite. */}
      <span className="flex min-w-0 items-center justify-end gap-s3">
        <span className="truncate text-body text-text-primary">
          {duell.home_name ?? "Unbekannt"}
        </span>
        <Wappen clubId={duell.home_club_id} groesse={16} />
      </span>
      <span
        className={cn(
          "num min-w-9 text-center text-body",
          mitErgebnis ? "font-medium text-text-primary" : "text-text-muted"
        )}
      >
        {mitErgebnis ? `${duell.home_goals}:${duell.away_goals}` : "–:–"}
      </span>
      <span className="flex min-w-0 items-center gap-s3">
        <Wappen clubId={duell.away_club_id} groesse={16} />
        <span className="truncate text-body text-text-primary">
          {duell.away_name ?? "Unbekannt"}
        </span>
      </span>
    </li>
  );
}

// --- Event-Timeline (Story 2.4) ---------------------------------------------

/** Minute als "45+2'" (num-Utility im Träger); ohne Minute "–". */
function minutenText(event: TimelineEvent): string {
  if (event.minute === null) {
    return "–";
  }
  return `${event.minute}${event.minute_added !== null ? `+${event.minute_added}` : ""}'`;
}

const KARTEN_LABELS: Record<string, string> = {
  gelb: "Gelbe Karte",
  rot: "Rote Karte",
  gelbrot: "Gelb-Rote Karte",
};

// Kartenfarbe als zweiter Kanal neben dem deutschen Text: gelb/gelbrot auf
// r-mid (Goldton), rot auf r-bad — nie Farbe allein (Zweikanal-Regel).
const KARTEN_ICON_CLASSES: Record<string, string> = {
  gelb: "fill-r-mid text-r-mid",
  rot: "fill-r-bad text-r-bad",
  gelbrot: "fill-r-mid text-r-bad",
};

/** Zusatz-Label je Tor-Art (Story 10.3): Elfmeter- und Eigentor sichtbar
 * getrennt, Eigentor mit dem Hinweis, dass das Tor fürs Gegenteam zählt. */
const TOR_ART_LABEL: Record<string, string> = {
  regular: "Tor",
  elfmeter: "Tor (Elfmeter)",
  eigentor: "Eigentor",
};

/** Event-Typ als Symbol plus deutscher Text (nie Farbe/Symbol allein). */
function eventTypAnzeige(event: TimelineEvent): {
  Icon: ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  label: string;
  iconClass: string;
} {
  if (event.typ === "tor") {
    const art = event.tor_art ?? "regular";
    return {
      Icon: Goal,
      label: TOR_ART_LABEL[art] ?? "Tor",
      // Eigentor gedämpft (es ist kein Tor des angezeigten Schützen), Elfmeter
      // und reguläres Tor im Akzent — Farbe als zweiter Kanal neben dem Text.
      iconClass: art === "eigentor" ? "text-text-secondary" : "text-accent-text",
    };
  }
  if (event.typ === "karte") {
    const farbe = event.karten_typ ?? "";
    return {
      Icon: RectangleVertical,
      label: KARTEN_LABELS[farbe] ?? "Karte",
      iconClass: KARTEN_ICON_CLASSES[farbe] ?? "text-text-secondary",
    };
  }
  return { Icon: ArrowLeftRight, label: "Wechsel", iconClass: "text-text-secondary" };
}

/** Spielername als Link auf /spieler/{player_id}, nur wenn die kanonische
 * ID vorliegt; ohne ID reiner Text, ohne Namen ein neutraler Platzhalter
 * (AR-5: nie falsch verlinken, nie raten). */
function SpielerName({ spieler }: { spieler: SpielerRef | null | undefined }) {
  if (!spieler) {
    return <span className="text-text-muted">unbekannt</span>;
  }
  const name = spieler.name ?? `Spieler ${spieler.player_id}`;
  if (spieler.player_id === null) {
    return <span>{name}</span>;
  }
  return (
    <Link
      href={`/spieler/${spieler.player_id}`}
      className="text-accent-text underline-offset-2 hover:underline"
    >
      {name}
    </Link>
  );
}

function EventInhalt({ event }: { event: TimelineEvent }) {
  const { Icon, label, iconClass } = eventTypAnzeige(event);
  return (
    <span className="inline-flex items-start gap-s2 text-body text-text-primary">
      <Icon aria-hidden className={cn("mt-px size-4 shrink-0", iconClass)} />
      <span>
        <span className="text-text-secondary">{label}</span>{" "}
        {event.typ === "wechsel" ? (
          <>
            <SpielerName spieler={event.spieler_ein} />{" "}
            <span className="text-meta text-text-muted">
              für <SpielerName spieler={event.spieler} />
            </span>
          </>
        ) : (
          <>
            <SpielerName spieler={event.spieler} />
            {event.typ === "tor" && event.assist ? (
              <span className="text-meta text-text-muted">
                {" "}
                (Vorlage: <SpielerName spieler={event.assist} />)
              </span>
            ) : null}
          </>
        )}
      </span>
    </span>
  );
}

/** Eine Timeline-Zeile: Heim links, Auswärts rechts, Minute mittig; die
 * Seite steht zusätzlich sr-only im Text (Position ist nie der einzige
 * Kanal). Ohne Heim/Auswärts-Zuordnung läuft die Zeile mittig über die
 * volle Breite. */
function TimelineZeile({ event }: { event: TimelineEvent }) {
  const minute = (
    <span className="num min-w-11 text-center text-meta text-text-secondary">
      {minutenText(event)}
    </span>
  );
  if (event.heim === null) {
    return (
      <li className="flex items-start justify-center gap-s4 border-b border-hairline py-s2">
        {minute}
        <EventInhalt event={event} />
      </li>
    );
  }
  return (
    <li className="grid grid-cols-[1fr_auto_1fr] items-start gap-s4 border-b border-hairline py-s2">
      <span className="flex justify-end text-right">
        {event.heim ? (
          <>
            <span className="sr-only">Heim: </span>
            <EventInhalt event={event} />
          </>
        ) : null}
      </span>
      {minute}
      <span className="flex justify-start">
        {!event.heim ? (
          <>
            <span className="sr-only">Auswärts: </span>
            <EventInhalt event={event} />
          </>
        ) : null}
      </span>
    </li>
  );
}

function TimelineSektion({ data }: { data: GameDetailData }) {
  const slot = data.timeline;
  return (
    <section aria-label="Spielverlauf">
      <h2 className="border-b border-hairline-strong pb-s2 text-heading-panel">
        Spielverlauf
      </h2>
      {slot.data ? (
        <ol className="m-0 mt-s2 list-none p-0">
          {slot.data.events.map((event) => (
            <TimelineZeile key={event.event_id} event={event} />
          ))}
        </ol>
      ) : (
        <EmptyState
          className="mt-s4"
          // source_failed heißt: Bestand vorhanden, aber nicht lesbar —
          // ehrlicher Titel statt "noch keine" (das wäre not_covered).
          title={
            slot.absence?.code === "source_failed"
              ? "Spielereignisse nicht lesbar"
              : "Noch keine Spielereignisse"
          }
          description={
            slot.absence?.erklaerung ??
            "Für dieses Spiel liegen keine Ereignisse vor."
          }
        />
      )}
    </section>
  );
}

// --- Momentum (Story 2.4) ----------------------------------------------------

/** Herkunfts-Label der Datenbasis-Zeile (AR-15): technische quelle-Kennung
 * aus dem Snapshot in lesbares Deutsch. */
const MOMENTUM_HERKUNFT: Record<string, string> = {
  "eigene-berechnung": "eigene Berechnung aus Spielereignissen",
  sofascore: "Sofascore",
};

/** Datenbasis je Quellwahl (Story 10.3): Titel, Datenbasis-Text und die
 * ehrliche Grenze des schussbasierten Fallbacks im Klartext. */
const MOMENTUM_DATENBASIS: Record<
  string,
  { titel: string; label: string; grenze?: string }
> = {
  sofascore_graph: {
    titel: "Momentum",
    label: "Quell-Momentum je Spielminute (Druckdaten der Quelle)",
  },
  schuss_xg: {
    titel: "Gefahren-Momentum",
    label: "schussbasiertes Gefahren-Momentum (Torgefahr je Schuss über xG)",
    grenze:
      "Druckphasen ohne Abschluss bleiben unsichtbar, Ecken sind zeitpunktgenau nicht verfügbar",
  },
  schuss_zahl: {
    titel: "Gefahren-Momentum",
    label: "schussbasiertes Gefahren-Momentum (Schusszeitpunkte, Saison ohne xG)",
    grenze:
      "Druckphasen ohne Abschluss bleiben unsichtbar, Ecken sind zeitpunktgenau nicht verfügbar",
  },
};

/** Fallback für Alt-Snapshots (datenbasis eigene-berechnung o. ä.). */
function momentumDatenbasis(datenbasis: string) {
  return (
    MOMENTUM_DATENBASIS[datenbasis] ?? {
      titel: "Momentum",
      label: "Momentum je Spielminute aus dem aktiven Snapshot",
    }
  );
}

/** Skeleton in Ziel-Geometrie des Momentum-Charts (Legende, Fläche,
 * Datenbasis-Zeile), damit der lazy geladene Chart ohne Layout-Sprung
 * erscheint. Eigenes Markup statt Chart-Import: recharts bleibt im
 * dynamic-Chunk. */
function MomentumSkeleton() {
  return (
    <div aria-hidden className="flex flex-col gap-s4">
      <Skeleton className="h-[14px] w-72 max-w-full" />
      <Skeleton className="h-[200px] w-full" />
      <Skeleton className="h-[13px] w-80 max-w-full" />
    </div>
  );
}

function MomentumSektion({ data }: { data: GameDetailData }) {
  const momentum = data.momentum;
  if (!momentum) {
    return null;
  }
  const heimName = data.spiel.home_name ?? "Heim";
  const auswaertsName = data.spiel.away_name ?? "Auswärts";
  const info = momentumDatenbasis(momentum.datenbasis);
  // Der Fallback nennt seine Grenze im Klartext in der Datenbasis-Zeile.
  const datenbasis = info.grenze ? `${info.label} — ${info.grenze}` : info.label;
  return (
    <section aria-label="Momentum">
      <h2 className="border-b border-hairline-strong pb-s2 text-heading-panel">
        {info.titel}
      </h2>
      <div className="mt-s4">
        <MomentumChart
          punkte={momentum.punkte}
          tore={momentum.tore.map((tor) => ({
            minute: tor.minute,
            heim: tor.heim ?? null,
            spielerName: tor.spieler_name ?? null,
            torArt: tor.tor_art ?? null,
          }))}
          karten={momentum.karten.map((karte) => ({
            minute: karte.minute,
            heim: karte.heim ?? null,
            kartenTyp: karte.karten_typ ?? null,
            spielerName: karte.spieler_name ?? null,
          }))}
          heimName={heimName}
          auswaertsName={auswaertsName}
          ariaLabel={`${info.titel}-Verlauf ${heimName} gegen ${auswaertsName}: Druckwerte je Spielminute von -100 bis 100, positiv heißt ${heimName}`}
          datenbasis={datenbasis}
          quelle={MOMENTUM_HERKUNFT[momentum.quelle] ?? momentum.quelle}
        />
      </div>
    </section>
  );
}

/**
 * Details-Tab (Story 2.2/2.4): Spielverlauf (Event-Timeline) und Momentum
 * nur für begonnene/beendete Spiele (anstehend: H2H/Form ohne leere
 * Timeline, UX-DR9; die Momentum-Sektion entfällt zusätzlich bei momentum
 * null, FR-8), darunter H2H (bis zu 5 frühere Duelle) und die Form beider
 * Teams als S/U/N-Chips.
 */
export function DetailsTab({ data }: { data: GameDetailData }) {
  const begonnen = data.spiel.status !== "anstehend";
  return (
    <div className="flex flex-col gap-s7">
      {begonnen ? <TimelineSektion data={data} /> : null}
      {begonnen ? <MomentumSektion data={data} /> : null}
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
