---
title: 'Story 1.2: App-Shell mit Navigation, Accessibility-Floor und Responsive-Verhalten'
type: 'feature'
created: '2026-07-11'
status: 'done'
review_loop_iteration: 0
baseline_revision: 'NO_VCS (Hash-Manifest: scratchpad baseline-1-2.txt)'
final_revision: 'NO_VCS'
followup_review_recommended: true
context:
  - '{project-root}/studie/implementation-artifacts/epic-1-context.md'
  - '{project-root}/studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/EXPERIENCE.md'
  - '{project-root}/studie/planning-artifacts/ux-designs/ux-wbs_final_project-2026-07-10/DESIGN.md'
warnings: [oversized]
---

<intent-contract>

## Intent

**Problem:** Das Fundament aus Story 1.1 rendert nur eine Startseite. Es fehlt die App-Shell, durch die sich jede weitere Story bewegt: Navigation, globale Such-Palette, Accessibility-Floor und Responsive-Verhalten.

**Approach:** Persistente Sidebar (216px, Rail 52px) mit den 7 Bereichen, Datenstand-Chip und Theme-Toggle, Topbar (46px) mit Command-Palette (Strg K), 7 deutsche Routen mit erklärenden Platzhalter-Leerzuständen, WCAG-Floor (Skip-Link, Landmarks, Fokus-Ring, Dokumenttitel-Schema) und Breakpoint-Verhalten laut EXPERIENCE.md.

## Boundaries & Constraints

**Always:**
- Die 7 Sidebar-Bereiche mit deutschen Routen: Spiele (`/spiele`), Vorhersagen (`/vorhersagen`), Spieler (`/spieler`), Vergleich (`/vergleich`), Vereins-Fit (`/vereins-fit`), Video-Analyse (`/video-analyse`), Daten (`/daten`). Root `/` leitet auf `/spiele` (match-first, App-Start ist die Spielübersicht).
- Maße bindend: Sidebar 216px, Rail 52px (nur Icons, Tooltips auch bei Tastatur-Fokus), Topbar 46px, rechte Seitenspalte in Detail-Layouts 316px.
- Breakpoints: ≥ ~1280px volle Sidebar, ~1024 bis 1279px Rail-Modus, < ~1024px einspaltig. Breite Inhalte scrollen nur im eigenen Container, nie die Seite. Touch-Ziele ≥ 24px unter 1024px, Zoom 200 % gibt Sticky-Höhe frei.
- Accessibility-Floor: Skip-Link als erstes fokussierbares Element, Landmarks (header/nav/main), `lang="de"` (aus 1.1), deutsche aria-labels für jedes Icon-only-Control, Fokus-Ring 2px accent mit 2px Offset einheitlich, Fokus-Reihenfolge = Lesereihenfolge, Dokumenttitel je Route "{Bereich} · SquadVector" (mit Entität, sobald es Entitäts-Seiten gibt: "{Entität} · {Bereich} · SquadVector").
- Motion: Hover-/Fokus-Transitions 120 bis 160ms, `prefers-reduced-motion` schaltet alle Transitions und Animationen ab.
- Leerzustände nach Gapbox-Muster (gestrichelte Border, zentrierte Erklärung, nüchterne Scout-Sprache ohne Ausrufezeichen), nie 404, nie leere Fläche.
- Datenstand-Chip unten in der Sidebar (Mono-Optik), konsumiert `/api/meta` über den bestehenden Query-Hook, verlinkt nach `/daten`; ohne Snapshot: "Kein Snapshot aktiv"; API nicht erreichbar: erklärender Fehlerzustand statt leerer Seite oder Nullwert.
- Nur Token aus `globals.css` verwenden (Flächen-Leiter, `--spacing-s*`, Status-Rollen); Theme-Umschaltung ausschließlich über `data-theme` am `html` plus localStorage (Mechanik aus 1.1 wiederverwenden).
- Stack bleibt: shadcn-Komponenten via CLI v4 hinzufügen (Tooltip, Command/Dialog), TanStack Query für Daten, Server Components als statische Shells.
- Niemals `git commit` oder `git push`.

**Block If:**
- Eine benötigte shadcn-Komponente (command, tooltip, dialog) ist mit dem Registry-Preset aus 1.1 nicht installierbar.

