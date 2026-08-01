"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/empty-state";
import { Fortschritt } from "@/components/fortschritt";
import { Skeleton } from "@/components/skeleton";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  befundKriterien,
  cancelTracking,
  confirmAnalyse,
  deleteAnalyse,
  restartPreflight,
  startTracking,
  uploadVideo,
  useVisionAnalysen,
  VISION_QUERY_KEY,
  type VisionAnalyseData,
  type VisionParameters,
  type VisionZustand,
} from "@/lib/api/use-vision";
import { cn } from "@/lib/utils";

// Das Wort ist der Kanal, die Farbe nur der zweite (UX-DR16). Deshalb tragen
// die vier Tracking-Zustände "Voll-Lauf" im Text: "Fehlgeschlagen" allein
// ließe sich nicht vom fehlgeschlagenen Eignungs-Check unterscheiden.
const ZUSTAND_LABELS: Record<VisionZustand, string> = {
  preflight_laeuft: "Eignungs-Check läuft",
  preflight_bestanden: "Geeignet",
  preflight_warnung: "Wartet auf Bestätigung",
  preflight_bestaetigt: "Bestätigt",
  preflight_fehlgeschlagen: "Fehlgeschlagen",
  tracking_laeuft: "Voll-Lauf läuft",
  tracking_fertig: "Voll-Lauf fertig",
  tracking_fehlgeschlagen: "Voll-Lauf fehlgeschlagen",
  tracking_abgebrochen: "Voll-Lauf abgebrochen",
};

const ZUSTAND_CLASSES: Record<VisionZustand, string> = {
  preflight_laeuft: "text-r-mid-text",
  preflight_bestanden: "text-r-good-text",
  preflight_warnung: "text-text-secondary",
  preflight_bestaetigt: "text-text-secondary",
  preflight_fehlgeschlagen: "text-r-bad-text",
  tracking_laeuft: "text-r-mid-text",
  tracking_fertig: "text-r-good-text",
  tracking_fehlgeschlagen: "text-r-bad-text",
  tracking_abgebrochen: "text-text-muted",
};

// Phasen kommen als technische Namen aus status.json, die Labels sind reine
// Anzeige. Der Eignungs-Check steht oben, der Voll-Lauf darunter in seiner
// Ablauf-Reihenfolge. Eine unbekannte Phase fällt als Rohtext durch
// (`phaseLabel`), sie darf nie zu einer leeren Zeile werden.
const PHASE_LABELS: Record<string, string> = {
  wartet: "wartet",
  "video oeffnen": "Video öffnen",
  stichproben: "Stichproben",
  linien: "Feldlinien",
  homographie: "Probe-Kalibrierung",
  befund: "Befund",
  "modelle laden": "Modelle laden",
  "input-hash": "Eingabe-Prüfsumme",
  objekterkennung: "Objekterkennung",
  "team-zuordnung": "Team-Zuordnung",
  "spieler-tracking": "Spieler-Tracking",
  "ball-tracking": "Ball-Tracking",
  feldkalibrierung: "Feldkalibrierung",
  kamerakompensation: "Kamerabewegungs-Kompensation",
  kennzahlen: "Kennzahlen",
  manifest: "Manifest",
  abgeschlossen: "abgeschlossen",
};

function phaseLabel(phase: string | null): string | null {
  return phase ? (PHASE_LABELS[phase] ?? phase) : null;
}

function fehlerText(error: unknown): string {
  if (error instanceof TypeError) {
    return "API nicht erreichbar";
  }
  return error instanceof Error && error.message ? error.message : "Unbekannter Fehler";
}

function formatGroesse(bytes: number): string {
  const gb = bytes / 1_000_000_000;
  if (gb >= 1) {
    return `${gb.toLocaleString("de-DE", { maximumFractionDigits: 1 })} GB`;
  }
  return `${(bytes / 1_000_000).toLocaleString("de-DE", { maximumFractionDigits: 0 })} MB`;
}

