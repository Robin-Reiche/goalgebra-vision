"use client";

import { useEffect, useState } from "react";

import { formatWert } from "./chart-basis";

/*
 * VideoOverlay (Story 8.12): die Track-Boxen eines Frames als SVG über dem
 * Player aus Story 8.11. Die Boxen stehen in Quellpixeln des Videos, die
 * viewBox bildet sie auf die Anzeigegröße ab — kein eigenes Skalierungs-,
 * DPR- und Resize-Werk wie im Canvas der Heatmap.
 *
 * Zwei getrennte Kanäle, damit Farbe nie alleiniger Träger ist (UX-DR13):
 * das Team über Strichfarbe plus Form des Fußpunkt-Markers, der Messstatus
 * (gemessen gegen überbrückt) über Strichstärke plus Strichmuster der Box.
 * Beide Achsen bleiben dadurch unabhängig lesbar.
 *
 * aria-hidden im Muster der Replay-Marker: neunzehn Boxen je Frame wären
 * neunzehn Fokusziele, die sich fünfundzwanzig Mal je Sekunde ändern. Die
 * zugängliche Information trägt die Statusleiste als Text.
 */

/** Minimal-Form einer Box (strukturell kompatibel zu VisionOverlayBox). */
export type OverlayBox = {
  track_id: number;
  klasse: string;
  team: string | null;
  bbox_x: number;
  bbox_y: number;
  bbox_w: number;
  bbox_h: number;
  konfidenz: number | null;
  ueberbrueckt: boolean;
};

/**
 * Frame-Zeiger auf die laufende Wiedergabe: rechnet die Medienzeit des gerade
 * gezeigten Bildes in die Frame-Nummer des Laufs um.
 *
 * ``requestVideoFrameCallback`` meldet genau das Bild, das der Compositor
 * zeigt, samt seiner ``mediaTime`` — das ist die Zahl, die zu diesem Bild
 * gehört, und nicht die ``currentTime``, die zwischen zwei Bildern
 * weiterläuft. Fehlt die API im Browser, trägt der Rückfall über
 * ``requestAnimationFrame`` plus ``currentTime``.
 *
 * ``startTimeS`` ist der Versatz der Präsentations-Zeitachse: der Job liest
 * das erste Mediensample als Frame 0, der Browser zeigt es bei ``start_time``.
 * Ohne fps ist keine Umrechnung möglich, dann steht der Zeiger still.
 *
 * Der Rückgabewert wird bewusst NICHT bei 0 gekappt: vor ``start_time`` liegt
 * kein Bild des Laufs, und die Boxen von Frame 0 dort zu zeigen behauptete eine
 * Messung für ein Bild, das der Job nie gesehen hat. Ein negativer Wert heißt
 * "vor dem ersten Bild", der Aufrufer zeichnet dann nichts.
 */
export function useVideoFrame(
  video: HTMLVideoElement | null,
  fps: number | null,
  startTimeS: number | null
): number {
  const [frame, setFrame] = useState(0);

  useEffect(() => {
    if (video === null || fps === null || fps <= 0) {
      return;
    }
    const versatz = startTimeS ?? 0;
    const setze = (medienzeit: number) =>
      setFrame(Math.round((medienzeit - versatz) * fps));
    let laeuft = true;
    let zeiger = 0;

    if (typeof video.requestVideoFrameCallback === "function") {
      const naechstesBild = (
        _zeit: DOMHighResTimeStamp,
        metadaten: VideoFrameCallbackMetadata
      ) => {
        setze(metadaten.mediaTime);
        if (laeuft) {
          zeiger = video.requestVideoFrameCallback(naechstesBild);
        }
      };
      zeiger = video.requestVideoFrameCallback(naechstesBild);
      return () => {
        laeuft = false;
        video.cancelVideoFrameCallback(zeiger);
      };
    }

    // Nur bei geänderter Medienzeit neu setzen: sonst rendert der Rückfall die
    // Komponente auch bei pausiertem Video sechzig Mal je Sekunde neu. Das
    // deckt zugleich das Springen in der Zeitachse bei Pause ab.
    let letzte = Number.NaN;
    const takt = () => {
      if (video.currentTime !== letzte) {
        letzte = video.currentTime;
        setze(letzte);
      }
      if (laeuft) {
        zeiger = requestAnimationFrame(takt);
      }
    };
    zeiger = requestAnimationFrame(takt);
    return () => {
      laeuft = false;
      cancelAnimationFrame(zeiger);
    };
  }, [video, fps, startTimeS]);

  return frame;
}

