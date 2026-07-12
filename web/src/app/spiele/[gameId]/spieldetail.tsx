"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { EmptyState } from "@/components/empty-state";
import { Skeleton } from "@/components/skeleton";
import { formatStichtag } from "@/components/shell/datenstand-chip";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useGameDetail, type GameDetailData } from "@/lib/api/use-games";
import { cn } from "@/lib/utils";

import { DetailsTab } from "./details-tab";
import { Spielkopf } from "./spielkopf";

// Tab-Optik laut DESIGN.md: aktiv = text-primary mit 1px-Akzent-Unterkante,
// inaktiv = text-secondary, Hover hebt auf text-primary ohne Unterkante —
// keine shadcn-Default-Tab-Optik. Die Unterkante liegt auf der Hairline der
// Liste (variant="line" liefert den after-Mechanismus, hier auf 1px Akzent).
const tabTriggerClass = cn(
  "h-auto flex-none rounded-none px-s2 py-s3 text-body font-normal text-text-secondary",
  "transition-colors duration-fast hover:text-text-primary",
  "data-active:font-medium data-active:text-text-primary",
  "after:bg-accent group-data-horizontal/tabs:after:-bottom-px group-data-horizontal/tabs:after:h-px"
);

const TABS = [
  { value: "details", label: "Details" },
  { value: "statistiken", label: "Statistiken" },
  { value: "aufstellungen", label: "Aufstellungen" },
  { value: "vorhersage", label: "Vorhersage" },
] as const;

/** Absence-Panel eines Tabs: die deutsche Erklärung kommt unverändert aus
 * dem Backend (Absence-Vertrag), das UI setzt nur die Überschrift. */
function AbsencePanel({ title, erklaerung }: { title: string; erklaerung: string }) {
  return <EmptyState className="mt-s4" title={title} description={erklaerung} />;
}

/** Skeleton in Ziel-Geometrie (Spielkopf, Tab-Leiste, Panel), damit der
 * Wechsel zu echten Daten ohne Layout-Sprung passiert. */
function SpieldetailSkeleton() {
  return (
    <div className="mt-s6">
      <p role="status" className="sr-only">
        Spieldetail wird geladen …
      </p>
      <div aria-hidden>
        <Skeleton className="h-[16px] w-64" />
        <Skeleton className="mx-auto mt-s3 h-[26px] w-96 max-w-full" />
        <Skeleton className="mx-auto mt-s3 h-[16px] w-72 max-w-full" />
        <Skeleton className="mt-s7 h-[34px] w-80 max-w-full" />
        <div className="mt-s6 space-y-s2">
          {[0, 1, 2, 3, 4].map((zeile) => (
            <Skeleton key={zeile} className="h-[25px] w-full" />
          ))}
        </div>
      </div>
    </div>
  );
}

function fehlerText(error: unknown): string {
  if (error instanceof TypeError) {
    return "API nicht erreichbar";
  }
  return error instanceof Error && error.message
    ? error.message
    : "Unbekannter Fehler";
}

function GeladenesDetail({ data }: { data: GameDetailData }) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    // Fokus auf die Seitenüberschrift nach Navigation (UX): Screenreader
    // announcen die Begegnung, die Tastatur startet am Spielkopf. tabIndex
    // -1 ohne sichtbaren Ring, Muster wie #hauptinhalt im Layout.
    headingRef.current?.focus();
  }, [data.spiel.game_id]);
  return (
    <>
      <Spielkopf data={data} headingRef={headingRef} />
      <Tabs defaultValue="details" className="mt-s6">
        <TabsList
          variant="line"
          // Pfeiltasten wechseln den aktiven Tab direkt (AC), nicht nur den
          // Fokus: Base-UI-Default ist manuelle Aktivierung per Enter/Space.
          activateOnFocus
          className="h-auto w-full justify-start gap-s6 rounded-none border-b border-hairline p-0"
        >
          {TABS.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value} className={tabTriggerClass}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="details" className="mt-s6">
          <DetailsTab data={data} />
        </TabsContent>
        <TabsContent value="statistiken" className="mt-s6">
          <AbsencePanel
            title="Noch keine Statistiken"
            erklaerung={data.statistiken.absence.erklaerung}
          />
        </TabsContent>
        <TabsContent value="aufstellungen" className="mt-s6">
          <AbsencePanel
            title="Noch keine Aufstellungen"
            erklaerung={data.aufstellungen.absence.erklaerung}
          />
        </TabsContent>
        <TabsContent value="vorhersage" className="mt-s6">
          <AbsencePanel
            title="Keine Vorhersage"
            erklaerung={
              data.vorhersage.absence?.erklaerung ??
              "Für dieses Spiel liegt keine Vorhersage vor."
            }
          />
        </TabsContent>
      </Tabs>
    </>
  );
}

/**
 * Spieldetail (Story 2.2): Spielkopf mit Wetter, statusabhängige Tabs
 * (Details, Statistiken, Aufstellungen, Vorhersage; per Pfeiltasten
 * bedienbar), H2H und Form. Alle Zustände kommen aus der API-Response,
 * nie aus der Systemuhr.
 */
export function Spieldetail({ gameId }: { gameId: string }) {
  const detail = useGameDetail(gameId);

  const zurueck = (
    <p className="text-meta">
      <Link
        href="/spiele"
        className="text-accent-text underline-offset-2 hover:underline"
      >
        ← Zur Spielübersicht
      </Link>
    </p>
  );

  if (detail.isPending) {
    return (
      <>
        {zurueck}
        <SpieldetailSkeleton />
      </>
    );
  }

  if (detail.isError) {
    // 404 (unbekannte ID) und 422 (ungültige ID) tragen die deutsche
    // problem+json-Meldung, die fetchApi als Error-Message durchreicht.
    return (
      <>
        {zurueck}
        <EmptyState
          className="mt-s6"
          title="Spiel nicht ladbar"
          description={fehlerText(detail.error)}
        />
      </>
    );
  }

  if (!detail.data.data) {
    const meta = detail.data.meta;
    const keinSnapshot =
      !meta.data_status || meta.data_status === "Kein Snapshot aktiv";
    const title = keinSnapshot ? "Kein Snapshot aktiv" : "Spiel nicht ladbar";
    const description =
      meta.data_status && meta.data_status !== title
        ? meta.data_status
        : "Die App liest alle Spieldaten aus einem versionierten Snapshot. Es ist noch keiner aktiv.";
    return (
      <>
        {zurueck}
        <EmptyState
          className="mt-s6"
          title={title}
          description={description}
          hint={
            <Link
              href="/daten"
              className="text-accent-text underline-offset-2 hover:underline"
            >
              Zum Daten-Bereich
            </Link>
          }
        />
      </>
    );
  }

  const meta = detail.data.meta;
  return (
    <>
      {zurueck}
      <div className="mt-s4">
        <GeladenesDetail data={detail.data.data} />
      </div>
      {meta.cutoff_utc ? (
        <p className="mt-s6 text-meta text-text-muted">
          Datenstand: {formatStichtag(meta.cutoff_utc)} · Snapshot{" "}
          <span className="font-mono text-text-secondary">
            {meta.snapshot_id}
          </span>
        </p>
      ) : null}
    </>
  );
}
