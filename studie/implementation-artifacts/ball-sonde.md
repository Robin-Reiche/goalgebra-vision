# Ball-Sonde auf den bestehenden Kacheln (Story 8.10)

Lauf gestartet: 2026-07-28T12:40:15.482069+00:00, fertig: 2026-07-28T13:53:30.570446+00:00 · `squadvector-pipeline cv-ball-sonde`

## Messbasis

- Video: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4`
- GSR-Ground-Truth: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_gsr_excerpt.json`
- Segment: 10.0 min angefordert, gemessen 15000 Frames bei 25.0 fps (600.0 s)
- Video-Auflösung: 3840x1906, GSR-Auflösung: 3840x1906
- Angleichung der Auflösung: identisch (3840x1906), keine Angleichung noetig
- Abtastung: 5.0 fps, jeder 5. Frame, 3000 ausgewertet von 15000 dekodierten
- Hinweis zur Abtastung: Jeder 5. Frame wurde ausgewertet, die uebrigen nur dekodiert und verworfen.
- Hardware: 12th Gen Intel(R) Core(TM) i9-12950HX (12 Kerne), GPU keine, Geraet cpu
- Laufzeit: 4237.0 s

<details><summary>Parameterstand der beteiligten Config-Abschnitte</summary>

```json
{
  "ball_sonde": {
    "abtast_fps": 5.0,
    "hintergrund_historie_frames": 250,
    "hintergrund_varianz_schwelle": 16.0,
    "min_flaeche_px": 4,
    "max_flaeche_px": 300,
    "max_seitenverhaeltnis": 4.0,
    "treffer_radius_px": 24
  },
  "tracking": {
    "kachelung": {
      "spalten": 4,
      "zeilen": 2,
      "ueberlappung_px": 128
    },
    "seed": 20260720,
    "frame_schritt": 1
  }
}
```

</details>

## Kacheln

- Raster: 4 mal 2, Überlappung 128 px, also 8 Kacheln
- Gerechnete Fläche je Frame: 9962496 px, das 1.36-fache des Panoramas (die Kacheln überlappen sich)
- Entdopplung über die Überlappung: IoU-Grenze 0.6 aus dem Detektionspfad

Die Geometrie kommt aus derselben Funktion wie im Detektionspfad (`tracking.kachel_grenzen`). Die Sonde rechnet nie auf dem vollen Panorama und baut die Schnitt-Rechnung nicht nach.

## Kandidaten

- Kandidaten gesamt: 4742008
- Je ausgewertetem Frame: Median 958.00, p90 3172.00, Maximum 12207.00
- In der Überlappung entdoppelt: 1909264

| Verworfen | Anzahl |
|---|---|
| zu klein | 36655820 |
| zu groß | 114741 |
| zu länglich | 176910 |

> Die drei Verwurfs-Zähler zählen je Kachel, die Kandidaten oben sind dagegen über den ganzen Frame entdoppelt. Ein Blob im Überlappungsstreifen zweier Kacheln steht damit zweimal in dieser Tabelle und nur einmal in der Kandidatenzahl. Beide Spalten stehen auf verschiedenen Grundlagen und ergeben zusammen nicht die Zahl der Vordergrund-Komponenten.

## Lage der Kandidaten (berichtet, nie gefiltert)

- Status Feld-Polygon: gemessen
- Im Feld-Polygon: 1809143 (0.382)
- Außerhalb: 2932865 (0.618)
- In einer großen Vordergrund-Komponente: 264285 (0.056)

> Weder das Feld-Polygon noch die Nähe zu einer großen Vordergrund-Komponente verwirft einen Kandidaten. Der Ball im Flug ist über dem Boden abgebildet und liegt dann außerhalb des Polygons, am Fuß eines Spielers liegt er in dessen Blob. Beide Filter entfernten genau die Ballphasen, die Ballbesitz, Pässe und Schüsse tragen.

## Ortsfestigkeit

- Rasterkante: 24 px (derselbe Wert wie der Matching-Radius, siehe Parameterstand)
- Belegte Zellen: 8295
- Kandidaten je belegter Zelle: Median 228.00, p90 1456.00, Maximum 12129.00
- Stärkste Zelle: 12129 Kandidaten, also 4.043 je ausgewertetem Frame

> Kandidaten an Feldlinien sind zu erwarten: die Sonde misst die Rest-Kamerabewegung mit, und ein Hintergrundmodell meldet an kontrastreichen Kanten genau die Drift, die `vision.kalibrierung.drift_toleranz_px` als tolerabel führt. Sie werden nicht gefiltert, sondern hier sichtbar gemacht.

## Güte

- Status: ungemessen

> Die GSR-Ground-Truth dieses Segments traegt keine einzige Instanz mit einer Ball-Rolle. Ohne Ball-Ground-Truth gibt es nichts, wogegen die Kandidaten zu halten waeren: Praezision und Recall sind ungemessen und bleiben null. Sie werden ausdruecklich NICHT als 0 berichtet, 0 hiesse gemessen und immer falsch (AR-11).

Für diese Sonde gilt damit: ungemessen ist kein Nachweis und kein Erfolg. Sie kann ihre eigene Leitfrage auf diesem Material nicht beantworten, sie kann sie nur belegbar offen lassen.

## Herkunft

- Basismodell: kein Modell, klassisches Hintergrundmodell aus cv2 (createBackgroundSubtractorMOG2 plus connectedComponentsWithStats)
- Trainingsmaterial: kein Training
- Label-Verfahren: kein Label-Verfahren, es entstehen keine Labels
- Fremde Annotationen: keine, kein fremder Datensatz im Verfahren, die Ground-Truth-Quelle steht unter auswertungsmaterial
- Auswertungsmaterial: `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_excerpt.mp4` und `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/117092_gsr_excerpt.json`, Lizenz-Datei `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/LICENSE-DATA`, Namensnennung `/mnt/c/Users/robin/wbs_referenzmaterial/soccertrack_v2/excerpt_20m00s_18min/ATTRIBUTION.md`
- Allowlist geprüft: entfaellt, kein Gewichts-Artefakt
- Auslieferung: nein — Diese Sonde ist ein Messwerkzeug. Sie erzeugt kein Gewicht, keinen Manifest-Eintrag und keine Ergebniszeile, und sie laeuft nie im Job-Pfad. Die Verweigerung von Ballbesitz, Paessen und Schuessen aus Story 8.7 bleibt unberuehrt.

## Fußnoten

> Ein Ball direkt am Fuß eines Spielers verschmilzt mit dessen Vordergrund-Blob und ist dann kein eigener Kandidat mehr. Die Sonde ist damit ausgerechnet in den Phasen am schwächsten, die für Ballbesitz zählen. Kein Filter kann das heilen, es ist eine Grenze des Verfahrens.

> Sechs der sieben Schwellen unter `vision.ball_sonde` sind hergeleitet und nicht an diesem Material gemessen. Belegt ist allein die Abtastrate, und die Varianzschwelle ist ein unveränderter Bibliotheks-Default. Trifft die Größenannahme daneben, findet die Sonde per Konstruktion nichts oder alles. Die Kandidaten-Rate oben ist die Zahl, an der man das erkennt und die Grenzen nachzieht.

> Exit 0 dieses Laufs heißt: der Bericht ist geschrieben. Die Sonde ist kein Gate, und ungemessen ist kein Nachweis und kein Erfolg.

