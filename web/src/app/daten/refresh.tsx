"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/empty-state";
import { Fortschritt } from "@/components/fortschritt";
import { formatStichtag } from "@/components/shell/datenstand-chip";
import { Button } from "@/components/ui/button";
import {
  postJobCancel,
  postJobRefresh,
  useJob,
  useJobs,
  type JobData,
  type JobSourceRow,
} from "@/lib/api/use-data";
import { cn } from "@/lib/utils";

const STATE_LABELS: Record<JobData["state"], string> = {
  queued: "wartet",
  running: "läuft",
  succeeded: "erfolgreich",
  failed: "fehlgeschlagen",
  cancelled: "abgebrochen",
};

const STATE_CLASSES: Record<JobData["state"], string> = {
  queued: "text-text-secondary",
  running: "text-r-mid-text",
  succeeded: "text-r-good-text",
  failed: "text-r-bad-text",
  cancelled: "text-text-muted",
};

// Phasen kommen als technische Namen aus status.json; die Labels sind
// reine Anzeige (deutsche Microcopy).
const PHASE_LABELS: Record<string, string> = {
  wartet: "wartet",
  quellen: "Quellen",
  ingest: "Snapshot-Aufbau",
  mapping: "Mapping",
  "dq-gate": "DQ-Gate",
  aktivierung: "Aktivierung",
  abgeschlossen: "abgeschlossen",
};

const SOURCE_STATUS_LABELS: Record<JobSourceRow["status"], string> = {
  ausstehend: "ausstehend",
  laeuft: "läuft",
  ok: "ok",
  fehler: "fehlgeschlagen",
  budget_stopp: "Budget-Stopp",
};

const SOURCE_STATUS_CLASSES: Record<JobSourceRow["status"], string> = {
  ausstehend: "text-text-muted",
  laeuft: "text-r-mid-text",
  ok: "text-r-good-text",
  fehler: "text-r-bad-text",
  budget_stopp: "text-r-bad-text",
};

function istAktiv(state: JobData["state"]): boolean {
  return state === "queued" || state === "running";
}

function fehlerText(error: unknown): string {
  if (error instanceof TypeError) {
    return "API nicht erreichbar";
  }
  return error instanceof Error && error.message
    ? error.message
    : "Unbekannter Fehler";
}

function formatDauer(sekunden: number): string {
  return `${sekunden.toLocaleString("de-DE", { maximumFractionDigits: 1 })} s`;
}

/** Eine Quellen-Zeile: Fortschritt, Status, aufklappbares Protokoll,
 * Einzel-Retry für fehlgeschlagene Quellen (Refresh nur dieser Quelle). */
function QuellenZeile({
  source,
  retryErlaubt,
  onRetry,
}: {
  source: JobSourceRow;
  retryErlaubt: boolean;
  onRetry: (name: string) => void;
}) {
  const fehlgeschlagen =
    source.status === "fehler" || source.status === "budget_stopp";
  return (
    <tr className="border-b border-hairline align-top">
      <th
        scope="row"
        className="py-s2 pr-s6 text-left font-mono font-normal text-text-primary"
      >
        {source.name}
      </th>
      <td
        className={cn(
          "py-s2 pr-s6 font-medium",
          SOURCE_STATUS_CLASSES[source.status]
        )}
      >
        {SOURCE_STATUS_LABELS[source.status]}
      </td>
      <td className="py-s2 pr-s6 text-text-secondary">{source.requests}</td>
      <td className="py-s2 pr-s6 text-text-secondary">
        {formatDauer(source.duration_s)}
      </td>
      <td className="py-s2 pr-s6 text-text-secondary">
        <div className="max-w-md">{source.message || "–"}</div>
      </td>
      <td className="py-s2 pr-s6">
        {source.protokoll.length > 0 ? (
          <details>
            <summary className="cursor-pointer text-text-secondary">
              Protokoll ({source.protokoll.length} Zeilen)
            </summary>
            <pre className="mt-s2 max-h-64 max-w-xl overflow-auto rounded-xs border border-hairline p-s3 font-mono text-meta text-text-secondary">
              {source.protokoll.join("\n")}
            </pre>
          </details>
        ) : (
          <span className="text-text-muted">–</span>
        )}
      </td>
      <td className="py-s2 pr-s6">
        {fehlgeschlagen && retryErlaubt ? (
          <Button
            size="sm"
            variant="outline"
            aria-label={`Quelle ${source.name} erneut aktualisieren`}
            onClick={() => onRetry(source.name)}
          >
            Erneut versuchen
          </Button>
        ) : null}
      </td>
    </tr>
  );
}

/**
 * Refresh-Sektion (FR-47, AD-6): Start-Button, je Quelle Fortschritt,
 * Status und einsehbares Protokoll, Einzel-Retry, kooperativer Abbruch.
 * Phasenwechsel und Abschluss werden per aria-live angesagt (UX-DR16);
 * gepollt wird nur bei laufendem Job (2s, kein WebSocket/SSE).
 */
