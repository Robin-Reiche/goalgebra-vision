"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";

import { EmptyState } from "@/components/empty-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  postMappingDecision,
  useMappingQueue,
  type MappingDecisionRequest,
  type MappingField,
  type MappingQueueCase,
} from "@/lib/api/use-data";

/** Feld-Vergleich: Quellenwerte nebeneinander (UX-DR20). "weicht ab" als
 * Wortlabel, nicht abgedeckte Quellen als gestricheltes Tag. */
function FeldVergleich({ field }: { field: MappingField }) {
  return (
    <tr className="border-b border-hairline">
      <th scope="row" className="py-s2 pr-s6 text-left font-normal text-text-muted">
        {field.label}
      </th>
      {field.werte.map((wert) => (
        <td key={wert.quelle} className="py-s2 pr-s6">
          {wert.abgedeckt ? (
            <span className="text-text-primary">{wert.wert}</span>
          ) : (
            <span className="inline-block rounded-xs border border-dashed border-hairline-strong px-s3 text-text-muted">
              nicht abgedeckt
            </span>
          )}
        </td>
      ))}
      <td className="py-s2 pr-s6">
        {field.weicht_ab ? (
          <span className="font-medium text-r-mid-text">weicht ab</span>
        ) : null}
      </td>
    </tr>
  );
}

function formatScore(score: number | null | undefined): string | null {
  if (score === null || score === undefined) {
    return null;
  }
  return score.toLocaleString("de-DE", { maximumFractionDigits: 2 });
}