**Never:**
- Keine Bereichs-Inhalte (Tageslisten, Suche mit Index, Reports — spätere Stories), kein Suchindex, keine API-Erweiterung über das bestehende `/api/meta` hinaus.
- Kein manueller Sidebar-Collapse-Toggle (nur responsive Rail), kein Vergleichs-Tray, kein Sticky-Anker-Subnav (spätere Stories).
- Kein neues Chart-, State- oder Routing-Framework, keine Theme-spezifischen Komponenten-Selektoren.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Route öffnen | Beliebige der 7 Routen | Shell mit Sidebar (aktiver Bereich markiert), Topbar, Bereichs-Leerzustand, Dokumenttitel "{Bereich} · SquadVector" | No error expected |
| Root | `GET /` | Redirect auf `/spiele` | No error expected |
| Palette öffnen | Strg K (überall) | Command-Palette öffnet, Fokus im Suchfeld, Leerzustand "kein Suchindex" erklärt | No error expected |
| Palette schließen | Esc in offener Palette | Palette schließt, Fokus kehrt zum auslösenden Element zurück | No error expected |
| Kein Snapshot | API läuft, `snapshot_id: null` | Chip zeigt "Kein Snapshot aktiv", verlinkt `/daten` | Kein Fehler, kein Nullwert |
| API tot | FastAPI nicht erreichbar | Chip zeigt erklärenden Fehlerzustand (nüchtern, deutsch) | Kein Crash, Shell bleibt bedienbar |
| Rail-Breite | Viewport 1100px | Sidebar 52px, nur Icons, Tooltip bei Hover und Tastatur-Fokus | No error expected |
| Schmal | Viewport 900px | Einspaltig, Navigation erreichbar, Touch-Ziele ≥ 24px | No error expected |
| Reduced Motion | `prefers-reduced-motion: reduce` | Keine Transition/Animation aktiv | No error expected |
| Tastatur-Tour | Tab vom Seitenanfang | Skip-Link zuerst, dann Lesereihenfolge, überall 2px-accent-Ring mit 2px Offset | No error expected |

</intent-contract>

## Code Map

Bestand aus Story 1.1 (wiederverwenden, chirurgisch erweitern):

- `web/src/app/layout.tsx` — Theme-Inline-Script, Font, `lang="de"`; bekommt die Shell (Sidebar + Topbar + main) um `children`
- `web/src/app/globals.css` — Token (`@theme static`), shadcn-Mapping; ergänzen: globaler Fokus-Ring, Motion-Dauern, `prefers-reduced-motion`-Kill
- `web/src/lib/api/use-meta.ts` + `types.gen.ts` — bestehender Meta-Hook, konsumiert der Datenstand-Chip
- `web/src/app/meta-status.tsx` + `page.tsx` — Startseiten-Panel aus 1.1; Logik wandert in den Chip, `/` wird Redirect
- `web/src/components/ui/` — shadcn-Bestand (button); neu via CLI: tooltip, command, dialog

Neu anzulegen:

- `web/src/components/shell/sidebar.tsx` — Navigation (7 Bereiche, aktive Markierung, Rail-Verhalten), Datenstand-Chip-Slot, Theme-Toggle-Slot
- `web/src/components/shell/topbar.tsx` — 46px, Such-Trigger-Button (öffnet Palette, zeigt Strg-K-Hinweis)
- `web/src/components/shell/datenstand-chip.tsx` — Client Component am Meta-Hook, drei Zustände (Snapshot/kein Snapshot/Fehler)
- `web/src/components/shell/theme-toggle.tsx` — Icon-Button, deutsches aria-label, schreibt `data-theme` + localStorage (Schlüssel aus dem 1.1-Inline-Script)
- `web/src/components/shell/command-palette.tsx` — cmdk-Dialog, Strg K global, Esc mit Fokus-Rückkehr, Leerzustand
- `web/src/components/empty-state.tsx` — Gapbox-Leerzustand (Titel, Erklärung, optional Verweis)
- `web/src/app/{spiele,vorhersagen,spieler,vergleich,vereins-fit,video-analyse,daten}/page.tsx` — je Route: `metadata.title`, Bereichs-Leerzustand mit deutscher Erklärung, was hier später wohnt

## Tasks & Acceptance

