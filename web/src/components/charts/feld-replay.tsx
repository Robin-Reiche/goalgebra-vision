"use client";

import { useId } from "react";

import { cn } from "@/lib/utils";

import { TeamLegende } from "./chart-basis";
import { PitchFlaeche, pitchLeftProzent, pitchTopProzent } from "./pitch";

/*
 * FeldReplay (Story 8.4, seit Story 8.13 in Videozeit): 2D-Feld-Replay über
 * der Spielfeld-Fläche. Die Gruppierung der persistierten Positionen nach
 * Frame ist reine Darstellung (Design Note 8.4), keine Metrik-Berechnung.
 * Marker werden über die Meter->Prozent-Projektion der Pitch-Schicht gesetzt
 * (keine Koordinaten-Umrechnung im Feature-Code).
 *
 * Der Zeitzeiger kommt von außen: der Transport ist der Video-Player, der
 * seinerseits tastaturbedienbar ist. Ein eigener Zeitgeber daneben wäre eine
 * zweite Zeitachse für denselben Moment.
 *
 * Zwei unabhängige Kanäle: das Team über Form plus Farbe (gefüllt, offen,
 * gestrichelt), der Messstatus über die Deckkraft. Keiner der beiden
 * überschreibt den anderen, und beide bleiben ohne Farbwahrnehmung lesbar
 * (UX-DR13).
 */

export type ReplaySpielerMarker = {
  x: number;
  y: number;
  kanal: "a" | "b" | null;
  ueberbrueckt: boolean;
};
export type ReplayFrame = {
  zeitS: number | null;
  spieler: ReplaySpielerMarker[];
  ball: { x: number; y: number } | null;
};
export type ReplayTeams = { a: string; b: string };

/** Minimal-Form einer Positions-Zeile (strukturell kompatibel zu
 * VisionFensterPosition). */
export type ReplayPosition = {
  frame: number;
  zeit_s: number | null;
  klasse: string;
  team: string | null;
  x_m: number | null;
  y_m: number | null;
  ueberbrueckt: boolean;
};

/**
 * Gruppiert die Positionen eines Fensters nach Frame und bildet die Team-Ids
 * auf die zwei Encoding-Kanäle ab. Rückgabe ist ein Frame-Index: der Aufrufer
 * schlägt genau den Frame nach, den der Player gerade zeigt. Ball-lose Frames
 * tragen ``ball: null`` — der Ball wird dort ausgeblendet, nicht eingefroren
 * (AR-11).
 */
export function gruppiereFrames(
  positionen: ReplayPosition[],
  teamA: string | null,
  teamB: string | null
): Map<number, ReplayFrame> {
  const jeFrame = new Map<number, ReplayFrame>();
  for (const p of positionen) {
    let frame = jeFrame.get(p.frame);
    if (!frame) {
      frame = { zeitS: p.zeit_s, spieler: [], ball: null };
      jeFrame.set(p.frame, frame);
    }
    if (frame.zeitS === null && p.zeit_s !== null) {
      frame.zeitS = p.zeit_s;
    }
    if (p.x_m === null || p.y_m === null) {
      continue;
    }
    if (p.klasse === "ball") {
      if (frame.ball === null) {
        frame.ball = { x: p.x_m, y: p.y_m };
      }
    } else {
      frame.spieler.push({
        x: p.x_m,
        y: p.y_m,
        // null-Team explizit neutral: sonst kollidiert p.team===null mit einem
        // null-teamA (kein Team erkannt) und färbte alle Marker als Team A.
        kanal: p.team === null ? null : p.team === teamA ? "a" : p.team === teamB ? "b" : null,
        ueberbrueckt: p.ueberbrueckt,
      });
    }
  }
  return jeFrame;
}

function zeitText(zeitS: number | null): string {
  if (zeitS === null) {
    return "–";
  }
  const min = Math.floor(zeitS / 60);
  const sek = Math.floor(zeitS % 60);
  return `${min}:${sek.toString().padStart(2, "0")}`;
}

function Marker({ x, y, className }: { x: number; y: number; className: string }) {
  return (
    <span
      aria-hidden
      className={cn("absolute -translate-x-1/2 -translate-y-1/2 rounded-full", className)}
      style={{ left: `${pitchLeftProzent(x)}%`, top: `${pitchTopProzent(y)}%` }}
    />
  );
}

// Ein Frame ohne Zeile ist ein leeres Feld, kein eingefrorenes Bild. Konstante
// statt Literal je Render, damit der Vergleich im Baum stabil bleibt.
const LEERER_FRAME: ReplayFrame = { zeitS: null, spieler: [], ball: null };

/**
 * ``frame`` ist der Frame-Zeiger des Players (negativ heißt: vor dem ersten
 * Bild des Laufs), ``frames`` das gerade geladene Fenster. ``hatBall`` kommt
 * lauf-weit aus der Ball-Absenz und nicht aus dem Fenster: über einem Fenster
 * kippte diese Aussage sonst von Fenster zu Fenster. ``laedt``, ``ohneFenster``
 * und ``ohnePlayer`` trennen den laufenden Abruf, das ausgefallene Fenster und
 * den fehlenden Zeitgeber von einem gemessenen Nullwert (AR-11): eine Null, die
 * nie gemessen wurde, darf nicht als Ergebnis durchgehen.
 */