export function RefreshSektion() {
  const queryClient = useQueryClient();
  const jobs = useJobs();
  const [gestarteteJobId, setGestarteteJobId] = useState<string | null>(null);
  const [aktionsFehler, setAktionsFehler] = useState<string | null>(null);

  // Re-Discovery (AD-6): läuft beim Laden schon ein Job, beobachtet die
  // Ansicht ihn; sonst zeigt sie den jüngsten abgeschlossenen Lauf.
  const jobListe = jobs.data?.data.jobs ?? [];
  const aktiverAusListe = jobListe.find((job) => istAktiv(job.state)) ?? null;
  const beobachteteId =
    gestarteteJobId ?? aktiverAusListe?.job_id ?? jobListe[0]?.job_id ?? null;
  const jobQuery = useJob(beobachteteId);
  const job = jobQuery.data?.data ?? null;
  const laufAktiv = job !== null && istAktiv(job.state);

  // aria-live-Ansage je Phasenwechsel und Abschluss (UX-DR16): laufende
  // Nummer macht identische Texte erneut ansagbar (Muster Prüf-Queue);
  // sie ist nur für Screenreader gedacht und bleibt visuell unsichtbar.
  const [ansage, setAnsage] = useState<{ text: string; nr: number } | null>(
    null
  );
  const ansageNr = useRef(0);
  const announce = (text: string) => {
    ansageNr.current += 1;
    setAnsage({ text, nr: ansageNr.current });
  };

  const angesagteRef = useRef<string | null>(null);
  const aktivGesehenRef = useRef<Set<string>>(new Set());
  const invalidiertRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!job) {
      return;
    }
    const schluessel = `${job.job_id}|${job.state}|${job.phase}`;
    if (angesagteRef.current === schluessel) {
      return;
    }
    const erstsichtung = angesagteRef.current === null;
    angesagteRef.current = schluessel;
    if (istAktiv(job.state)) {
      aktivGesehenRef.current.add(job.job_id);
      announce(
        `Aktualisierung ${STATE_LABELS[job.state]}: Phase ${
          PHASE_LABELS[job.phase] ?? job.phase
        }.`
      );
      return;
    }
    // Alte, längst beendete Läufe beim Seitenaufbau nicht ansagen.
    if (erstsichtung && !aktivGesehenRef.current.has(job.job_id)) {
      return;
    }
    announce(
      `Aktualisierung ${STATE_LABELS[job.state]}.${job.message ? ` ${job.message}` : ""}`
    );
    // Nach dem Endzustand einmalige Invalidierung: Datenstand, Coverage und
    // Jobs ziehen nach (den Snapshot-Wechsel invalidiert zusätzlich der
    // globale meta.snapshot_id-Vergleich in providers.tsx).
    if (
      aktivGesehenRef.current.has(job.job_id) &&
      !invalidiertRef.current.has(job.job_id)
    ) {
      invalidiertRef.current.add(job.job_id);
      void queryClient.invalidateQueries();
    }
    // Terminal gewordene selbst gestartete Läufe geben die Beobachtung
    // frei: der Pin löst sich, ein neuer aktiver Lauf aus der Liste gewinnt.
    setGestarteteJobId((aktuell) => (aktuell === job.job_id ? null : aktuell));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.job_id, job?.state, job?.phase]);

  const startMutation = useMutation({
    mutationFn: (source?: string) => postJobRefresh(source),
    onSuccess: (response) => {
      setAktionsFehler(null);
      setGestarteteJobId(response.data.job_id);
      aktivGesehenRef.current.add(response.data.job_id);
      announce("Aktualisierung gestartet.");
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Aktualisierung nicht gestartet: ${text}`);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => postJobCancel(jobId),
    onSuccess: () => {
      setAktionsFehler(null);
      announce(
        "Abbruch angefordert: der Lauf endet an der nächsten Phasengrenze."
      );
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Abbruch nicht möglich: ${text}`);
    },
  });

  // Die Live-Region bleibt in JEDEM Zustand gemountet: nur eine dauerhaft
  // vorhandene Region wird zuverlässig angesagt. Der Zähler steht in einem
  // sr-only-Span: Screenreader sagen identische Texte erneut an, sehende
  // Nutzer sehen keine kryptische Nummer.
  const liveRegion = (
    <p
      role="status"
      aria-live="polite"
      className="mt-s2 text-meta text-text-secondary"
    >
      {ansage ? (
        <>
          {ansage.text}
          <span className="sr-only"> ({ansage.nr})</span>
        </>
      ) : null}
    </p>
  );

  const startDisabled =
    laufAktiv ||
    startMutation.isPending ||
    (beobachteteId !== null && jobQuery.isPending);

  const kopf = (
    <div className="mt-s3 flex flex-wrap items-center gap-s3">
      <Button
        size="sm"
        disabled={startDisabled}
        onClick={() => startMutation.mutate(undefined)}
      >
        Aktualisierung starten
      </Button>
      {laufAktiv && job ? (
        <Button
          size="sm"
          variant="outline"
          disabled={cancelMutation.isPending || job.cancel_requested}
          onClick={() => cancelMutation.mutate(job.job_id)}
        >
          {job.cancel_requested ? "Abbruch angefordert" : "Abbrechen"}
        </Button>
      ) : null}
      {aktionsFehler ? (
        <p className="text-meta text-r-bad-text">{aktionsFehler}</p>
      ) : null}
    </div>
  );

  if (jobs.isPending) {
    return (
      <>
        <p role="status" className="mt-s3 text-meta text-text-muted">
          Läufe werden geladen …
        </p>
        {liveRegion}
      </>
    );
  }

  // Fehlerpfade lassen den Kopf (Start-Button) und die Live-Region stehen:
  // eine nicht erreichbare Liste heißt nicht, dass kein Start möglich ist.
  if (jobs.isError) {
    return (
      <>
        {kopf}
        {liveRegion}
        <p className="mt-s3 text-meta text-r-bad-text">
          Die Refresh-Läufe lassen sich gerade nicht laden:{" "}
          {fehlerText(jobs.error)}.
        </p>
        <Button
          className="mt-s2"
          size="sm"
          variant="outline"
          onClick={() => void jobs.refetch()}
        >
          Erneut laden
        </Button>
      </>
    );
  }

  if (jobQuery.isError && !job) {
    return (
      <>
        {kopf}
        {liveRegion}
        <p className="mt-s3 text-meta text-r-bad-text">
          Der Lauf {beobachteteId} lässt sich gerade nicht laden:{" "}
          {fehlerText(jobQuery.error)}.
        </p>
        <Button
          className="mt-s2"
          size="sm"
          variant="outline"
          onClick={() => void jobQuery.refetch()}
        >
          Erneut laden
        </Button>
      </>
    );
  }

  if (!job) {
    return (
      <>
        {kopf}
        {liveRegion}
        <EmptyState
          className="mt-s3"
          title="Noch kein Lauf"
          description="Es wurde noch keine Aktualisierung gestartet. Der Refresh zieht nur aktuelle Spieltage der registrierten Quellen und baut danach einen neuen Snapshot durch das DQ-Gate."
        />
      </>
    );
  }

  return (
    <>
      {kopf}
      {liveRegion}
      <div className="mt-s3 flex flex-wrap items-baseline gap-x-s3 gap-y-s1">
        <span className="font-mono text-meta text-text-secondary">
          Lauf {job.job_id}
        </span>
        <span className={cn("font-medium", STATE_CLASSES[job.state])}>
          {STATE_LABELS[job.state]}
        </span>
        <span className="text-meta text-text-muted">
          Phase: {PHASE_LABELS[job.phase] ?? job.phase}
        </span>
        {/* Kein Fortschrittsbalken ohne Zahl: der Refresh meldet heute keinen
            numerischen Fortschritt, dann bleibt es bei der Phase (AR-11). */}
        <Fortschritt wert={job.fortschritt ?? null} label="Fortschritt des Laufs" />
        {job.started_at_utc ? (
          <span className="text-meta text-text-muted">
            gestartet {formatStichtag(job.started_at_utc)}
          </span>
        ) : null}
        {job.finished_at_utc ? (
          <span className="text-meta text-text-muted">
            beendet {formatStichtag(job.finished_at_utc)}
          </span>
        ) : null}
      </div>
      {job.message ? (
        <p className="mt-s1 max-w-2xl text-meta text-text-secondary">
          {job.message}
        </p>
      ) : null}
      {job.sources.length === 0 ? (
        <EmptyState
          className="mt-s3"
          title="Keine Quellen im Lauf"
          description="Dieser Lauf trägt keine Quellen-Einträge (zum Beispiel ein fehlgeschlagener Start)."
        />
      ) : (
        <div className="mt-s3 overflow-x-auto">
          <table className="w-full min-w-max border-collapse text-meta">
            <thead>
              <tr className="border-b border-hairline text-left text-text-muted">
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  Quelle
                </th>
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  Status
                </th>
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  Requests
                </th>
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  Dauer
                </th>
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  Meldung
                </th>
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  Protokoll
                </th>
                <th scope="col" className="py-s2 pr-s6 font-medium">
                  <span className="sr-only">Aktion</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {job.sources.map((source) => (
                <QuellenZeile
                  key={source.name}
                  source={source}
                  retryErlaubt={!laufAktiv && !startMutation.isPending}
                  onRetry={(name) => startMutation.mutate(name)}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
