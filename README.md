# Goalgebra Vision

**Can you get reliable player statistics out of a single match video from one fixed, elevated wide-angle camera?**

This repository is the answer to that question. It is a feasibility study, not a product.

The application takes a video, detects the people in it, tracks them over time and converts their positions into metres on the pitch. Every number it produces carries the measurement it came from. Where the evidence does not hold, it says so instead of printing a number.

> Code comments, design documents and the application UI are in German. This README is the English entry point.

---

## The answer: no, and here is exactly where it breaks

**Detection holds. Re-identification and measurement do not.**

| What | Result | Measured against |
|---|---|---|
| Person detection per frame | precision **0.69**, recall **0.66** | 317,865 annotated instances |
| Identity over time | 23 annotated players decay into **8,431 fragments** over 10 minutes | 15,000 frames at 25 fps |
| Position error on the pitch | **13.47 m** median | 11,880 independently annotated points |

The median fragment lasts 0.16 s, but that number is a floor and not the holding time. A fragment breaks on an ID switch, on a frame with no detection **and** on a gap in the frame numbering, so it mixes identity loss with detection dropout. Roughly 2,697 of the 8,431 boundaries are gapless ID switches, and 62 % of the gap boundaries return to the same predicted ID. Separating the two causes needs a per-boundary reason that this measurement does not record. The caveat is stated where the number is produced, in [`messbasis-fragmentlaengen.md`](studie/implementation-artifacts/messbasis-fragmentlaengen.md) and in [`deferred-work.md`](studie/implementation-artifacts/deferred-work.md).

The pitch is 68 m wide and the penalty area is 40 m deep. A median error of 13.47 m means every distance, every speed and every heatmap derived from those positions is without meaning.

The cause is not the model. It is the registration. The source material is a panorama stitched from two to three cameras, so the pitch lines in it are curves. The method looks for intersections of straight lines.

## Why a negative result is the interesting part

The value is not that the answer is no. It is that the no is located precisely.

**The measurement was attacked, not defended.** The calibration first reported a reprojection error of 0.82 m. That number turned out to be an in-sample residual over exactly the 22 correspondences that produced the fit. Measured out of sample against 11,880 points that had no part in it, the same fit type lands at 13.47 m. See [`befunde-kalibrierung-out-of-sample-2026-07-28.md`](studie/implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md).

**An obvious hypothesis was tested and discarded, with a number.** Filtering out intersections that fall outside the image does not improve the result. It makes it worse, 15.23 m instead of 13.47 m.

**The counter-check is the actual finding.** A cleaner line detector does not improve the result, it makes the fit impossible. The 19,544 intersections the current fit lives on only exist because 562 noisy segments cross each other at many angles. Feed it 25 clean segments that genuinely sit on pitch lines and they run nearly parallel, which yields zero usable intersections. Quoting [`befund-linien-fit-lokalisiert-2026-08-02.md`](studie/implementation-artifacts/befund-linien-fit-lokalisiert-2026-08-02.md):

> Der Fit funktioniert heute nicht trotz des Rauschens, sondern durch es.
> *(The fit does not work today despite the noise. It works because of it.)*

**The model choice was not the problem.** With correct control points taken from the annotation, the same architecture on the same video reaches 0.67 m. The architecture is right and only the registration breaks.

## What it looks like

![Detections drawn on a daytime panorama frame](web/public/studie-bilder/01-overlay-tag.jpg)

*Where a box is drawn it sits tightly on a person. What the image cannot show is whether that box keeps the same person over time. It does not.*

![The canonical pitch model projected back into the image, its lines clearly off the painted ones](web/public/studie-bilder/03-feldmodell-zurueckprojiziert.jpg)

*The counter-check. If the calibration were right, the red 105 by 68 m pitch model would land on the painted lines. Instead the centre circle sits on open grass and the pitch corners land in the trees.*

![Detection footpoints above, the same positions after projection below](web/public/studie-bilder/04-video-gegen-2d.jpg)

*Same instant, twice. In the video the players spread across half the pitch. After projection they crowd into a 32 m strip of a 68 m surface. The projection compresses by a factor of 2.88 where it should be 1.0.*

## What was built

Three stations, all running locally, no cloud:

- **Pipeline** builds versioned, immutable snapshots and runs the CV chain (detection, tracking, team assignment, calibration, metrics)
- **FastAPI** serves the active snapshot and drives the analysis jobs
- **Next.js** renders it, talking to the API through a single-origin rewrite, and works offline from the snapshot