**Execution:**
- [x] `web/` shadcn-Komponenten -- `npx shadcn add tooltip command dialog` (Preset aus 1.1) -- Basis für Rail-Tooltips und Palette
- [x] `web/src/app/globals.css` -- globalen Fokus-Ring (2px `--color-accent`, 2px Offset, `:focus-visible`), Transition-Dauer-Token (120-160ms) und `prefers-reduced-motion`-Abschaltung ergänzen -- UX-DR16, UX-DR17
- [x] `web/src/components/empty-state.tsx` -- Gapbox-Komponente (gestrichelte Border, zentriert, Scout-Ton) -- UX-DR14, eine Quelle für alle Leerzustände
- [x] `web/src/components/shell/sidebar.tsx` + `topbar.tsx` -- Shell-Struktur mit Landmarks (`nav` mit aria-label, `header`), 216px/52px/46px, aktive Route markiert (`aria-current="page"`), Rail-Tooltips bei Hover und Fokus -- UX-DR2, UX-DR18
- [x] `web/src/components/shell/datenstand-chip.tsx` -- drei Zustände am bestehenden `useMeta`-Hook, Link nach `/daten`, `role="status"` -- UX-DR2, UX-DR3
- [x] `web/src/components/shell/theme-toggle.tsx` -- Umschaltung `data-theme` + localStorage, deutsches aria-label, Icon je Theme -- UX-DR1
- [x] `web/src/components/shell/command-palette.tsx` -- Strg-K-Listener (auch Cmd-K), cmdk-Dialog mit Leerzustand "Suchindex entsteht mit dem ersten Snapshot", Esc-Fokus-Rückkehr -- UX-DR2, UX-DR17
- [x] `web/src/app/layout.tsx` -- Skip-Link als erstes Element, Shell-Komposition (Sidebar, Topbar, `main` mit id für Skip-Ziel), responsive Grid für die drei Breakpoints -- UX-DR16, UX-DR18
- [x] `web/src/app/{spiele,...,daten}/page.tsx` (7 Dateien) -- je `metadata.title` "{Bereich} · SquadVector" und Bereichs-Leerzustand über `empty-state` -- UX-DR14, AR-17
- [x] `web/src/app/page.tsx` -- `redirect('/spiele')`; `meta-status.tsx` entfernen (Logik lebt im Chip) -- IA match-first
- [x] Verifikation laufen lassen -- Build, curls, statische A11y-Prüfung des SSR-HTML -- Testable-Standard

**Acceptance Criteria:**
- Given das Fundament aus 1.1, when ein Nutzer eine beliebige Route öffnet, then zeigt die persistente Sidebar (216px, Rail 52px mit Tooltips auch bei Tastatur-Fokus) die 7 Bereiche, unten Datenstand-Chip und Theme-Toggle, dazu die Topbar (46px) mit globaler Suche (UX-DR2).
- Given die Shell, when Strg K gedrückt wird, then öffnet die Command-Palette, und Esc schließt sie mit Fokus-Rückkehr auf das auslösende Element (UX-DR2, UX-DR17).
- Given die App, when Routen und API-Pfade verglichen werden, then sind Web-Routen deutsch und API-Pfade englisch kebab-case (AR-17).
- Given jede Route, when sie rendert, then existieren Skip-Link, Landmark-Struktur, `lang="de"`, deutsche aria-labels für alle Icon-only-Controls und der Dokumenttitel folgt "{Bereich} · SquadVector"; alle interaktiven Elemente tragen den 2px-accent-Fokus-Ring mit 2px Offset in Lesereihenfolge (UX-DR16).
- Given Bereiche ohne Inhalt oder die Palette ohne Suchindex, when sie geöffnet werden, then rendert ein erklärender Leerzustand nach Gapbox-Muster statt 404 oder leerer Fläche (UX-DR14).
- Given variierende Viewport-Breiten, when die Shell rendert, then gilt: ≥ ~1280px volle Sidebar (Detail-Layouts mit Platz für 316px-Seitenspalte), ~1024-1279px Rail, < ~1024px einspaltig; breite Inhalte scrollen nur im eigenen Container; Chips/Badges halten unter 1024px mindestens 24px Hit-Area; Zoom 200 % gibt Sticky-Höhe frei (UX-DR18).
- Given kein aktiver Snapshot, when die Sidebar rendert, then zeigt der Datenstand-Chip "Kein Snapshot aktiv" und verlinkt in den Daten-Bereich (UX-DR2, UX-DR3).
- Given eine nicht erreichbare API, when die Shell rendert, then erscheint ein erklärender Fehlerzustand statt einer leeren Seite (UX-DR14).
- Given Hover-/Fokus-Interaktionen, when sie stattfinden, then liegen Transitions bei 120-160ms und `prefers-reduced-motion` schaltet alles ab (UX-DR17).