function formatDauer(sekunden: number): string {
  return `${Math.round(sekunden / 60).toLocaleString("de-DE")} Min Video`;
}

/** Rohzahl aus dem Befund, deutsche Formatierung nur hier im Frontend (AD-7). */
function formatMesswert(wert: number | null): string | null {
  return wert === null ? null : wert.toLocaleString("de-DE", { maximumFractionDigits: 2 });
}

function formatDatum(iso: string): string {
  const datum = new Date(iso);
  return Number.isNaN(datum.getTime())
    ? iso
    : datum.toLocaleDateString("de-DE", {
        weekday: "short",
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
      });
}

/** Mono-Uppercase-Tag nach UX-DR6. */
function StatusTag({ zustand }: { zustand: VisionZustand }) {
  return (
    <span
      className={cn(
        "inline-block rounded-xs border border-hairline-strong px-s2 num text-label-micro uppercase",
        ZUSTAND_CLASSES[zustand]
      )}
    >
      {ZUSTAND_LABELS[zustand]}
    </span>
  );
}

function BefundZeilen({ analyse }: { analyse: VisionAnalyseData }) {
  const kriterien = befundKriterien(analyse);
  if (kriterien.length === 0) {
    return null;
  }
  return (
    <ul className="mt-s2 space-y-s1">
      {kriterien.map((kriterium) => (
        <li key={kriterium.name} className="text-meta">
          {/* Das Wort ist der Kanal, die Zahl der Beleg (UX-DR16): der
              deutsche Satz aus dem Backend steht oben, die Messwerte
              darunter in einer eigenen Zeile. Inline hinter dem Satzpunkt
              verschmolzen sie zu Lesefallen wie "nötig sind 8.12 / 8". */}
          <p className={kriterium.erfuellt ? "text-text-secondary" : "text-r-bad-text"}>
            {kriterium.erklaerung}
          </p>
          {kriterium.gemessen === null ? null : (
            /* Richtungsneutral: bei den Feldlinien ist die Schwelle ein
               Minimum, beim Reprojektionsfehler ein Maximum. Der Befund
               führt die Richtung nicht mit, "12 von 8" wäre falsch. */
            <p className="num text-text-muted">
              gemessen {formatMesswert(kriterium.gemessen)} · Schwelle{" "}
              {formatMesswert(kriterium.schwelle)} · {kriterium.einheit}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Skeleton in Ziel-Geometrie der Analysen-Zeilen, damit der Wechsel zu
 * echten Daten ohne Layout-Sprung passiert (UX-DR14). */
function AnalysenSkeleton() {
  return (
    <div>
      <p role="status" className="sr-only">
        Analysen werden geladen …
      </p>
      {[0, 1, 2].map((zeile) => (
        <div key={zeile} className="border-b border-hairline px-pad-panel py-s3 last:border-b-0">
          <Skeleton className="h-[20px] w-2/3" />
          <Skeleton className="mt-s1 h-[14px] w-1/2" />
        </div>
      ))}
    </div>
  );
}

function AnalyseZeile({
  analyse,
  onBestaetigen,
  onNeustart,
  onVollLauf,
  onVollLaufAbbruch,
  onLoeschen,
  aktionLaeuft,
}: {
  analyse: VisionAnalyseData;
  onBestaetigen: (id: string) => void;
  onNeustart: (id: string) => void;
  onVollLauf: (id: string) => void;
  onVollLaufAbbruch: (analyse: VisionAnalyseData) => void;
  onLoeschen: (analyse: VisionAnalyseData) => void;
  aktionLaeuft: boolean;
}) {
  const trackingLaeuft = analyse.zustand === "tracking_laeuft";
  const laeuft = analyse.zustand === "preflight_laeuft" || trackingLaeuft;
  const phase = phaseLabel(analyse.phase);
  // Der Voll-Lauf ist auch aus einem beendeten Lauf heraus wieder startbar
  // (AC-3, AC-4): abgebrochen und fehlgeschlagen sind keine Sackgassen, und
  // ein Neu-Lauf über ein fertiges Ergebnis ist ausdrücklich erlaubt.
  const startbar =
    analyse.zustand === "preflight_bestanden" ||
    analyse.zustand === "preflight_bestaetigt";
  // Aus einem beendeten Lauf heraus heißt der Button "neu starten": ein
  // zweiter Lauf verwirft die Artefakte des ersten, das darf nicht wie ein
  // harmloser Erst-Start aussehen.
  const neuStartbar =
    analyse.zustand === "tracking_fertig" ||
    analyse.zustand === "tracking_fehlgeschlagen" ||
    analyse.zustand === "tracking_abgebrochen";
  return (
    <li className="border-b border-hairline px-pad-panel py-s3 last:border-b-0">
      <div className="flex flex-wrap items-start gap-s3">
        <div className="min-w-0 flex-1">
          <p className="truncate text-body">{analyse.dateiname}</p>
          <p className="num mt-s1 text-meta text-text-muted">
            {formatDatum(analyse.angelegt_utc)} · {formatDauer(analyse.dauer_s)} ·{" "}
            {formatGroesse(analyse.groesse_bytes)}
          </p>
        </div>
        <div className="flex flex-col items-start gap-s1">
          <StatusTag zustand={analyse.zustand} />
          {laeuft && phase ? (
            <span className="font-mono text-meta text-text-muted">{phase}</span>
          ) : null}
          {/* Fortschritt nur während des Laufs, und nur wenn die API eine
              Zahl liefert: bei null bleibt es bei der Phase (AR-11). */}
          {laeuft ? (
            <Fortschritt
              wert={analyse.fortschritt}
              label={`Fortschritt des Voll-Laufs von ${analyse.dateiname}`}
            />
          ) : null}
        </div>
        <div className="flex items-center gap-s2">
          {/* Einstieg in die Detailseite (Story 8.4), tastaturfokussierbar als
              Link statt Button. Ein Ziel, zwei Beschriftungen: während des
              Laufs gibt es dort noch keine Ergebnisse, aber das Video-Panel
              (Story 8.11). In den übrigen Zuständen bleibt der Link weg. */}
          {analyse.zustand === "tracking_fertig" || trackingLaeuft ? (
            <Link
              href={`/video-analyse/${analyse.analyse_id}`}
              className={buttonVariants({ size: "sm", variant: "outline" })}
            >
              {trackingLaeuft ? "Video ansehen" : "Ergebnisse öffnen"}
            </Link>
          ) : null}
          {analyse.zustand === "preflight_warnung" ? (
            <Button
              size="sm"
              variant="outline"
              disabled={aktionLaeuft}
              onClick={() => onBestaetigen(analyse.analyse_id)}
            >
              Trotzdem fortfahren
            </Button>
          ) : null}
          {analyse.zustand === "preflight_fehlgeschlagen" ? (
            <Button
              size="sm"
              variant="outline"
              disabled={aktionLaeuft}
              onClick={() => onNeustart(analyse.analyse_id)}
            >
              Neu starten
            </Button>
          ) : null}
          {startbar || neuStartbar ? (
            <Button
              size="sm"
              disabled={aktionLaeuft}
              onClick={() => onVollLauf(analyse.analyse_id)}
            >
              {neuStartbar ? "Voll-Lauf neu starten" : "Voll-Lauf starten"}
            </Button>
          ) : null}
          {trackingLaeuft ? (
            <Button
              size="sm"
              variant="outline"
              disabled={aktionLaeuft}
              onClick={() => onVollLaufAbbruch(analyse)}
            >
              Abbrechen
            </Button>
          ) : null}
          <Button
            size="sm"
            variant="outline"
            disabled={aktionLaeuft}
            onClick={() => onLoeschen(analyse)}
          >
            {laeuft ? "Abbrechen und löschen" : "Löschen"}
          </Button>
        </div>
      </div>
      {analyse.grund ? (
        <p className="mt-s2 text-meta text-r-bad-text">{analyse.grund}</p>
      ) : null}
      <BefundZeilen analyse={analyse} />
    </li>
  );
}

function UploadPanel({
  parameter,
  onDatei,
  laeuft,
  fehler,
}: {
  parameter: VisionParameters | null;
  onDatei: (datei: File) => void;
  laeuft: boolean;
  fehler: string | null;
}) {
  const eingabe = useRef<HTMLInputElement>(null);
  const formate = parameter?.upload.formate.map((f) => f.toUpperCase()).join(" oder ");
  const grenzen = parameter
    ? `${formate} · max. ${parameter.upload.max_groesse_gb.toLocaleString("de-DE")} GB · max. ${parameter.upload.max_laenge_minuten.toLocaleString("de-DE")} Min`
    : "Grenzen werden geladen";
  const akzeptiert = parameter?.upload.formate.map((f) => `.${f}`).join(",");

  return (
    <section className="rounded-lg border border-hairline">
      <header className="flex items-center gap-s3 border-b border-hairline px-pad-panel py-s3">
        <h2 className="text-heading-panel">Video hochladen</h2>
        <span className="rounded-xs border border-hairline-strong px-s2 num text-label-micro uppercase text-exp-text">
          Experimentell
        </span>
      </header>
      <div className="px-pad-panel py-s4">
        <div className="flex flex-col items-center gap-s3 rounded-[7px] border border-dashed border-hairline-strong bg-surface-1 px-pad-panel py-s6 text-center">
          <p className="text-body">Videodatei auswählen</p>
          <p className="num text-meta text-text-muted">{grenzen}</p>
          {/* Echtes input[type=file] mit sichtbarem Label: tastaturbedienbar,
              Drag-and-drop wäre nur eine Zugabe, nie der einzige Weg (UX-DR16). */}
          <label className="sr-only" htmlFor="video-datei">
            Videodatei für die Analyse
          </label>
          <input
            ref={eingabe}
            id="video-datei"
            type="file"
            accept={akzeptiert}
            disabled={laeuft}
            className="text-meta file:mr-s3 file:rounded-md file:border file:border-hairline-strong file:bg-surface-1 file:px-s3 file:py-s1 file:text-meta"
            onChange={(event) => {
              const datei = event.target.files?.[0];
              if (datei) {
                onDatei(datei);
              }
              event.target.value = "";
            }}
          />
          {laeuft ? (
            <p className="text-meta text-text-secondary">Video wird hochgeladen …</p>
          ) : null}
        </div>

        <h3 className="mt-s5 text-meta text-text-secondary">Aufnahme-Anforderungen</h3>
        <ul className="mt-s2 space-y-s1 text-meta text-text-muted">
          <li>Erhöhte, feste Kamera an der Mittellinie</li>
          <li>Weitwinkel: das gesamte Spielfeld im Bild (Vollfeld)</li>
          <li>Eine durchgehende Aufnahme ohne Schnitte</li>
        </ul>
        <p className="mt-s4 text-meta text-text-muted">
          Format-, Größen- und Längen-Verstöße blockieren den Upload mit
          verständlicher Meldung. Ein erkennbar ungeeignetes Video erzeugt eine
          Warnung mit Fortfahren-Option, nie einen stillen Fehllauf.
        </p>
        {fehler ? <p className="mt-s3 text-meta text-r-bad-text">{fehler}</p> : null}
      </div>
    </section>
  );
}

export function VideoAnalysen() {
  const queryClient = useQueryClient();
  const query = useVisionAnalysen();
  const [aktionsFehler, setAktionsFehler] = useState<string | null>(null);
  const [uploadFehler, setUploadFehler] = useState<string | null>(null);
  const [loeschKandidat, setLoeschKandidat] = useState<VisionAnalyseData | null>(null);
  const [abbruchKandidat, setAbbruchKandidat] = useState<VisionAnalyseData | null>(
    null
  );
  const [ansage, setAnsage] = useState<{ text: string; nr: number } | null>(null);
  const ansageNr = useRef(0);

  function announce(text: string) {
    ansageNr.current += 1;
    setAnsage({ text, nr: ansageNr.current });
  }

  // Zustands- UND Phasenwechsel ansagen (T-7.4, Muster daten/refresh.tsx):
  // der Befund kommt über den Polling-Refetch herein, nicht über eine
  // Mutation. Ohne diesen Effekt bliebe genau der Moment still, den AC-4
  // beschreibt — "wenn das Check-Ergebnis in der App ankommt".
  //
  // Die Phase gehört in den Dedupe-Schlüssel, sonst bleiben die sieben
  // Phasenwechsel innerhalb von tracking_laeuft stumm (AC-2, UX-DR16). Der
  // Fortschrittswert gehört ausdrücklich NICHT hinein: er ändert sich nach
  // jedem Frame-Batch, der Screenreader redete sonst durchgehend.
  const angesagteRef = useRef<Map<string, string>>(new Map());
  const erstsichtungRef = useRef(true);
  const analysenFuerAnsage = query.data?.data.analysen;
  useEffect(() => {
    if (!analysenFuerAnsage) {
      return;
    }
    const gesehen = angesagteRef.current;
    const erstsichtung = erstsichtungRef.current;
    erstsichtungRef.current = false;
    for (const analyse of analysenFuerAnsage) {
      const schluessel = `${analyse.zustand}|${analyse.phase ?? ""}`;
      const vorher = gesehen.get(analyse.analyse_id);
      gesehen.set(analyse.analyse_id, schluessel);
      // Beim Seitenaufbau nur merken, nicht vorlesen: sonst ratterte die
      // Region beim Öffnen jede Bestandszeile herunter.
      if (erstsichtung || vorher === undefined || vorher === schluessel) {
        continue;
      }
      // Nur die Phase gewechselt: die kurze Ansage. Der Zustand steht schon
      // aus der vorigen Ansage im Ohr, ihn zu wiederholen wäre Lärm.
      const phase = phaseLabel(analyse.phase);
      if (vorher.split("|")[0] === analyse.zustand) {
        if (phase) {
          announce(`${analyse.dateiname}: Phase ${phase}.`);
        }
        continue;
      }
      const kern = `${analyse.dateiname}: ${ZUSTAND_LABELS[analyse.zustand]}`;
      announce(analyse.grund ? `${kern}. ${analyse.grund}` : `${kern}.`);
    }
    for (const id of [...gesehen.keys()]) {
      if (!analysenFuerAnsage.some((a) => a.analyse_id === id)) {
        gesehen.delete(id);
      }
    }
  }, [analysenFuerAnsage]);

  function invalidate() {
    void queryClient.invalidateQueries({ queryKey: VISION_QUERY_KEY });
  }

  const uploadMutation = useMutation({
    mutationFn: uploadVideo,
    onMutate: () => {
      setUploadFehler(null);
      setAktionsFehler(null);
    },
    onSuccess: (antwort) => {
      invalidate();
      announce(
        `Video ${antwort.data.dateiname} hochgeladen, der Eignungs-Check läuft.`
      );
    },
    onError: (error) => {
      const text = fehlerText(error);
      setUploadFehler(text);
      announce(`Upload nicht möglich: ${text}`);
    },
  });

  const confirmMutation = useMutation({
    mutationFn: confirmAnalyse,
    onMutate: () => setAktionsFehler(null),
    onSuccess: () => {
      invalidate();
      announce("Warnung bestätigt, der Voll-Lauf bleibt manuell zu starten.");
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Bestätigen nicht möglich: ${text}`);
    },
  });

  const restartMutation = useMutation({
    mutationFn: restartPreflight,
    onMutate: () => setAktionsFehler(null),
    onSuccess: () => {
      invalidate();
      announce("Eignungs-Check neu gestartet.");
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Neustart nicht möglich: ${text}`);
    },
  });

  // Ohne Kandidat-Argument: die API nimmt den Gate-Entscheid aus
  // configs/domain.yaml. Steht der noch aus, kommt ein 409 mit deutschem
  // Grund zurück, der hier als normaler Aktionsfehler erscheint.
  const trackingMutation = useMutation({
    mutationFn: (analyseId: string) => startTracking(analyseId),
    onMutate: () => setAktionsFehler(null),
    onSuccess: () => {
      invalidate();
      announce("Voll-Lauf gestartet.");
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Voll-Lauf nicht gestartet: ${text}`);
    },
  });

  const trackingCancelMutation = useMutation({
    mutationFn: cancelTracking,
    onMutate: () => setAktionsFehler(null),
    onSuccess: () => {
      invalidate();
      setAbbruchKandidat(null);
      announce(
        "Abbruch angefordert: der Lauf endet am nächsten Haltepunkt. Video und Eignungs-Befund bleiben erhalten."
      );
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Abbruch nicht möglich: ${text}`);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteAnalyse,
    onMutate: () => setAktionsFehler(null),
    onSuccess: () => {
      invalidate();
      setLoeschKandidat(null);
      announce("Analyse gelöscht.");
    },
    onError: (error) => {
      const text = fehlerText(error);
      setAktionsFehler(text);
      announce(`Löschen nicht möglich: ${text}`);
    },
  });

  const aktionLaeuft =
    confirmMutation.isPending ||
    restartMutation.isPending ||
    trackingMutation.isPending ||
    trackingCancelMutation.isPending ||
    deleteMutation.isPending;
  const analysen = query.data?.data.analysen ?? [];
  const parameterRoh = query.data?.meta.parameters ?? null;
  // meta.parameters ist eine Union (Coverage oder Vision): nur die
  // Vision-Variante trägt den upload-Block.
  const parameter =
    parameterRoh && "upload" in parameterRoh ? (parameterRoh as VisionParameters) : null;

  return (
    <div className="mt-s6">
      {/* Dauerhaft gemountete Live-Region: nur so wird zuverlässig angesagt. */}
      <p role="status" aria-live="polite" className="text-meta text-text-secondary">
        {ansage ? (
          <>
            {ansage.text}
            <span className="sr-only"> ({ansage.nr})</span>
          </>
        ) : null}
      </p>

      <div className="mt-s3 grid gap-s5 lg:grid-cols-2">
        <section className="rounded-lg border border-hairline">
          <header className="flex items-center gap-s3 border-b border-hairline px-pad-panel py-s3">
            <h2 className="text-heading-panel">Bisherige Analysen</h2>
            <span className="num text-meta text-text-muted">
              {analysen.length === 1 ? "1 Lauf" : `${analysen.length} Läufe`}
            </span>
          </header>
          {query.isPending ? (
            <AnalysenSkeleton />
          ) : query.isError && analysen.length === 0 ? (
            <div className="px-pad-panel py-s5">
              <p className="text-meta text-r-bad-text">{fehlerText(query.error)}</p>
              <Button
                className="mt-s2"
                size="sm"
                variant="outline"
                onClick={() => void query.refetch()}
              >
                Erneut laden
              </Button>
            </div>
          ) : analysen.length === 0 ? (
            <div className="px-pad-panel py-s4">
              <EmptyState
                title="Noch keine Analysen"
                description="Hier erscheinen die hochgeladenen Videos mit dem Ergebnis ihres Eignungs-Checks. Der erste Schritt ist der Upload rechts."
                hint="Video hochladen"
              />
            </div>
          ) : (
            <>
              {/* Ein fehlgeschlagener Poll darf die Liste nicht löschen
                  (Muster daten/refresh.tsx): die Daten bleiben stehen, der
                  Fehler kommt als Banner darüber. */}
              {query.isError ? (
                <div className="border-b border-hairline px-pad-panel py-s3">
                  <p className="text-meta text-r-bad-text">{fehlerText(query.error)}</p>
                  <Button
                    className="mt-s2"
                    size="sm"
                    variant="outline"
                    onClick={() => void query.refetch()}
                  >
                    Erneut laden
                  </Button>
                </div>
              ) : null}
              <ul>
                {analysen.map((analyse) => (
                  <AnalyseZeile
                    key={analyse.analyse_id}
                    analyse={analyse}
                    aktionLaeuft={aktionLaeuft}
                    onBestaetigen={(id) => confirmMutation.mutate(id)}
                    onNeustart={(id) => restartMutation.mutate(id)}
                    onVollLauf={(id) => trackingMutation.mutate(id)}
                    onVollLaufAbbruch={setAbbruchKandidat}
                    onLoeschen={setLoeschKandidat}
                  />
                ))}
              </ul>
            </>
          )}
          {aktionsFehler ? (
            <p className="px-pad-panel pb-s3 text-meta text-r-bad-text">{aktionsFehler}</p>
          ) : null}
        </section>

        <UploadPanel
          parameter={parameter}
          laeuft={uploadMutation.isPending}
          fehler={uploadFehler}
          onDatei={(datei) => uploadMutation.mutate(datei)}
        />
      </div>

      {/* Eigener Dialog statt des Lösch-Dialogs: der Abbruch eines Voll-Laufs
          löscht ausdrücklich NICHTS. Der Unterschied zum Preflight-Abbruch,
          der Analyse und Video mitnimmt, muss im Text stehen — sonst klickt
          niemand auf "Abbrechen", der sein Video behalten will. */}
      <Dialog
        open={abbruchKandidat !== null}
        onOpenChange={(offen) => {
          if (!offen) {
            setAbbruchKandidat(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Voll-Lauf abbrechen?</DialogTitle>
            <DialogDescription>
              {`Der Voll-Lauf von "${abbruchKandidat?.dateiname}" endet am nächsten Haltepunkt. Es wird nichts gelöscht: die Analyse, das hochgeladene Video und der Eignungs-Befund bleiben erhalten, der Lauf lässt sich danach neu starten. Nur die Zwischenergebnisse des abgebrochenen Laufs werden verworfen.`}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setAbbruchKandidat(null)}
              disabled={trackingCancelMutation.isPending}
            >
              Weiterlaufen lassen
            </Button>
            <Button
              size="sm"
              disabled={trackingCancelMutation.isPending}
              onClick={() => {
                if (abbruchKandidat) {
                  trackingCancelMutation.mutate(abbruchKandidat.analyse_id);
                }
              }}
            >
              {trackingCancelMutation.isPending
                ? "Wird abgebrochen …"
                : "Voll-Lauf abbrechen"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={loeschKandidat !== null}
        onOpenChange={(offen) => {
          if (!offen) {
            setLoeschKandidat(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Analyse löschen?</DialogTitle>
            <DialogDescription>
              {loeschKandidat?.zustand === "preflight_laeuft"
                ? `Der laufende Eignungs-Check von "${loeschKandidat?.dateiname}" wird abgebrochen, danach werden die Analyse und das hochgeladene Video gelöscht. Das lässt sich nicht rückgängig machen.`
                : loeschKandidat?.zustand === "tracking_laeuft"
                  ? `Der laufende Voll-Lauf von "${loeschKandidat?.dateiname}" wird abgebrochen, danach werden die Analyse und das hochgeladene Video gelöscht. Das lässt sich nicht rückgängig machen.`
                  : `Die Analyse "${loeschKandidat?.dateiname}" und das hochgeladene Video werden gelöscht. Das lässt sich nicht rückgängig machen.`}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setLoeschKandidat(null)}
              disabled={deleteMutation.isPending}
            >
              Abbrechen
            </Button>
            <Button
              size="sm"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (loeschKandidat) {
                  deleteMutation.mutate(loeschKandidat.analyse_id);
                }
              }}
            >
              {deleteMutation.isPending ? "Wird gelöscht …" : "Löschen"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
