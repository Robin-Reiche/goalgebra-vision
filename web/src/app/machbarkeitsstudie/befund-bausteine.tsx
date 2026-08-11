import Image from "next/image";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/* Bausteine der Ergebnis-Seite. Reine Darstellung, kein Datenabruf: die Seite
 * muss ohne laufende API und ohne lokale Analysen lesbar sein, weil sie die
 * Abgabe der Studie trägt und nicht ihren Betrieb. */

/** Abschnitt mit Überschrift und optionaler Einordnung darunter. */
export function Abschnitt({
  titel,
  spitzmarke,
  ton = "neutral",
  children,
}: {
  titel: string;
  spitzmarke?: string;
  ton?: "neutral" | "traegt" | "traegt-nicht";
  children: ReactNode;
}) {
  return (
    <section className="mt-s7 border-t border-hairline pt-s6 first:mt-0 first:border-0 first:pt-0">
      {spitzmarke ? (
        <p
          className={cn(
            "text-label-micro uppercase",
            ton === "traegt"
              ? "text-hit-text"
              : ton === "traegt-nicht"
                ? "text-r-bad-text"
                : "text-text-muted"
          )}
        >
          {spitzmarke}
        </p>
      ) : null}
      <h2 className="mt-s2 text-heading-entity">{titel}</h2>
      <div className="mt-s5 flex flex-col gap-s5">{children}</div>
    </section>
  );
}

/** Große Zahl mit Bezugsgröße darunter. Die Messbasis steht immer dabei: eine
 * Zahl ohne sie wäre genau die Scheinpräzision, die diese Studie kritisiert. */
export function Kennzahl({
  wert,
  einheit,
  label,
  basis,
  ton = "neutral",
}: {
  wert: string;
  einheit?: string;
  label: string;
  basis: string;
  ton?: "neutral" | "traegt" | "traegt-nicht";
}) {
  return (
    <div className="flex flex-col rounded-lg border border-hairline bg-surface-2 p-s6">
      <p className="flex items-baseline gap-s2">
        <span
          className={cn(
            "num text-num-hero",
            ton === "traegt"
              ? "text-hit-text"
              : ton === "traegt-nicht"
                ? "text-r-bad-text"
                : "text-text-primary"
          )}
        >
          {wert}
        </span>
        {einheit ? (
          <span className="num text-meta text-text-secondary">{einheit}</span>
        ) : null}
      </p>
      <p className="mt-s3 text-body text-text-primary">{label}</p>
      <p className="mt-s2 text-meta text-text-muted">{basis}</p>
    </div>
  );
}

/** Bild mit Bildunterschrift und Fundstelle. `hinweis` trägt, was das Bild
 * NICHT zeigt, und steht deshalb gleichberechtigt darunter. */
export function Figur({
  quelle,
  alt,
  breite,
  hoehe,
  titel,
  hinweis,
  prioritaet = false,
}: {
  quelle: string;
  alt: string;
  breite: number;
  hoehe: number;
  titel: string;
  hinweis: string;
  prioritaet?: boolean;
}) {
  return (
    <figure className="flex flex-col gap-s3">
      <div className="overflow-hidden rounded-lg border border-hairline bg-floor">
        <Image
          src={quelle}
          alt={alt}
          width={breite}
          height={hoehe}
          priority={prioritaet}
          sizes="(min-width: 1280px) 60rem, 100vw"
          className="h-auto w-full"
        />
      </div>
      <figcaption className="flex flex-col gap-s2">
        <p className="text-body text-text-primary">{titel}</p>
        <p className="text-meta text-text-muted">{hinweis}</p>
      </figcaption>
    </figure>
  );
}

/** Zeile einer Belegtabelle: Aussage, Zahl, Messbasis. */
export type Beleg = {
  aussage: string;
  zahl: string;
  basis: string;
};

export function Belegtabelle({
  belege,
  zahlKopf = "Gemessen",
}: {
  belege: Beleg[];
  zahlKopf?: string;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-hairline">
      <table className="w-full min-w-[34rem] border-collapse text-body">
        <thead>
          <tr className="border-b border-hairline bg-surface-2 text-left">
            <th scope="col" className="px-s5 py-s3 text-meta font-medium text-text-secondary">
              Aussage
            </th>
            <th
              scope="col"
              className="px-s5 py-s3 text-right text-meta font-medium text-text-secondary"
            >
              {zahlKopf}
            </th>
            <th scope="col" className="px-s5 py-s3 text-meta font-medium text-text-secondary">
              Messbasis
            </th>
          </tr>
        </thead>
        <tbody>
          {belege.map((b) => (
            <tr key={b.aussage} className="border-b border-hairline last:border-0 align-top">
              <td className="px-s5 py-s4 text-text-primary">{b.aussage}</td>
              <td className="num px-s5 py-s4 text-right whitespace-nowrap text-text-primary">
                {b.zahl}
              </td>
              <td className="px-s5 py-s4 text-meta text-text-muted">{b.basis}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Kasten für einen Vorbehalt. Kein Warn-Ton und keine Farbe als alleiniger
 * Träger: die Überschrift sagt, was er ist. */
export function Vorbehalt({ titel, children }: { titel: string; children: ReactNode }) {
  return (
    <aside className="rounded-lg border border-hairline-strong bg-surface-2 p-s6">
      <p className="text-label-micro uppercase text-exp-text">{titel}</p>
      <div className="mt-s3 flex flex-col gap-s3 text-body text-text-secondary">
        {children}
      </div>
    </aside>
  );
}
