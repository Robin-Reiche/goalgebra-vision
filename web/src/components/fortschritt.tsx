/** Fortschrittsbalken für Job-Läufe (Refresh, CV-Pipeline), Optik nach
 * DESIGN.md: Füllung in accent auf recess-Track, Wert als Mono-Zahl daneben.
 *
 * `wert` ist der Job-Fortschritt 0.0–1.0. `null` heißt unbekannt (AR-11):
 * dann rendert die Komponente nichts — kein leerer Balken und vor allem
 * keine 0 %, das wäre eine erfundene Zahl. Die aufrufende Zeile zeigt in
 * dem Fall nur die Phase.
 *
 * Die Zahl steht bewusst NICHT in einer Live-Region: ein Screenreader würde
 * sonst bei jedem Poll erneut reden. `role="progressbar"` ist stumm, bis der
 * Nutzer die Stelle ansteuert. */
export function Fortschritt({ wert, label }: { wert: number | null; label: string }) {
  if (wert === null) {
    return null;
  }
  const prozent = Math.round(Math.min(Math.max(wert, 0), 1) * 100);
  return (
    <span className="inline-flex items-center gap-s2">
      <span
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={prozent}
        className="block h-[6px] w-[96px] overflow-hidden rounded-xs bg-recess"
      >
        <span className="block h-full bg-accent" style={{ width: `${prozent}%` }} />
      </span>
      <span className="num text-meta text-text-muted">{prozent} %</span>
    </span>
  );
}
