# Attribution der Standbilder

Alle Bilder in diesem Verzeichnis sind Standbilder aus **SoccerTrack v2**.

- Quelle: SoccerTrack v2, Atom Scott, Ikuma Uchida, Kento Kuroda, Yufi Kim, Keisuke Fujii
- Projekt: https://atomscott.github.io/SoccerTrack-v2/
- Paper: https://arxiv.org/abs/2508.01802
- Lizenz der Daten: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/

## Änderungen gegenüber dem Original

| Datei | Quelle | Änderung |
|---|---|---|
| `01-overlay-tag.jpg` | Spiel 128058, 1. Halbzeit, Frame bei 10:14,96 | zeitlicher Auszug ab 10:00 über 15 s, neu kodiert, auf 1600 px Breite skaliert, Track-Boxen des CV-Laufs eingezeichnet |
| `02-overlay-nacht.jpg` | Spiel 117092, 1. Halbzeit, Frame bei 10:07,2 | wie oben |
| `03-feldmodell-zurueckprojiziert.jpg` | Spiel 128058, 1. Halbzeit, Frame bei 10:07,48 | wie oben, statt der Boxen ist das kanonische 105x68-Feldmodell mit der gefitteten Homographie ins Bild zurückprojiziert |
| `04-video-gegen-2d.jpg` | Spiel 128058, 1. Halbzeit, Frame bei 10:14,96 | wie oben, oben Fußpunkte der Detektionen, unten dieselben Positionen nach der Projektion in Meter |

Keine der Aufnahmen zeigt Spielernamen. Die CV-Tracks sind anonym und tragen
keine Verknüpfung zu einer Personen-ID.