## Spec Change Log

## Review Triage Log

### 2026-07-11 — Review pass
- intent_gap: 0
- bad_spec: 0
- patch: 17: (high 0, medium 5, low 12)
- defer: 1: (high 0, medium 1, low 0)
- reject: 5
- addressed_findings:
  - `[medium]` `[patch]` Unbekannte Routen zeigten Nexts englische Default-404 ohne Shell — `not-found.tsx` mit Gapbox-EmptyState und Link nach /spiele
  - `[medium]` `[patch]` Paletten-Suchfeld ohne sichtbaren Fokus-Ring (`outline-hidden` schlug den globalen Floor) — focus-visible-Ring 2px accent direkt am Command-Input
  - `[medium]` `[patch]` Chip-Fehlerzustand unbounded (rohe error.message, 502/504 englisch, ~7s Retry-Laden) — stabile deutsche Labels, truncate, retry 1, refetchOnWindowFocus aus
  - `[medium]` `[patch]` Skip-Link-Ziel ohne `tabIndex={-1}` — Fokus landet jetzt zuverlässig auf main
  - `[medium]` `[patch]` sr-only DialogHeader ("Globale Suche") stand permanent im Topbar-DOM — in den DialogContent verschoben, aria-Verdrahtung verifiziert
  - `[low]` `[patch]` Strg-K-Guards (Shift/Alt/repeat/undefined-key); role="status" ohne interaktiven Inhalt; Titel via title.template statt 7 Duplikate; vh-short-Schwelle 35rem mit Herleitung; Dialog-Motion auf duration-fast; deutsche Defaults in generierten ui-Komponenten; aria-haspopup und aria-keyshortcuts am Trigger; Theme-Toggle liest DOM statt duplizierten State; min-h-dvh vereinheitlicht; Landmark-Hygiene (aside-Label, role="banner"); Spiele-Icon CalendarDays statt Volleyball; Shell-Maße als Token (12 Einzel-Patches)

## Design Notes

- Rail-Umschaltung rein per CSS-Breakpoint (kein JS-State): Sidebar-Breite und Label-Sichtbarkeit über Media Queries, Tooltips nur im Rail-Zustand aktiv.
- "Zoom 200 % gibt Sticky-Höhe frei": Topbar/Sidebar-Sticky über eine `max-height`-Media-Query (geringe Viewport-Höhe → `position: static` bzw. scrollende Sidebar), kein JS.
- Fokus-Rückkehr der Palette: Radix-Dialog (cmdk-Basis) macht das nativ — verifizieren, nicht nachbauen.
- Der Strg-K-Hinweis in der Topbar als `<kbd>`-Optik; Erkennung Mac/PC nicht nötig (lokale WSL2-App, "Strg K" reicht als Label).
- Dokumenttitel über Next-`metadata` je `page.tsx` — Next setzt `document.title` bei Client-Navigation selbst.
- `meta-status.tsx` wird ersatzlos entfernt; einziger Konsument war die 1.1-Startseite. Der `useMeta`-Hook bleibt unverändert bestehen.

## Verification

**Commands:**
- `cd web && npm run build` -- expected: grün inkl. Drift-Check (keine API-Änderung, kein neuer Codegen nötig)
- `scripts/dev.sh` (Hintergrund) + `curl -s localhost:3000/` -- expected: Redirect auf `/spiele`
- `for r in spiele vorhersagen spieler vergleich vereins-fit video-analyse daten; do curl -so /dev/null -w "%{http_code} $r\n" localhost:3000/$r; done` -- expected: 7× 200
- `curl -s localhost:3000/spiele | grep -oE 'Skip|<nav|<main|<header|aria-label="[^"]*"' | sort | uniq -c` -- expected: Skip-Link, nav/main/header vorhanden, deutsche aria-labels
- `curl -s localhost:3000/spiele | grep -o '<title>[^<]*</title>'` -- expected: `Spiele · SquadVector`
- API stoppen, Seite neu laden (curl liefert weiter 200 vom Next-Server) -- expected: SSR-HTML rendert, Chip-Fehlerzustand ist Client-seitig (statisch prüfen: Fehlerpfad in datenstand-chip.tsx deckt TypeError ab)
- `uv run --package squadvector-api pytest api/ -q` -- expected: unverändert grün (keine API-Änderung)