function QueueFall({
  fall,
  onDecide,
  isSaving,
  error,
}: {
  fall: MappingQueueCase;
  onDecide: (request: MappingDecisionRequest, label: string) => void;
  isSaving: boolean;
  error: string | null;
}) {
  const [zielId, setZielId] = useState("");
  const inputId = useId();
  const score = formatScore(fall.score);
  const basis: Omit<MappingDecisionRequest, "action"> = {
    source: fall.source,
    entity_type: fall.entity_type,
    source_entity_id: fall.source_entity_id,
  };

  return (
    <li className="rounded-lg border border-hairline p-pad-panel">
      <div className="flex flex-wrap items-baseline gap-x-s3 gap-y-s1">
        <span className="text-text-primary font-medium">{fall.source_label}</span>
        <span className="font-mono text-meta text-text-muted">
          {fall.case_type_label} · {fall.entity_type_label} · {fall.source_pair}
        </span>
        {fall.method_label ? (
          <span className="text-meta text-text-muted">
            {fall.method_label}
            {score ? ` (Score ${score})` : ""}
          </span>
        ) : null}
      </div>
      {fall.candidate_label ? (
        <p className="mt-s1 text-meta text-text-secondary">
          Kandidat:{" "}
          <span className="text-text-primary">{fall.candidate_label}</span>
          {fall.candidate_id ? (
            <span className="font-mono text-text-muted"> (ID {fall.candidate_id})</span>
          ) : null}
        </p>
      ) : null}
      <div className="mt-s3 overflow-x-auto">
        <table className="w-full min-w-max border-collapse text-meta">
          <thead>
            <tr className="border-b border-hairline text-left text-text-muted">
              <th scope="col" className="py-s2 pr-s6 font-medium">
                Feld
              </th>
              {fall.fields[0]?.werte.map((wert) => (
                <th scope="col" key={wert.quelle} className="py-s2 pr-s6 font-mono font-medium">
                  {wert.quelle}
                </th>
              ))}
              <th scope="col" className="py-s2 pr-s6 font-medium">
                <span className="sr-only">Abweichung</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {fall.fields.map((field) => (
              <FeldVergleich key={field.label} field={field} />
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-s3 flex flex-wrap items-center gap-s3">
        <Button
          size="sm"
          disabled={isSaving || !fall.candidate_id}
          onClick={() => onDecide({ ...basis, action: "bestaetigt" }, fall.source_label)}
        >
          Bestätigen
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={isSaving}
          onClick={() => onDecide({ ...basis, action: "abgelehnt" }, fall.source_label)}
        >
          Ablehnen
        </Button>
        <div className="flex items-center gap-s2">
          <label htmlFor={inputId} className="text-meta text-text-muted">
            Ziel-ID
          </label>
          <Input
            id={inputId}
            value={zielId}
            onChange={(event) => setZielId(event.target.value)}
            inputMode="numeric"
            placeholder="Transfermarkt-ID"
            className="h-7 w-36 text-meta"
          />
          <Button
            size="sm"
            variant="outline"
            disabled={isSaving || !zielId.trim()}
            onClick={() =>
              onDecide(
                { ...basis, action: "manuell", canonical_id: zielId.trim() },
                fall.source_label
              )
            }
          >
            Manuell zuordnen
          </Button>
        </div>
      </div>
      {error ? (
        <p className="mt-s2 text-meta text-r-bad-text">{error}</p>
      ) : null}
    </li>
  );
}

const SEITE = 200;

function caseKeyOf(request: Pick<MappingDecisionRequest, "source" | "entity_type" | "source_entity_id">): string {
  return `${request.source}:${request.entity_type}:${request.source_entity_id}`;
}

/**
 * Prüf-Queue (FR-46, UX-DR20): offene review- und Stichproben-Fälle als
 * Overlay aus Snapshot plus Nutzer-Store. Entscheidungen wirken sofort
 * (Fall verschwindet, Vermerk erscheint), jedes Speichern wird per
 * aria-live angesagt, alles ist per Tastatur bedienbar. Gezeigt werden
 * die ersten 200 Fälle, "Mehr anzeigen" lädt nach.
 */
export function PruefQueue() {
  const [limit, setLimit] = useState(SEITE);
  const queue = useMappingQueue(limit);
  const queryClient = useQueryClient();
  // aria-live-Ansage je Speichern (UX-DR16): sichtbarer Vermerk +
  // Screenreader. Die laufende Nummer macht identische Texte erneut
  // ansagbar (aria-live reagiert nur auf Textänderung).
  const [ansage, setAnsage] = useState<string | null>(null);
  const ansageNr = useRef(0);
  const [fehler, setFehler] = useState<{ caseKey: string; message: string } | null>(null);
  // Busy-State je Fall statt globaler Sperre; das Ref schützt gegen
  // Doppelklick im selben Tick (State-Updates sind asynchron).
  const [busyKeys, setBusyKeys] = useState<ReadonlySet<string>>(new Set());
  const laufendeRef = useRef<Set<string>>(new Set());

  const announce = (text: string) => {
    ansageNr.current += 1;
    setAnsage(`${text} (${ansageNr.current})`);
  };

  const mutation = useMutation({
    mutationFn: ({
      request,
    }: {
      request: MappingDecisionRequest;
      label: string;
      caseKey: string;
    }) => postMappingDecision(request),
    onSuccess: async (response, { label }) => {
      setFehler(null);
      announce(`Entscheidung zu „${label}“ gespeichert. ${response.data.vermerk}`);
      // Invalidierung abwarten, bevor der Busy-State fällt (onSettled):
      // der Fall verschwindet ohne klickbaren Zwischenzustand.
      await queryClient.invalidateQueries({ queryKey: ["mapping"] });
      // Fokus-Management: der entschiedene Fall verschwindet aus dem DOM,
      // der Fokus geht definiert auf die Überschrift der Queue-Sektion.
      document.getElementById("queue-heading")?.focus();
    },
    onError: (error, { request, label }) => {
      const message =
        error instanceof TypeError
          ? "API nicht erreichbar"
          : error.message || "Unbekannter Fehler";
      setFehler({ caseKey: caseKeyOf(request), message });
      announce(`Entscheidung zu „${label}“ nicht gespeichert: ${message}`);
    },
    onSettled: (_data, _error, { caseKey }) => {
      laufendeRef.current.delete(caseKey);
      setBusyKeys(new Set(laufendeRef.current));
    },
  });

  const decide = (request: MappingDecisionRequest, label: string) => {
    const caseKey = caseKeyOf(request);
    if (laufendeRef.current.has(caseKey)) {
      return; // Doppelklick-Schutz: dieser Fall läuft bereits
    }
    laufendeRef.current.add(caseKey);
    setBusyKeys(new Set(laufendeRef.current));
    mutation.mutate({ request, label, caseKey });
  };

  // Die Live-Region bleibt in JEDEM Zustand gemountet (auch Fehler/leer):
  // nur eine dauerhaft vorhandene Region wird zuverlässig angesagt.
  const liveRegion = (
    <p role="status" aria-live="polite" className="mt-s2 text-meta text-text-secondary">
      {ansage}
    </p>
  );

  if (queue.isPending) {
    return (
      <>
        <p role="status" className="mt-s3 text-meta text-text-muted">
          Prüf-Queue wird geladen …
        </p>
        {liveRegion}
      </>
    );
  }

  if (queue.isError) {
    const message =
      queue.error instanceof TypeError
        ? "API nicht erreichbar"
        : queue.error?.message || "Unbekannter Fehler";
    return (
      <>
        <EmptyState
          className="mt-s3"
          title="Prüf-Queue nicht erreichbar"
          description={`Die offenen Fälle lassen sich gerade nicht laden: ${message}.`}
        />
        {liveRegion}
      </>
    );
  }

  if (!queue.data.data) {
    return (
      <>
        <EmptyState
          className="mt-s3"
          title="Keine Prüf-Queue"
          description={queue.data.meta.data_status || "Unbekannter Zustand"}
        />
        {liveRegion}
      </>
    );
  }

  const faelle = queue.data.data.cases;
  const offeneGesamt = queue.data.data.offene_gesamt;
  if (faelle.length === 0) {
    // Leerzustand (UX-DR14): alles entschieden oder sicher gemappt.
    return (
      <>
        <EmptyState
          className="mt-s3"
          title="Keine offenen Fälle"
          description="Alle Zweifelsfälle sind entschieden oder sicher gemappt. Neue Fälle entstehen beim nächsten Build mit neuen Daten."
        />
        {liveRegion}
      </>
    );
  }

  return (
    <>
      <p className="mt-s1 text-meta text-text-muted">
        {offeneGesamt} offene(r) Fall/Fälle
        {faelle.length < offeneGesamt
          ? `, angezeigt werden die ersten ${faelle.length}`
          : ""}
        . Entscheidungen wirken sofort und greifen ab dem nächsten Build.
      </p>
      {liveRegion}
      <ul className="mt-s3 flex flex-col gap-s4">
        {faelle.map((fall) => (
          <QueueFall
            key={fall.case_id}
            fall={fall}
            isSaving={busyKeys.has(caseKeyOf(fall))}
            error={
              fehler && fehler.caseKey === caseKeyOf(fall) ? fehler.message : null
            }
            onDecide={decide}
          />
        ))}
      </ul>
      {faelle.length < offeneGesamt ? (
        <Button
          size="sm"
          variant="outline"
          className="mt-s3"
          onClick={() => setLimit((wert) => wert + SEITE)}
        >
          Mehr anzeigen ({offeneGesamt - faelle.length} weitere)
        </Button>
      ) : null}
    </>
  );
}
