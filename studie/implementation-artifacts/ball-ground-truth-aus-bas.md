# Ball-Ground-Truth aus BAS mal GSR, ohne eine Minute Handannotation

Stand 2026-07-28. Erzeugt aus `117092_bas_excerpt.json` und `117092_gsr_excerpt.json`, Rohdaten in `ball-ground-truth-aus-bas.json`.

---

## 1. Was hier gelöst ist

Story 8.10 endete mit `guete.status: "ungemessen"`, weil das Referenzsegment keine einzige GSR-Instanz mit Ball-Rolle trägt. Der Ledger führte als einzigen Ausweg eine handannotierte Ball-Ground-Truth, ausdrücklich als Handarbeit und als Entscheidung für Robin.

Dieser Weg wird nicht gebraucht. Die BAS-Datei nennt zu jedem Ballereignis den Zeitstempel **und den handelnden Spieler**, die GSR nennt für denselben Spieler im selben Frame die Box und die Platzkoordinate. Zum Kontaktzeitpunkt liegt der Ball am Fuß dieses Spielers. Damit entsteht eine Ballposition je Ereignis, ohne dass jemand ein Bild anschaut.

**Ergebnis: 370 von 371 Ereignissen mit Spielerbezug im 18-Minuten-Auszug aufgelöst.** Das eine fehlende ist ein Ereignis, dessen Spieler im Zielframe nicht annotiert war. Als Gegenprobe stimmt die Team-Angabe aus BAS in 369 von 370 Fällen mit der Team-Angabe aus GSR überein, der Join ist also nicht nur formal erfolgreich.

Im 10-Minuten-Messfenster, auf dem alle bisherigen Gates gemessen haben, liegen davon 206 Punkte.

## 2. Verteilung

| Label | Punkte |
|---|---|
| PASS | 150 |
| DRIVE | 138 |
| HIGH PASS | 24 |
| OUT | 15 |
| CROSS | 12 |
| SHOT | 9 |
| BALL PLAYER BLOCK | 7 |
| PLAYER SUCCESSFUL TACKLE | 6 |
| THROW IN | 4 |
| FREE KICK | 3 |
| HEADER | 1 |
| GOAL | 1 |

Über die volle Partie stehen 3.142 Ereignisse zur Verfügung, und laut Projektseite tragen alle zehn Partien des Datensatzes BAS- und GSR-Annotationen.

## 3. Genauigkeit und ihre Grenze

Der Ball liegt am Fuß, nicht im Fußpunkt. Die Größenordnung der Abweichung ist die halbe Spielerbreite plus Ballradius. Die mediane Spielerbox misst 27 mal 32 px, bei rund 36 px je Meter sind das 0,75 mal 0,89 m.

Daraus folgt ein **empfohlener Matching-Radius von 50 px**, also rund 1,4 m. Der Radius `vision.ball_sonde.treffer_radius_px: 24` ist für diese Ground Truth zu eng, weil ihre eigene Unsicherheit in derselben Größenordnung liegt. Wer mit 24 px misst, misst zum Teil die Unsicherheit der Referenz.

Zwei weitere Grenzen gehören dazu:

- Die Ground Truth existiert nur zu Kontaktzeitpunkten, nicht durchgehend. Sie taugt für Detektions-Recall und Precision an diesen Zeitpunkten, nicht für eine durchgehende Bahnbewertung.
- Bei HIGH PASS, CROSS und SHOT ist der Fußpunkt der Abspielort. Der Ball verlässt ihn innerhalb weniger Frames. Der Zeitstempel muss also eng genommen werden, der Korridor dieser Datei ist plus minus ein Frame.

## 4. Was damit sofort messbar wird

- **Der Kandidaten-Recall der Ball-Sonde.** Die Sonde liefert 958 Kandidaten je Frame im Median. Die bisher berichtete Größe war Precision, und die ist bei einer Trajektorien-Suche nachrangig. Die Frage, die zählt, lautet: ist der echte Ball überhaupt in der Kandidatenmenge. Für die Messung muss ein Sonden-Lauf die Kandidatenpositionen an diesen 370 Frames mitschreiben, heute hält sie nur Aggregate.
- **Die Verweigerung aus Story 8.7 bekommt einen Weg zurück.** `vision.heuristik_guete.ball_praezision` steht auf `null`, weil nichts gemessen war. Jetzt ist etwas messbar.
- **Jeder künftige Ball-Detektor wird vergleichbar**, ohne dass jemand annotieren muss.

## 5. Datenschutz

`player_id` und Trikotnummer werden ausschließlich für den Join gelesen und stehen in keinem Feld dieser Artefakte. Es entsteht keine Personen-ID an einem Track (AR-5).

---

## Anhang: was die Ground Truth wirklich enthält

Aus demselben Durchlauf, weil es zwei offene Fragen beantwortet.

**Es sind 22 Personen, nicht 21,2.** Über die 27.000 Frames des Auszugs stehen 593.968 Objekt-Instanzen, davon 539.968 mit Rolle `player` und 54.000 mit `goalkeeper`. Das sind im Mittel 21,9988 Personen je Frame: 22 in 26.968 Frames und 21 in 32 Frames. Die 21,2 aus der Ausgangslage-Tabelle sind kein Zählfehler der Ground Truth, sondern das, was nach dem eigenen Feld-Polygon-Filter übrig bleibt (317.865 von 329.978 Instanzen im 10-Minuten-Fenster). Rund 0,8 Personen je Frame stehen außerhalb des Polygons, bei Einwürfen, über der Seitenlinie oder hinter der Torlinie, und fallen still aus jeder Bewertung.

**23 Tracks für 22 Plätze.** Die Annotation führt 23 Identitäten, von denen zu jedem Zeitpunkt genau eine nicht auf dem Feld ist.

| Track | erster Frame | letzter Frame | Frames | Abdeckung |
|---|---|---|---|---|
| 12 | 1 | 26.062 | 26.062 | 0,965 |
| 18 | 1 | 27.000 | 4.792 | 0,177 |
| 22 | 3.887 | 27.000 | 23.114 | 0,856 |
| übrige 20 | 1 | 27.000 | 27.000 | 1,000 |

Track 22 kommt bei Frame 3.887 dazu, Track 12 verschwindet bei Frame 26.062, und Track 18 ist nur in 17,7 Prozent der Frames annotiert, obwohl er im ersten und im letzten Frame vorkommt. Die drei Abwesenheits-Anteile summieren sich auf rund 100 Prozent, es fehlt also durchgehend genau eine Person. Die 32 Frames mit 21 Personen sind die Momente, in denen zwei gleichzeitig fehlen.

Für die Pipeline heißt das: die Annahme `vision.qualitaet.erwartete_personen: 22` ist als Erwartungswert richtig, als Invariante aber falsch. Wechsel, Platzverweise und Spieler außerhalb des Bildausschnitts sind im Material real vorhanden und mit 23 Identitäten auf 22 Plätzen belegt.