**Manual checks (if no CLI):**
- Browser: Strg K öffnet Palette, Esc kehrt zum Trigger zurück; Tab-Tour beginnt beim Skip-Link; Rail bei 1100px mit fokusierbaren Tooltips; einspaltig bei 900px; Theme-Toggle wechselt ohne Flash; DevTools "Emulate prefers-reduced-motion" entfernt Transitions

## Auto Run Result

Status: done

**Umgesetzte Änderung:** Story 1.2 komplett — App-Shell für SquadVector: persistente Sidebar (216px, Rail 52px mit Tastatur-Fokus-Tooltips) mit den 7 Bereichen, Datenstand-Chip (drei definierte Zustände am Meta-Hook) und Theme-Toggle, Topbar (46px) mit Command-Palette (Strg K, Esc mit Fokus-Rückkehr, Leerzustand ohne Suchindex), 7 deutsche Routen mit Gapbox-Leerzuständen plus deutsche not-found, Accessibility-Floor (Skip-Link mit tabIndex-Ziel, Landmarks, deutsche aria-labels, Fokus-Ring 2px accent/2px Offset, Titel-Template "%s · SquadVector"), Breakpoints laut EXPERIENCE.md und Motion-Band 120-160ms mit prefers-reduced-motion-Kill.

**Geänderte Dateien:** Neu: `web/src/components/shell/{sidebar,topbar,datenstand-chip,theme-toggle,command-palette}.tsx`, `web/src/components/empty-state.tsx`, 7 Bereichs-Pages, `web/src/app/not-found.tsx`, shadcn-CLI-Komponenten `ui/{tooltip,command,dialog,input-group,input,textarea}.tsx`. Geändert: `globals.css` (Fokus-Ring, Motion-Token, reduced-motion, vh-short 35rem, Shell-Maß-Token), `layout.tsx` (Skip-Link, Shell-Grid, Titel-Template), `page.tsx` (Redirect /spiele), `use-meta.ts` (definierte Fehlerpfade, retry 1), `package.json` (cmdk, shadcn nach devDeps). Gelöscht: `meta-status.tsx`.

**Review-Befunde:** 17 Patches angewendet (5 medium: not-found, Paletten-Fokus-Ring, Chip-Fehlerzustand, Skip-Ziel, DialogHeader-Platzierung; 12 low), 1 deferred (fehlende Web-Test-Infrastruktur, siehe deferred-work.md), 5 rejected — darunter der Einspaltig-Befund: EXPERIENCE.md definiert "einspaltig" explizit als Stapeln von Seitenspalte und Panel-Duos (kommen mit späteren Stories), die Rail-Navigation unter 1024px ist UX-konform. Kein intent_gap, kein bad_spec, kein Loopback.

**Verifikation:** tsc --noEmit und npm run build grün (11 Seiten, Drift-Check ok), Redirect / → /spiele (307), alle 7 Routen 200 mit Template-Titeln, 404-Route liefert deutschen EmptyState in der Shell, SSR-Nachweise (Skip-Link erstes fokussierbares Element, tabindex=-1 an main, aria-current, role=banner, aria-label Seitenleiste, aria-haspopup/keyshortcuts am Trigger, kein totes sr-only-Heading mehr), gebautes CSS (Fokus-Ring am Command-Input, Breakpoint-Queries 80rem/64rem, 24px-Touch-Ziele, max-height 35rem, Motion-Token, kein duration-100), pytest api unverändert grün. Browser-Interaktionschecks (Strg K live, Tab-Tour) bleiben manuell.

**Restrisiken:** Interaktive A11y-Pfade (Fokus-Rückkehr, Tooltip bei Tastatur-Fokus) sind über Base-UI-Primitive-Analyse statt echtem Browser belegt. Tooltip-Optik bleibt base-nova-Default statt DESIGN.md-Feinschliff. Port-3000-Kollision mit fremdem Prozess (KeyFlow) auf diesem Rechner: dev.sh meldet den Konflikt, Next weicht auf 3001 aus — kein Code-Problem. Kein Commit (Projektregel), followup_review_recommended: true wegen Breite der Review-Patches am A11y-Kern.