OpenAPI is the contract. One command regenerates the schema and the TypeScript types from the Pydantic models, and the web build fails on drift.

1,468 tests across the three Python packages.

## Where the interesting code is

- [`pipeline/src/squadvector_pipeline/vision/formatspanne.py`](pipeline/src/squadvector_pipeline/vision/formatspanne.py) — a probe, not a feature. Its module docstring spends its first 30 lines saying what its numbers are **not**: not a recall, not a gate, not measured against any truth. Exit 0 means the report was written, never that quality passed.
- [`api/src/squadvector_api/main.py`](api/src/squadvector_api/main.py) — `_kalibrierung_unabhaengig_belegt` is the one place a calibration can regain its release. Today no pipeline writes the value it asks for, so every calibration counts as degraded. That is the honest default, not a stopgap.
- [`web/src/app/video-analyse/[analyseId]/ergebnisansicht.tsx`](web/src/app/video-analyse/%5BanalyseId%5D/ergebnisansicht.tsx) — the refusal path. Fragments below the reliability threshold get an explained blank instead of a number.

## The evidence

- [`befunde-cv-genauigkeit-2026-07-26.md`](studie/implementation-artifacts/befunde-cv-genauigkeit-2026-07-26.md) — the baseline measurement, the derivation of the identity collapse, and a literature review of what the field currently reaches
- [`befunde-kalibrierung-out-of-sample-2026-07-28.md`](studie/implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md) — where the good number gets taken back
- [`befund-linien-fit-lokalisiert-2026-08-02.md`](studie/implementation-artifacts/befund-linien-fit-lokalisiert-2026-08-02.md) — the cause, localised
- [`sprint-change-proposal-2026-07-30.md`](studie/planning-artifacts/sprint-change-proposal-2026-07-30.md) — the decision to turn the project into a study and cut five epics rather than ship a product that cannot hold

`studie/` also carries the PRD, the architecture, all story specs and the UX work. It is the paper trail, kept deliberately.

## Data, licences and the limits of the claim

- Code is MIT, see [LICENSE](LICENSE).
- The still images come from **SoccerTrack v2** (Atom Scott et al.) under CC BY 4.0. Attribution and the list of modifications live next to them in [`web/public/studie-bilder/ATTRIBUTION.md`](web/public/studie-bilder/ATTRIBUTION.md). They show no player names.
- No model weights and no video are in this repository. The CV stack deliberately avoids AGPL weights, [`configs/modell-lizenzen.yaml`](configs/modell-lizenzen.yaml) is an enforced allowlist.
- The example snapshot is not in this repository. It is an unfiltered full build carrying scraped holdings, and the licence boundary in the architecture forbids redistribution. See [`seed/README.md`](seed/README.md) for how to build your own.
- **The measured values hold for this material and this camera.** Ten venues, four video formats, one annotated reference video. The annotated 0.69 and 0.66 come from a single venue, and from the hardest of the ten, a night match under floodlights. They are not a statement about anyone else's footage.

---

## Setup

Requires WSL2 (Ubuntu) on Windows, uv 0.11.x, Node.js 20.9 or newer, and ffmpeg for the video upload.

```bash
uv sync                       # Python workspace: core, pipeline, api
cd web && npm install && cd ..
cp .env.example .env          # optional
```

`DATA_DIR` is the application's data directory. It has to live on ext4 in the WSL home, never under `/mnt/*`, because the 9p filesystem breaks SQLite locking. Without a `.env` the default `$HOME/squadvector-data` applies.

## Run

```bash
scripts/dev.sh
```

Starts FastAPI on `http://localhost:8000` and Next.js on `http://localhost:3000`. Ctrl-C stops both. If port 8000 is taken, `SQUADVECTOR_API_PORT` in `.env` moves it and the rewrite follows automatically.

Without a snapshot under `seed/` the application starts with no active data. The study result page under `/machbarkeitsstudie` is static and works regardless.

## Tests

```bash
uv run --package squadvector_core pytest core/
uv run --package squadvector_pipeline pytest pipeline/
uv run --package squadvector_api pytest api/
```

The 16 integration tests in `api/tests/test_seed_integration.py` skip themselves when no snapshot copy is present.

## API contract

```bash
cd web && npm run codegen
```

Regenerates `api/openapi.json` and the TypeScript types from the Pydantic models. `npm run build` checks for drift and fails if the schema and the generated types no longer match the code.

---

*`SquadVector` is the technical identifier used in package names and paths. `Goalgebra` is the product name shown in the application.*
