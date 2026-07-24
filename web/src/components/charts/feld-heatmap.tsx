"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import {
  ChartRahmen,
  type DatentabelleZeile,
} from "./chart-basis";
import { PITCH_BREITE_M, PITCH_LAENGE_M, PitchFlaeche } from "./pitch";

/*
 * FeldHeatmap (Story 8.4): Dichte-Heatmap der persistierten Positionen über
 * der Spielfeld-Fläche. Das Binning ist reine Visualisierung derselben
 * Rohpositionen (Design Note 8.4), keine Kennzahl-Berechnung. Canvas und die
 * Farb-Interpolation liegen ausschließlich hier in der Chart-Schicht — der
 * Feature-Code importiert nie d3 oder greift selbst auf ein Canvas zu.
 */

export type HeatPunkt = { x: number | null; y: number | null };

// Gitter-Auflösung: ~5 m Zellen. Grob genug für eine ruhige Fläche, fein
// genug für erkennbare Aufenthaltsschwerpunkte.
const SPALTEN = 21;
const ZEILEN = 14;
// Zellen ab diesem Anteil des Dichte-Maximums bilden die hot-Zone, deren
// Rand als 1px-Kontur gezogen wird.
const HOT_QUANTIL = 0.6;

type Rgba = [number, number, number, number];

function parseRgba(wert: string): Rgba {
  const treffer = wert.match(/rgba?\(([^)]+)\)/);
  if (!treffer) {
    return [0, 0, 0, 0];
  }
  const teile = treffer[1].split(",").map((t) => parseFloat(t.trim()));
  return [teile[0] ?? 0, teile[1] ?? 0, teile[2] ?? 0, teile[3] ?? 1];
}

function mische(a: Rgba, b: Rgba, f: number): Rgba {
  return [
    a[0] + (b[0] - a[0]) * f,
    a[1] + (b[1] - a[1]) * f,
    a[2] + (b[2] - a[2]) * f,
    a[3] + (b[3] - a[3]) * f,
  ];
}

/** Helligkeitsmonotone Farbe über die vier heat-Stops. */
function heatFarbe(dichte: number, stops: Rgba[]): Rgba {
  const t = Math.max(0, Math.min(1, dichte)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(t));
  return mische(stops[i], stops[i + 1], t - i);
}

function rgbaText([r, g, b, a]: Rgba): string {
  return `rgba(${r}, ${g}, ${b}, ${a})`;
}

/** Zählt die Punkte je Gitterzelle. y ist bottom-up (kanonischer Ursprung). */
function binne(punkte: HeatPunkt[]): { zellen: number[][]; max: number } {
  const zellen = Array.from({ length: ZEILEN }, () => new Array<number>(SPALTEN).fill(0));
  let max = 0;
  for (const p of punkte) {
    if (p.x === null || p.y === null) {
      continue;
    }
    const cx = Math.min(SPALTEN - 1, Math.max(0, Math.floor((p.x / PITCH_LAENGE_M) * SPALTEN)));
    const cy = Math.min(ZEILEN - 1, Math.max(0, Math.floor((p.y / PITCH_BREITE_M) * ZEILEN)));
    zellen[cy][cx] += 1;
    if (zellen[cy][cx] > max) {
      max = zellen[cy][cx];
    }
  }
  return { zellen, max };
}

/** sr-only-Datentabelle: Punktdichte je Feld-Drittel (Länge x Breite). */
function zonenTabelle(punkte: HeatPunkt[]): DatentabelleZeile[] {
  const laengsLabel = ["Erstes Drittel", "Mittleres Drittel", "Letztes Drittel"];
  const querLabel = ["unten", "Mitte", "oben"];
  const zonen = Array.from({ length: 3 }, () => new Array<number>(3).fill(0));
  let gesamt = 0;
  for (const p of punkte) {
    if (p.x === null || p.y === null) {
      continue;
    }
    const zx = Math.min(2, Math.max(0, Math.floor((p.x / PITCH_LAENGE_M) * 3)));
    const zy = Math.min(2, Math.max(0, Math.floor((p.y / PITCH_BREITE_M) * 3)));
    zonen[zy][zx] += 1;
    gesamt += 1;
  }
  const zeilen: DatentabelleZeile[] = [];
  for (let zy = 2; zy >= 0; zy -= 1) {
    for (let zx = 0; zx < 3; zx += 1) {
      const anzahl = zonen[zy][zx];
      zeilen.push([
        `${laengsLabel[zx]}, ${querLabel[zy]}`,
        anzahl,
        gesamt > 0 ? `${Math.round((anzahl / gesamt) * 100)} %` : "–",
      ]);
    }
  }
  return zeilen;
}