/** Strichfarbe je Team, dieselben Kanäle wie die Replay-Marker: Team A im
 * Akzent, Team B in text-primary, ohne Team in text-muted. Nie Vereinsfarben
 * und nie als alleiniger Träger (UX-DR13). */
function strichFarbe(team: string | null): string {
  return team === "a"
    ? "var(--color-accent)"
    : team === "b"
      ? "var(--color-text-primary)"
      : "var(--color-text-muted)";
}

/** Tooltip-Text bei Zeigerkontakt: Fragmentnummer und Konfidenz, sonst nichts
 * (AR-5). Eine überbrückte Box nennt keine Konfidenz — die Messung hat in
 * diesem Frame nicht stattgefunden (AR-11). */
function boxTitel(box: OverlayBox): string {
  const name = box.klasse === "ball" ? "Ball" : `Fragment ${box.track_id}`;
  return box.ueberbrueckt
    ? `${name}, überbrückt, in diesem Frame nicht gemessen`
    : `${name}, Konfidenz ${formatWert(box.konfidenz, undefined, 2)}`;
}

/** Fußpunkt-Marker, der zweite Team-Kanal neben der Strichfarbe: Team A
 * gefüllt, Team B offen, ohne Team offen mit gestricheltem Rand (Muster der
 * Replay-Marker). Das Strichmuster der Box bleibt davon unberührt, es trägt
 * allein den Messstatus. */
function Fusspunkt({
  x,
  y,
  radius,
  team,
}: {
  x: number;
  y: number;
  radius: number;
  team: string | null;
}) {
  if (team === "a") {
    return <circle cx={x} cy={y} r={radius} fill={strichFarbe(team)} />;
  }
  return (
    <circle
      cx={x}
      cy={y}
      r={radius}
      fill="var(--color-surface-2)"
      stroke={strichFarbe(team)}
      strokeWidth={1.5}
      strokeDasharray={team === null ? "2 2" : undefined}
      vectorEffect="non-scaling-stroke"
    />
  );
}

export function VideoOverlay({
  breite,
  hoehe,
  boxen,
}: {
  breite: number;
  hoehe: number;
  boxen: OverlayBox[];
}) {
  // Der Fußpunkt-Marker skaliert mit der Quelle: als feste Zahl in Quellpixeln
  // wäre er auf einem 4K-Panorama ein Punkt und auf einem SD-Klipp ein Fleck.
  const markerRadius = hoehe / 90;
  return (
    <svg
      aria-hidden
      viewBox={`0 0 ${breite} ${hoehe}`}
      preserveAspectRatio="none"
      className="pointer-events-none absolute inset-0 size-full"
    >
      {boxen.map((box) => (
        <g key={box.track_id}>
          <rect
            x={box.bbox_x}
            y={box.bbox_y}
            width={box.bbox_w}
            height={box.bbox_h}
            fill="none"
            // Der Ball trägt eine eigene Strichfarbe und keinen Fußpunkt-Marker:
            // die zweikanalige Team-Kodierung gilt ihm nicht, und ohne diesen
            // Unterschied wäre er von einem Spieler ohne Team nicht zu
            // unterscheiden. Er erscheint nur bei belegter Ball-Güte.
            stroke={
              box.klasse === "ball"
                ? "var(--color-text-secondary)"
                : strichFarbe(box.team)
            }
            // Messstatus über zwei Kanäle: dünn und gestrichelt heißt
            // gehalten, kräftig und durchgezogen heißt in diesem Frame
            // gemessen.
            strokeWidth={box.ueberbrueckt ? 1 : 2}
            strokeDasharray={box.ueberbrueckt ? "4 3" : undefined}
            vectorEffect="non-scaling-stroke"
            // Der Container ist pointer-events-none, damit der Player unter
            // dem Overlay bedienbar bleibt. Die Box holt sich den Zeiger
            // zurück, sonst käme der title-Tooltip nie zustande; ohne Füllung
            // trifft der Zeiger nur den Strich und nicht die Fläche, die
            // Bedienung des Players bleibt damit frei.
            className="pointer-events-auto"
          >
            <title>{boxTitel(box)}</title>
          </rect>
          {box.klasse === "ball" ? null : (
            <Fusspunkt
              x={box.bbox_x + box.bbox_w / 2}
              y={box.bbox_y + box.bbox_h}
              radius={markerRadius}
              team={box.team}
            />
          )}
        </g>
      ))}
    </svg>
  );
}
