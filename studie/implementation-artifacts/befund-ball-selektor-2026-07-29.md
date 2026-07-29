# Befund: Bewegung wählt den Ball nicht aus

Stand 2026-07-29. Beantwortet die offene Frage aus
`befund-ball-kandidaten-recall-2026-07-29.md` Abschnitt 4. Reproduzierbar über
`ball_kandidaten_dump.py`, `ball_selektor.py` und `ball_selektor_diagnose.py`,
Rohergebnisse in `ball-selektor.json` und `ball-selektor-diagnose.json`.

---

## 1. Kurzfassung

Der Recall-Befund vom selben Tag empfahl einen Selektor über die vorhandenen
Kandidaten: "Der Ball ist das einzige Objekt in der Kandidatenmenge, das sich
über Frames hinweg glatt und ballistisch bewegt." **Das ist gemessen falsch.**

Acht Varianten eines Viterbi über Paar-Zustände erreichen einen Recall bei
50 px von **0,0 bis 0,0189** gegen eine Obergrenze von 0,932. Der beste Lauf
trifft 7 von 370 Ballkontakten. Die Zufallserwartung liegt bei 0,00103.

Entscheidender als der Recall ist der Abstand: der gewählte Pfad liegt im
Median **1.286 bis 1.994 px** neben dem Ball, bei rund 36 px je Meter also 36
bis 55 Meter. Das ist kein knapper Fehlgriff, das ist ein anderes Objekt auf
der anderen Feldhälfte.

**Die Empfehlung "Selektor bauen" ist damit erledigt.** Sie stand einen Tag.

---

## 2. Warum die Annahme falsch war

Der Ball ist nicht das glatteste Objekt der Szene, sondern eines der
unglattesten. Ein getretener Ball bricht seine Geschwindigkeit genau an den
Kontakten, und die Kontakte SIND die Ground-Truth. Ein Glättungs-Prior
bestraft also ausgerechnet das Merkmal, das den Ball ausmacht.

Spieler bewegen sich glatter. Genau dorthin läuft der Pfad, und die Diagnose
zeigt es an einer einzigen Zahl: der gewählte Pfad macht im Median **22,9 px je
Schritt**. Bei 36 px je Meter und 0,2 s je Schritt sind das **3,2 m/s**, also
Spielertempo. Der Ball läuft mit rund 6 m/s, also rund 43 px je Schritt.

Der Selektor hat den Ball nicht verfehlt. Er hat zuverlässig Spieler verfolgt.

---

## 3. Ergebnis

Gemessen gegen die 370 Ballkontakte, Spalte "nächster ausgewerteter Frame".

| Variante | Gatter | Kappung | Stillstand | Größe | Recall 50 px | Abstand Median |
|---|---|---|---|---|---|---|
| 1 | 150 | 60 | aus | aus | 0,0 | 1.407 px |
| 2 | 150 | 60 | 20 px | aus | 0,0 | 1.286 px |
| 3 | 150 | 60 | 40 px | aus | 0,0 | 1.358 px |
| 4 | 100 | 40 | 30 px | aus | 0,0027 | 1.317 px |
| 5 | 200 | 80 | 30 px | aus | 0,0 | 1.457 px |
| 6 | 150 | 60 | 20 px | 10 | **0,0189** | 1.534 px |
| 7 | 150 | 60 | 20 px | 40 | 0,0108 | 1.934 px |
| 8 | 150 | 60 | 20 px | 150 | 0,0054 | 1.994 px |

Obergrenze 0,932. Zufallserwartung 0,00103.

---

## 4. Drei Gegenproben, damit das Nein trägt

Ein negatives Ergebnis ist wertlos, wenn es auch ein Implementierungsfehler
sein kann. Drei Prüfungen schließen das aus.

**Der Selektor funktioniert.** `ball_selektor_selbsttest.py` baut eine Szene
mit bekannter Wahrheit: ein glatt bewegter Ball, 260 zufällige und 40
ortsfeste Fehlfunde je Frame. Recall 1,0 gegen eine Zufallserwartung von
0,0033. Der Selektor zieht einen glatt bewegten Ball also aus dem Gewimmel,
wenn es einen gibt.

**Der Ball war immer erreichbar.** Der Nachbar-Deckel von 16 hätte den Ball
strukturell ausschließen können, und er bindet bei 79,6 Prozent der
Kandidaten. Gemessen: in **70 von 70** Fällen, in denen die Sonde den Ball
gefunden hat, war er über den Nachbarschaftsgraphen erreichbar, mit einem
besten Rang von 0 im Median. Er war also meist sogar der nächstgelegene
Nachbar. Der Deckel ist nicht die Ursache.

**Der Pfad klebt nicht.** Ein ortsfester Fehlfund wäre die naheliegende Falle,
denn Stillstand hat Beschleunigung null. Gemessen: nur **0,31 Prozent** der
Schritte liegen unter 5 px, der Stillstands-Term trägt. Die Varianten ohne ihn
(1) und mit ihm (2, 3) liefern denselben Recall, er ist also weder Ursache noch
Rettung.

---

## 5. Was die Größe beiträgt, und warum es nicht reicht

Der Dump trägt je Kandidat die Komponentenfläche. Gemessen an den 70
Ball-Kandidaten des Abtastrasters:

