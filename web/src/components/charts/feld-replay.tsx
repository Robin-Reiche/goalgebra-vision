"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";

import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

import { TeamLegende } from "./chart-basis";
import { PitchFlaeche, pitchLeftProzent, pitchTopProzent } from "./pitch";

/*
 * FeldReplay (Story 8.4): 2D-Feld-Replay über der Spielfeld-Fläche. Die
 * Gruppierung der persistierten Positionen nach Frame ist reine Darstellung
 * (Design Note 8.4), keine Metrik-Berechnung. Marker werden über die
 * Meter->Prozent-Projektion der Pitch-Schicht gesetzt (keine Koordinaten-
 * Umrechnung im Feature-Code). Startet nie automatisch, ist voll
 * tastaturbedienbar (Leertaste Play/Pause, Pfeile Frame-Schritt).
 */

export type ReplaySpielerMarker = { x: number; y: number; kanal: "a" | "b" | null };
export type ReplayFrame = {
  zeitS: number | null;
  spieler: ReplaySpielerMarker[];
  ball: { x: number; y: number } | null;
};
export type ReplayTeams = { a: string; b: string };

/** Minimal-Form einer Positions-Zeile (strukturell kompatibel zu VisionPosition). */
export type ReplayPosition = {
  frame: number;
  zeit_s: number | null;
  klasse: string;
  team: string | null;
  x_m: number | null;
  y_m: number | null;
};

/**
 * Gruppiert die persistierten Positionen nach Frame und bildet die Team-Ids
 * auf die zwei Encoding-Kanäle ab. Ball-lose Frames tragen ``ball: null`` —
 * der Ball wird dort ausgeblendet, nicht eingefroren (AR-11).
 */
export function gruppiereFrames(
  positionen: ReplayPosition[],
  teamA: string | null,
  teamB: string | null
): ReplayFrame[] {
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
      });
    }
  }
  return [...jeFrame.entries()].sort((a, b) => a[0] - b[0]).map(([, f]) => f);
}

// Basis-Bildrate der Wiedergabe. ponytail: konstante Rate statt Wall-Clock über
// die zeit_s-Deltas — die Frames sind gleichmäßig unterabgetastet (fester
// frame_schritt), damit reicht eine konstante Rate; auf Wall-Clock-Takt
// umstellen, falls Material mit variablem Schritt dazukommt.
const BASIS_FPS = 8;
const TEMPO_STUFEN = [1, 2, 4] as const;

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