export function FeldReplay({
  frame,
  frames,
  teams,
  hatBall,
  laedt = false,
  ohneFenster = false,
  ohnePlayer = false,
}: {
  frame: number;
  frames: Map<number, ReplayFrame>;
  /** `null`, wenn für diesen Lauf keine Team-Zuordnung vorliegt: dann steht
   * jede Markierung im neutralen Kanal, und eine Legende, die trotzdem zwei
   * Teams benennt, wäre ein Schlüssel für eine Zuordnung, die es nicht gibt. */
  teams: ReplayTeams | null;
  hatBall: boolean;
  laedt?: boolean;
  ohneFenster?: boolean;
  /** Kein Player am gehobenen Element (Video nicht abspielbar oder ausgehängt).
   * Der Frame-Zeiger behält dann seinen letzten Wert, und die Ansicht zeigte
   * dessen Markierungen als aktuellen Moment weiter. */
  ohnePlayer?: boolean;
}) {
  const labelId = useId();

  // Vor dem Versatz der Präsentations-Zeitachse liegt kein Bild des Laufs. Dort
  // die Positionen von Frame 0 zu zeigen behauptete eine Messung für ein Bild,
  // das der Job nie gesehen hat.
  const vorLauf = frame < 0;
  const ohneZahlen = vorLauf || laedt || ohneFenster || ohnePlayer;
  // Ein Frame, für den das gelieferte Fenster keine Zeile trägt, ist keine
  // gemessene Null: hinter dem letzten verarbeiteten Frame hat der Job nie
  // hingesehen, und ob er hingesehen und nichts gefunden hat, sagt die Antwort
  // nicht (AR-11). Die Statuszeile zählt deshalb nicht, statt eine Null zu
  // behaupten.
  const ohneZeile = !ohneZahlen && !frames.has(frame);
  const aktuell =
    ohneZahlen || ohneZeile ? LEERER_FRAME : (frames.get(frame) ?? LEERER_FRAME);
  const gemessen = aktuell.spieler.filter((s) => !s.ueberbrueckt).length;
  const ueberbrueckt = aktuell.spieler.length - gemessen;
  // Die Zahlen gelten für genau diesen Frame, nie über den Lauf aufsummiert, und
  // sie zählen Markierungen und keine Spieler: ob zwei Marker verschiedene
  // richtige Personen sind, ist ohne Ground Truth nicht belegbar.
  const statusText = laedt
    ? "Positionen werden geladen …"
    : ohnePlayer
      ? "Ohne abspielbares Video folgt die Ansicht keinem Moment des Laufs."
      : vorLauf
        ? "Vor dem ersten Bild des Laufs: keine Markierungen."
        : ohneFenster
          ? // Ein ausgefallenes Fenster ist keine gemessene Null. Der Grund dafür
            // steht als Text des Backends daneben, hier fehlt nur die Zählung.
            `Frame ${frame}: für diesen Moment liegen keine Positionen vor.`
          : ohneZeile
            ? `Frame ${frame}: der Lauf trägt für diesen Frame keine Position.`
            : `Frame ${frame}, Spielzeit ${zeitText(aktuell.zeitS)}: ${gemessen} gemessene und ` +
              `${ueberbrueckt} überbrückte Markierungen.`;

  return (
    <figure aria-labelledby={labelId} className="m-0 flex flex-col gap-s4">
      <figcaption id={labelId} className="sr-only">
        {hatBall
          ? "2D-Feld-Replay der Spieler- und Ball-Positionen."
          : "2D-Feld-Replay der Spielerpositionen."}{" "}
        Die Ansicht folgt dem Video-Player und hat keine eigene
        Transportsteuerung. {statusText}
      </figcaption>

      {teams ? (
        <TeamLegende heimName={teams.a} auswaertsName={teams.b} />
      ) : (
        <p className="text-meta text-text-secondary">
          Für diesen Lauf liegt keine Team-Zuordnung vor. Alle Markierungen
          stehen deshalb im neutralen Kanal.
        </p>
      )}

      <PitchFlaeche>
        {aktuell.spieler.map((s, index) => (
          <Marker
            key={`s-${index}`}
            x={s.x}
            y={s.y}
            className={cn(
              s.kanal === "a"
                ? "size-4 bg-accent"
                : s.kanal === "b"
                  ? "size-4 border-[1.5px] border-text-primary bg-surface-2"
                  : "size-4 border-[1.5px] border-dashed border-text-muted bg-surface-2",
              // Messstatus als eigener Kanal: die Deckkraft lässt Form und Farbe
              // des Team-Kanals unberührt und bleibt in Graustufen lesbar.
              s.ueberbrueckt && "opacity-50"
            )}
          />
        ))}
        {/* Ball nur, wenn im Frame erkannt: sonst ausgeblendet, nie eingefroren.
            Er wird nie überbrückt (die begründende Messung schließt ihn aus). */}
        {aktuell.ball ? (
          <Marker
            x={aktuell.ball.x}
            y={aktuell.ball.y}
            className="size-2.5 bg-text-primary ring-2 ring-surface-1"
          />
        ) : null}
      </PitchFlaeche>

      {/* Keine aria-live-Region: der Text ändert sich bis zu 25 mal je Sekunde
          und würde als Ansage nur lärmen. */}
      <p className="num text-meta text-text-muted">{statusText}</p>
      <p className="text-meta text-text-secondary">
        Eine überbrückte Markierung hält die letzte bekannte Position und belegt
        in diesem Frame keine Messung. Sie ist an der schwächeren Deckkraft
        erkennbar.
      </p>
    </figure>
  );
}