| Flächenband | Anteil Ball | Anteil aller Kandidaten | Anreicherung |
|---|---|---|---|
| 4 bis 20 px | 47,1 % | 84,9 % | 0,56x |
| 20 bis 60 px | 27,1 % | 10,5 % | 2,58x |
| 60 bis 150 px | 8,6 % | 3,2 % | 2,65x |
| 150 bis 300 px | 17,1 % | 1,4 % | 12,45x |

Ball-Fläche im Median 24 px gegen 6 px über alle 8.484.062 Kandidaten. Das ist
echtes Signal, und es hebt den Recall messbar von 0,0 auf 0,0189. Es reicht
nicht, aus zwei Gründen:

1. **Fast die Hälfte der Ball-Beobachtungen liegt im dichtesten Band.** Im Band
   4 bis 20 px ist der Ball seltener als der Durchschnittskandidat.
2. **Die Ball-Fläche streut über zwei Größenordnungen** (4 bis 242 px). Der
   Grund steht in der Ground-Truth selbst: sie sitzt auf Kontakten, und dort
   verschmilzt der Ball mit dem Fuß-Blob des Spielers. Das erklärt den
   150-bis-300-px-Schwanz.

Ein stärkeres Größen-Gewicht macht es schlechter, nicht besser (Variante 7 und
8): es zieht den Pfad auf die großen verschmolzenen Blobs, also auf Spieler.

---

## 6. Die eigentliche Zahl

Um den Ball zu treffen, muss ein Selektor aus den Kandidaten im Gatter-Umkreis
den richtigen greifen. Gemessen stehen um die wahre Ballposition im Umkreis von
150 px:

- Median **25,5** Kandidaten
- p90 **102,4**
- Maximum **293**

Die globale Zahl von 969 je Frame ist also nicht die Aufgabe, das Gatter
erledigt den größten Teil. Die Aufgabe ist, 1 aus 26 zu wählen, und dafür
liefern Bewegung und Größe zusammen einen Faktor von rund 2,6 bis 12. Das ist
eine Größenordnung zu wenig.

---

## 7. Was daraus folgt

**Nicht weiter bauen:** kein Selektor über Bewegung, keine feinere
Parametrierung, kein zweiter Prior aus denselben Daten. Die Diagnose sagt
nicht "knapp daneben", sie sagt "40 Meter daneben und auf einem Spieler".

**Der Ball braucht Aussehen, nicht Bewegung.** Was den Ball von 26 Blobs im
Umkreis trennt, ist wie er aussieht, und das steht in keiner der sechs Spalten,
die die Sonde liefert. Damit führt der Weg zurück zu einem Detektor, also zu
genau der Klasse, die der Recall-Befund für gegenstandslos erklärt hat.

**Der Recall-Befund bleibt trotzdem richtig.** Die Sonde findet den Ball, das
ist gemessen und steht. Falsch war nur die daraus abgeleitete Empfehlung. Beide
Sätze gehören nebeneinander gelesen: die Detektion ist gelöst, der
Diskriminator fehlt, und er ist mit den vorhandenen Merkmalen nicht baubar.

**Für die Reihenfolge heißt das:** die Ballspur ist in dieser Timebox nicht zu
retten. `erkenne_ereignisse` liefert eine leere Liste, sobald `_baelle_je_frame`
leer ist, also bleiben Pass- und Schusserkennung bei ihrem Produktivwert. Die
Verweigerung aus Story 8.7 ist damit der richtige Auslieferungszustand und kein
Provisorium.

---

## 8. Grenzen

- Gemessen auf einem Video (117092, 3840x1906) und auf **Kontakten**. Über
  Flugphasen sagt diese Messung so wenig wie der Recall-Befund.
- Die Ground-Truth ist der Fußpunkt der Spielerbox zum Kontakt, nicht der
  vermessene Ball. Sie trägt rund 1 m Eigenunsicherheit. Bei einem
  Median-Abstand von 1.286 px ändert das an der Aussage nichts, bei einer
  knappen Messung würde es das.
- Der Nachbar-Deckel von 16 bindet bei 79,6 Prozent der Kandidaten. Die
  Gegenprobe zeigt, dass er den Ball nicht ausschließt, aber die Varianten mit
  200 px Gatter sind dadurch effektiv 16-nächste-Nachbarn-Gatter und nicht
  Radius-Gatter.
- Acht Varianten sind eine grobe Rasterung, keine ausgereizte Parametrierung.
  Bei einem Abstand von 40 Metern zur Wahrheit ist das die richtige Tiefe.
- Der Selbsttest belegt, dass der Selektor einen glatt bewegten Ball findet. Er
  belegt den Stillstands-Term nicht: dort liegen die Varianten mit und ohne ihn
  bei 1,0 gegen 0,995.

---

## 9. Kosten

| Schritt | Laufzeit |
|---|---|
| Kandidaten-Dump über 5.400 Frames | 117,9 min |
| Acht Selektor-Varianten | rund 40 min |
| Diagnose | rund 6 min |

Der Dump reproduziert die Recall-Messung exakt (8.484.062 Kandidaten, Median
969,0 je Frame) und belegt damit, dass die Kette dieselbe ist. Er liegt unter
`/mnt/c/Users/robin/wbs_referenzmaterial/ball_selektor/` und nicht im Repo,
203 MB. Wer den Selektor erneut anfasst, braucht den Dump nicht neu zu bauen.