export function FeldReplay({ frames, teams }: { frames: ReplayFrame[]; teams: ReplayTeams }) {
  const [frameIndex, setFrameIndex] = useState(0);
  const [spielt, setSpielt] = useState(false);
  const [tempo, setTempo] = useState<number>(1);
  const indexRef = useRef(0);
  const labelId = useId();

  const maxIndex = Math.max(0, frames.length - 1);
  const abspielbar = frames.length > 1;

  function setzeFrame(i: number) {
    const geklemmt = Math.max(0, Math.min(maxIndex, i));
    indexRef.current = geklemmt;
    setFrameIndex(geklemmt);
  }

  // Play/Pause umschalten. Steht die Wiedergabe am Ende, startet Play wieder
  // von vorn — sonst wäre der Play-Knopf am letzten Frame eine tote Affordanz.
  function umschalten() {
    if (!abspielbar) {
      return;
    }
    if (!spielt && indexRef.current >= maxIndex) {
      setzeFrame(0);
    }
    setSpielt((s) => !s);
  }

  useEffect(() => {
    if (!spielt || !abspielbar) {
      return;
    }
    let raf = 0;
    let last = performance.now();
    let akku = 0;
    const tick = (now: number) => {
      akku += now - last;
      last = now;
      const schritt = 1000 / (BASIS_FPS * tempo);
      if (akku >= schritt) {
        const anzahl = Math.floor(akku / schritt);
        akku -= anzahl * schritt;
        const ziel = indexRef.current + anzahl;
        if (ziel >= maxIndex) {
          setzeFrame(maxIndex);
          setSpielt(false);
          return;
        }
        setzeFrame(ziel);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // maxIndex/tempo/spielt steuern den Lauf; setzeFrame ist stabil genug.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spielt, tempo, maxIndex, abspielbar]);

  const aktuell = frames[frameIndex] ?? { zeitS: null, spieler: [], ball: null };
  const statusText = `Frame ${frames.length === 0 ? 0 : frameIndex + 1} von ${frames.length}, Spielzeit ${zeitText(aktuell.zeitS)}`;
  // Ohne belegte Ball-Güte entfernt die API die Ball-Zeilen (Story 8.7). Dann
  // darf die Bildunterschrift keinen Ball ankündigen, den kein Frame zeigt.
  const hatBall = useMemo(() => frames.some((f) => f.ball !== null), [frames]);

  return (
    <figure aria-labelledby={labelId} className="m-0 flex flex-col gap-s4">
      <figcaption id={labelId} className="sr-only">
        {hatBall
          ? "2D-Feld-Replay der Spieler- und Ball-Positionen."
          : "2D-Feld-Replay der Spielerpositionen."}{" "}
        {statusText}. Bedienung
        über die Transportsteuerung, Leertaste startet und pausiert, Pfeiltasten
        springen Frame für Frame.
      </figcaption>

      <TeamLegende heimName={teams.a} auswaertsName={teams.b} />

      <div
        role="group"
        aria-label="2D-Feld-Replay"
        tabIndex={0}
        className="rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        onKeyDown={(event) => {
          if (event.key === " " || event.key === "Spacebar") {
            event.preventDefault();
            umschalten();
          } else if (event.key === "ArrowRight") {
            event.preventDefault();
            setSpielt(false);
            setzeFrame(indexRef.current + 1);
          } else if (event.key === "ArrowLeft") {
            event.preventDefault();
            setSpielt(false);
            setzeFrame(indexRef.current - 1);
          }
        }}
      >
        <PitchFlaeche>
          {aktuell.spieler.map((s, index) => (
            <Marker
              key={`s-${index}`}
              x={s.x}
              y={s.y}
              className={
                s.kanal === "a"
                  ? "size-4 bg-accent"
                  : s.kanal === "b"
                    ? "size-4 border-[1.5px] border-text-primary bg-surface-2"
                    : "size-4 border-[1.5px] border-dashed border-text-muted bg-surface-2"
              }
            />
          ))}
          {/* Ball nur, wenn im Frame erkannt: sonst ausgeblendet, nie eingefroren. */}
          {aktuell.ball ? (
            <Marker
              x={aktuell.ball.x}
              y={aktuell.ball.y}
              className="size-2.5 bg-text-primary ring-2 ring-surface-1"
            />
          ) : null}
        </PitchFlaeche>
      </div>

      <div className="flex flex-wrap items-center gap-s3">
        <Button
          size="sm"
          variant="outline"
          disabled={!abspielbar}
          aria-label={spielt ? "Pause" : "Abspielen"}
          onClick={umschalten}
        >
          {spielt ? (
            <Pause className="size-4" aria-hidden />
          ) : (
            <Play className="size-4" aria-hidden />
          )}
        </Button>

        <label className="flex flex-1 items-center gap-s2">
          <span className="sr-only">Zeitleiste, Frame wählen</span>
          <input
            type="range"
            min={0}
            max={maxIndex}
            value={frameIndex}
            disabled={!abspielbar}
            aria-valuetext={statusText}
            onChange={(event) => {
              setSpielt(false);
              setzeFrame(Number(event.target.value));
            }}
            className="w-full accent-accent"
          />
        </label>

        <div className="flex items-center gap-s1" role="group" aria-label="Geschwindigkeit">
          {TEMPO_STUFEN.map((stufe) => (
            <Button
              key={stufe}
              size="sm"
              variant={tempo === stufe ? "default" : "outline"}
              aria-pressed={tempo === stufe}
              onClick={() => setTempo(stufe)}
            >
              {stufe}×
            </Button>
          ))}
        </div>
      </div>

      <p className="num text-meta text-text-muted">{statusText}</p>
    </figure>
  );
}