function zeichne(
  canvas: HTMLCanvasElement,
  punkte: HeatPunkt[],
  stops: Rgba[]
): void {
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const breite = Math.max(1, Math.round(rect.width));
  const hoehe = Math.max(1, Math.round(rect.height));
  canvas.width = breite * dpr;
  canvas.height = hoehe * dpr;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    return;
  }
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, breite, hoehe);

  const { zellen, max } = binne(punkte);
  if (max === 0) {
    return;
  }
  const zw = breite / SPALTEN;
  const zh = hoehe / ZEILEN;
  const hotSchwelle = max * HOT_QUANTIL;

  for (let cy = 0; cy < ZEILEN; cy += 1) {
    for (let cx = 0; cx < SPALTEN; cx += 1) {
      const anzahl = zellen[cy][cx];
      if (anzahl === 0) {
        continue;
      }
      // Canvas-Ursprung oben links, Pitch-Ursprung unten links: y spiegeln.
      const px = cx * zw;
      const py = (ZEILEN - 1 - cy) * zh;
      ctx.fillStyle = rgbaText(heatFarbe(anzahl / max, stops));
      ctx.fillRect(px, py, zw + 0.5, zh + 0.5);
    }
  }

  // 1px-Kontur der hot-Zone: Kanten zwischen hot- und nicht-hot-Zellen.
  ctx.strokeStyle = rgbaText([stops[stops.length - 1][0], stops[stops.length - 1][1], stops[stops.length - 1][2], 1]);
  ctx.lineWidth = 1;
  ctx.beginPath();
  const istHot = (cx: number, cy: number) =>
    cx >= 0 && cx < SPALTEN && cy >= 0 && cy < ZEILEN && zellen[cy][cx] >= hotSchwelle;
  for (let cy = 0; cy < ZEILEN; cy += 1) {
    for (let cx = 0; cx < SPALTEN; cx += 1) {
      if (!istHot(cx, cy)) {
        continue;
      }
      const px = cx * zw;
      const py = (ZEILEN - 1 - cy) * zh;
      if (!istHot(cx - 1, cy)) {
        ctx.moveTo(px, py);
        ctx.lineTo(px, py + zh);
      }
      if (!istHot(cx + 1, cy)) {
        ctx.moveTo(px + zw, py);
        ctx.lineTo(px + zw, py + zh);
      }
      // Nachbar oben in Meter-Koordinaten (cy+1) liegt im Canvas darüber.
      if (!istHot(cx, cy + 1)) {
        ctx.moveTo(px, py);
        ctx.lineTo(px + zw, py);
      }
      if (!istHot(cx, cy - 1)) {
        ctx.moveTo(px, py + zh);
        ctx.lineTo(px + zw, py + zh);
      }
    }
  }
  ctx.stroke();
}

/** Verlaufs-Legende über die vier heat-Tokens (wenig -> viel). */
function HeatLegende() {
  return (
    <div className="flex items-center gap-s3 text-meta text-text-muted">
      <span>wenig</span>
      <span
        aria-hidden
        className="h-[9px] w-32 rounded-[2px]"
        style={{
          background:
            "linear-gradient(to right, var(--color-heat-cold), var(--color-heat-cool), var(--color-heat-warm), var(--color-heat-hot))",
        }}
      />
      <span>viel</span>
    </div>
  );
}

export function FeldHeatmap({
  punkte,
  ariaLabel,
  legende,
  datenbasis = "Persistierte Positionen des Voll-Laufs",
  quelle = "Goalgebra Vision",
}: {
  punkte: HeatPunkt[];
  ariaLabel: string;
  /** Zusätzliche Legende (z. B. Track- oder Team-Bezeichnung). */
  legende?: ReactNode;
  datenbasis?: string;
  quelle?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stopRefs = useRef<(HTMLSpanElement | null)[]>([]);
  // Version-Zähler stößt Neuzeichnen nach Theme-Wechsel und Resize an, ohne die
  // Zeichenfunktion in die Render-Kette zu ziehen.
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const stops = stopRefs.current
      .filter((el): el is HTMLSpanElement => el !== null)
      .map((el) => parseRgba(getComputedStyle(el).backgroundColor));
    if (stops.length === 4) {
      zeichne(canvas, punkte, stops);
    }
  }, [punkte, version]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const beobachter = new ResizeObserver(() => setVersion((v) => v + 1));
    beobachter.observe(canvas);
    // Theme-Wechsel (data-theme am Root) und System-Präferenz neu zeichnen.
    const themeBeobachter = new MutationObserver(() => setVersion((v) => v + 1));
    themeBeobachter.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "class"],
    });
    const medien = window.matchMedia("(prefers-color-scheme: dark)");
    const onMedien = () => setVersion((v) => v + 1);
    medien.addEventListener("change", onMedien);
    return () => {
      beobachter.disconnect();
      themeBeobachter.disconnect();
      medien.removeEventListener("change", onMedien);
    };
  }, []);

  return (
    <ChartRahmen
      ariaLabel={ariaLabel}
      legende={
        <div className="flex flex-col gap-s2">
          {legende}
          <HeatLegende />
        </div>
      }
      datenbasis={datenbasis}
      quelle={quelle}
      tabelle={{
        beschreibung: `${ariaLabel} — Punktdichte je Feld-Drittel`,
        spalten: ["Feldzone", "Punkte", "Anteil"],
        zeilen: zonenTabelle(punkte),
      }}
    >
      <PitchFlaeche>
        {/* Farb-Sonden: lesen die heat-Tokens im aktuellen Theme aus, damit das
            Canvas ohne CSS-Variablen die richtigen rgba-Werte trägt. */}
        <span aria-hidden className="pointer-events-none absolute size-0 opacity-0">
          <span
            ref={(el) => {
              stopRefs.current[0] = el;
            }}
            style={{ backgroundColor: "var(--color-heat-cold)" }}
          />
          <span
            ref={(el) => {
              stopRefs.current[1] = el;
            }}
            style={{ backgroundColor: "var(--color-heat-cool)" }}
          />
          <span
            ref={(el) => {
              stopRefs.current[2] = el;
            }}
            style={{ backgroundColor: "var(--color-heat-warm)" }}
          />
          <span
            ref={(el) => {
              stopRefs.current[3] = el;
            }}
            style={{ backgroundColor: "var(--color-heat-hot)" }}
          />
        </span>
        <canvas
          ref={canvasRef}
          aria-hidden
          className="absolute inset-0 size-full rounded-md"
        />
      </PitchFlaeche>
    </ChartRahmen>
  );
}
