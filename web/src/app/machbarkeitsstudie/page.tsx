import type { Metadata } from "next";
import Link from "next/link";

import { Abschnitt, Belegtabelle, Figur, Kennzahl, Vorbehalt } from "./befund-bausteine";

export const metadata: Metadata = { title: "Machbarkeitsstudie" };

/* Ergebnis-Seite der Studie. Statisch und ohne Datenabruf: sie muss auf einer
 * frischen Kopie des Repos lesbar sein, auch ohne laufende API und ohne die
 * lokalen Analysen, aus denen die Bilder stammen.
 *
 * Jede Zahl auf dieser Seite trägt ihre Messbasis und ihre Fundstelle. Das ist
 * keine Formsache: die Studie kritisiert Scheinpräzision, und eine Ergebnis-
 * Seite ohne Messbasis wäre genau das. */

const ERKENNUNG: { aussage: string; zahl: string; basis: string }[] = [
  {
    aussage: "Präzision der Personen-Erkennung je Bild",
    zahl: "0,69",
    basis: "gegen 317.865 annotierte Instanzen, 10 Minuten Referenzvideo, Muss-Schwelle 0,60",
  },
  {
    aussage: "Recall der Personen-Erkennung je Bild",
    zahl: "0,66",
    basis: "dieselbe Messung, Muss-Schwelle 0,55",
  },
  {
    aussage: "Markierungen je Bild im Tages-Klipp, überbrückt",
    zahl: "25",
    basis: "Median über 375 Bilder, Bezugsgröße 22 Feldspieler, Venue 128058",
  },
  {
    aussage: "Spanne der Markierungen je Bild über zehn Venues, roh",
    zahl: "8 bis 24",
    basis: "je ein Klipp von 30 s ab Minute 10, vier Videoformate, acht Venues bei 19 oder mehr",
  },
  {
    aussage: "Wechselrate der Markierungen je sichtbarer Box, überbrückt",
    zahl: "0,5 bis 2,0 %",
    basis: "zehn Venues, Halte-Fenster 1,0 s. Roh liegt sie bei 2,1 bis 10,2 Prozent.",
  },
];

const IDENTITAET: { aussage: string; zahl: string; basis: string }[] = [
  {
    aussage: "Dauer, die eine Identität am Stück hält",
    zahl: "0,16 s",
    basis: "Median über 8.431 Fragmente, 15.000 Bilder, 23 annotierte Spieler",
  },
  {
    aussage: "Fragmente, in die 23 Spieler zerfallen",
    zahl: "8.431",
    basis: "zehn Minuten Referenzvideo. Bei perfekter Verfolgung wären es 23.",
  },
  {
    aussage: "Anteil der Spielzeit, über den eine Identität gehalten wird",
    zahl: "46 %",
    basis: "Tages-Klipp, Belastbarkeitsschwelle 85 %. Auf dem Referenzvideo sind es 7,6 %.",
  },
];

const GEOMETRIE: { aussage: string; zahl: string; basis: string }[] = [
  {
    aussage: "Reprojektionsfehler auf den eigenen Passpunkten",
    zahl: "0,82 m",
    basis: "22 Korrespondenzen, die den Fit selbst erzeugt haben",
  },
  {
    aussage: "Positionsfehler gegen unabhängige Punkte",
    zahl: "13,47 m",
    basis: "Median gegen 11.880 annotierte Punkte, kein Paar am Fit beteiligt",
  },
  {
    aussage: "Derselbe Fehler bei fehlerfreier Registrierung",
    zahl: "0,67 m",
    basis: "gleiches Video, gleiche Architektur, Passpunkte aus der Annotation",
  },
  {
    aussage: "Stauchung der Feldbreite durch die Projektion",
    zahl: "Faktor 2,88",
    basis: "Regression gegen dieselben 11.880 Punkte, richtig wäre 1,0",
  },
];

const VERWEIGERT: { aussage: string; zahl: string; basis: string }[] = [
  {
    aussage: "Ballbesitz, Pässe und Schüsse je Team",
    zahl: "keine Zahl",
    basis: "für die Ball-Erkennung dieses Laufs liegt keine belegte Genauigkeit vor",
  },
  {
    aussage: "Fragmente, die Distanz und Geschwindigkeiten ausliefern",
    zahl: "17 von 56",
    basis: "Belastbarkeitsschwelle 85 % Abdeckung, gesamt erreicht 46 %",
  },
  {
    aussage: "Kalibrierungen, die als belastbar gelten",
    zahl: "keine",
    basis: "seit dem 2. August gibt ein Fehler auf den eigenen Passpunkten sie nicht frei",
  },
  {
    aussage: "Erkannte Pässe von 100 annotierten",
    zahl: "3",
    basis: "alle drei richtig, die Präzision von 1,00 steht deshalb auf drei Ereignissen",
  },
  {
    aussage: "Erkannte Schüsse von 8 annotierten",
    zahl: "0",
    basis: "eine Präzision lässt sich daraus nicht angeben",
  },
  {
    aussage: "Schriftlich dokumentierte Grenzen mit Fundstelle",
    zahl: "94",
    basis: "Stand des Ledgers, aus der Triage vom 29. Juli waren 4 von 62 baubar",
  },
];

export default function MachbarkeitsstudiePage() {
  return (
    <div className="mx-auto max-w-[60rem]">
      <p className="text-label-micro uppercase text-text-muted">
        Goalgebra Vision · Praktikumsstrang
      </p>
      <h1 className="mt-s2 text-heading-entity">
        Kann man aus einem einzelnen Spielvideo belastbare Statistiken gewinnen?
      </h1>
      <p className="mt-s4 max-w-[46rem] text-body text-text-secondary">
        Diese Anwendung ist kein Produkt, sondern der Nachweis zu genau dieser Frage.
        Sie nimmt ein Video einer festen, erhöhten Weitwinkel-Kamera, erkennt die
        Personen darauf, verfolgt sie über die Zeit und rechnet ihre Positionen in
        Meter auf dem Spielfeld um. Die Antwort steht darunter, und die Anwendung
        zeigt sie, statt sie zu behaupten.
      </p>

      <Abschnitt titel="Die Antwort" spitzmarke="Ergebnis">
        <p className="max-w-[46rem] text-body text-text-primary">
          Das Erkennen gelingt. Das Wiedererkennen und das Messen nicht. Der
          Detektor findet die Personen auf einem einzelnen Bild zuverlässig, und
          mit einer Lücken-Überbrückung liegt ein ruhiges Overlay über dem Video.
          Zwei Schritte weiter reißt die Kette gleich zweimal: eine Identität hält
          im Median nur den Bruchteil einer Sekunde, und die Abbildung vom Bild
          auf das Spielfeld liegt um mehr als dreizehn Meter daneben. Damit ist
          jede Distanz, jede Geschwindigkeit und jede Heatmap ohne Aussage.
        </p>
        <div className="grid gap-s5 sm:grid-cols-3">
          <Kennzahl
            wert="0,69"
            label="Präzision der Erkennung je Bild"
            basis="gegen 317.865 annotierte Instanzen, bei einem Recall von 0,66. Das ist der Teil, der trägt."
            ton="traegt"
          />
          <Kennzahl
            wert="0,16"
            einheit="s"
            label="Dauer, die eine Identität am Stück hält"
            basis="Median über 8.431 Fragmente, in die 23 annotierte Spieler zerfallen."
            ton="traegt-nicht"
          />
          <Kennzahl
            wert="13,47"
            einheit="m"
            label="Positionsfehler auf dem Spielfeld, Median"
            basis="11.880 unabhängig annotierte Punkte. Das Spielfeld ist 68 m breit, der Strafraum 40 m."
            ton="traegt-nicht"
          />
        </div>
      </Abschnitt>

      <Abschnitt titel="Was trägt: die Erkennung je Bild" spitzmarke="Belegt" ton="traegt">
        <Figur
          quelle="/studie-bilder/01-overlay-tag.jpg"
          alt="Panorama-Aufnahme eines Fußballplatzes bei Tageslicht, auf den Spielern liegen rechteckige Markierungen der automatischen Erkennung"
          breite={1600}
          hoehe={421}
          prioritaet
          titel="Ein Bild aus dem Tages-Klipp mit den Markierungen des Laufs. Zwei Farben unterscheiden die beiden Farbgruppen der Trikots."
          hinweis="Wo eine Markierung gezeichnet wird, sitzt sie eng auf einer Person. Was das Bild nicht zeigt: ob jede Markierung über die Zeit dieselbe Person behält. Genau das ist der nächste Abschnitt."
        />
        <Belegtabelle belege={ERKENNUNG} />
        <Vorbehalt titel="Was diese Zahlen nicht sind">
          <p>
            Präzision und Recall sind gegen eine Annotation gemessen, die
            Markierungen je Bild und die Wechselrate nicht. Für die zehn Klippe
            der Venue-Spanne existiert keine Ground Truth, dort ist gegen die
            erwartete Personenzahl und gegen die zeitliche Stabilität gezählt.
          </p>
          <p>
            Die Bezugsgröße 22 sind zwei mal elf Feldspieler. Sie ist keine
            Obergrenze: der Detektor sieht Schiedsrichter, Betreuer und
            Auswechselbank mit, und er kennt keine Rollen. Ein Linienrichter
            bekommt deshalb dieselbe Team-Farbe wie ein Spieler.
          </p>
          <p>
            Die annotierten 0,69 und 0,66 stammen von einem einzigen Venue, und
            zwar von dem schwierigsten der zehn, einem Nachtspiel unter Flutlicht.
            Für die vierzehn Dateien im häufigsten Format liegt keine Annotation
            vor.
          </p>
        </Vorbehalt>
      </Abschnitt>

      <Abschnitt
        titel="Was nicht trägt: die Identität über die Zeit"
        spitzmarke="Belegt"
        ton="traegt-nicht"
      >
        <p className="max-w-[46rem] text-body text-text-secondary">
          Eine Statistik je Spieler setzt voraus, dass die Anwendung denselben
          Spieler über Minuten wiedererkennt. Genau das gelingt nicht. Die 23
          annotierten Spieler des Referenzvideos zerfallen über zehn Minuten in
          8.431 Fragmente, und ein Fragment hält im Median vier Bilder. Das
          Overlay wirkt ruhig, weil eine verlorene Markierung bis zu eine Sekunde
          gehalten wird, aber hinter der ruhigen Fläche wechseln die Identitäten.
        </p>
        <Belegtabelle belege={IDENTITAET} />
        <p className="max-w-[46rem] text-body text-text-secondary">
          Deshalb liefert die Anwendung Distanz, Geschwindigkeiten und Sprints nur
          für die wenigen Fragmente aus, die lang genug halten, und für alle
          übrigen einen erklärten Leerplatz statt einer Zahl.
        </p>
      </Abschnitt>

      <Abschnitt titel="Was nicht trägt: die Geometrie" spitzmarke="Belegt" ton="traegt-nicht">
        <Figur
          quelle="/studie-bilder/04-video-gegen-2d.jpg"
          alt="Oben dieselbe Panorama-Aufnahme mit Punkten an den Füßen der Spieler, unten ein schematisches Spielfeld, auf dem dieselben Positionen dicht beieinander liegen"
          breite={1600}
          hoehe={1467}
          titel="Oben die Fußpunkte im Bild, unten dieselben Positionen nach der Umrechnung in Meter. Beide zeigen denselben Augenblick."
          hinweis="Im Video verteilen sich die Spieler über das halbe Feld, in der Umrechnung drängen sie sich auf einem Streifen von 32 Metern der 68 Meter breiten Fläche. Die Umrechnung staucht, sie verschiebt nicht."
        />
        <Figur
          quelle="/studie-bilder/03-feldmodell-zurueckprojiziert.jpg"
          alt="Dieselbe Panorama-Aufnahme, darüber ein rotes Drahtmodell eines Spielfelds, dessen Linien deutlich neben den tatsächlich gemalten Linien liegen"
          breite={1600}
          hoehe={421}
          titel="Die Gegenprobe: das kanonische Spielfeld von 105 mal 68 Metern, mit derselben Abbildung zurück in das Bild gerechnet."
          hinweis="Läge die Kalibrierung richtig, deckte sich das rote Modell mit den gemalten Linien. Stattdessen liegen Mittelkreis und Strafräume auf freier Fläche und die Feldecken im Baumbestand. Die nahe Seitenlinie verortet das Modell 440 Bildzeilen zu tief."
        />
        <Belegtabelle belege={GEOMETRIE} />
        <p className="max-w-[46rem] text-body text-text-secondary">
          Die dritte Zeile ist der eigentliche Befund. Nimmt man dasselbe Video und
          dieselbe Rechenarchitektur und ersetzt nur die Passpunkte durch geprüfte,
          fällt der Fehler von 13,47 auf 0,67 Meter. Das Modell ist also richtig
          gewählt, es scheitert allein daran, seine Passpunkte im Bild zu finden.
          Die Ursache liegt in einer Annahme der Methode: sie sucht Schnittpunkte
          gerader Linien, das Material ist aber ein aus mehreren Kameras
          zusammengesetztes Panorama, in dem die Feldlinien Kurven sind.
        </p>
      </Abschnitt>

      <Abschnitt titel="Was die Anwendung deshalb verweigert" spitzmarke="Datenehrlichkeit">
        <p className="max-w-[46rem] text-body text-text-secondary">
          Die Anwendung füllt keine Lücke mit einer Null und rundet keine
          Unsicherheit weg. Wo die Güte einer Zahl nicht belegt ist, liefert sie
          die Zahl nicht aus, sondern den deutschen Grund dafür. Das ist die
          Kernentscheidung des Projekts und im laufenden Betrieb nachprüfbar.
        </p>
        <Belegtabelle belege={VERWEIGERT} zahlKopf="Stand" />
        <p className="max-w-[46rem] text-body text-text-secondary">
          Der letzte Punkt ist am 2. August dazugekommen. Der Reprojektionsfehler,
          den die Anwendung als Güte anzeigt, ist über genau die Passpunkte
          gerechnet, die die Kalibrierung erzeugt haben. Er kann beliebig klein
          sein, ohne dass die Abbildung stimmt, und gibt die Kalibrierung seitdem
          nicht mehr frei.
        </p>
      </Abschnitt>

      <Abschnitt titel="Grenzen dieser Aussagen" spitzmarke="Vorbehalte">
        <Vorbehalt titel="Woran diese Seite gemessen ist">
          <p>
            Alle metrischen Zahlen stammen von einem einzigen Venue, dem
            Referenzvideo mit unabhängiger Annotation. Ob die Abbildung auf den
            übrigen neun Venues ähnlich danebenliegt, ist nicht gemessen.
          </p>
          <p>
            Die 0,67 Meter sind eine Obergrenze, keine Vorhersage. Sie entstehen
            mit Passpunkten aus der Annotation, und ein Nutzervideo trägt keine
            Annotation.
          </p>
          <p>
            Der Vergleich zweier Venues trennt nie eine einzelne Ursache: sie
            unterscheiden sich zugleich in Licht, Rasenzustand, Kameraabstand und
            Auflösung.
          </p>
        </Vorbehalt>
        <Figur
          quelle="/studie-bilder/02-overlay-nacht.jpg"
          alt="Nächtliche Panorama-Aufnahme eines Fußballplatzes unter Flutlicht, mit Markierungen auf einigen Spielern"
          breite={1600}
          hoehe={794}
          titel="Derselbe Lauf auf einem Flutlichtspiel. Die Erkennung findet 18 statt 25 Markierungen je Bild, das Flackern steigt von 0,9 auf 2,3 Prozent."
          hinweis="Ein Teil der Markierungen liegt hier auf Zuschauern am Seitenrand. Der Ball wird nur in 6,1 Prozent der Bilder gefunden, gegen 99,7 Prozent am Tag. Der Unterschied ist belegt, seine Ursache nicht: Licht und Rasenzustand ändern sich gemeinsam."
        />
      </Abschnitt>

      <Abschnitt titel="Selbst nachvollziehen" spitzmarke="Der Pfad">
        <p className="max-w-[46rem] text-body text-text-secondary">
          Der vollständige Weg ist bedienbar. Über die Video-Analyse lädt man ein
          eigenes Video hoch, bekommt vor der teuren Auswertung einen schnellen
          Eignungs-Check, verfolgt den Lauf mit Phase und Fortschritt und sieht
          danach Kennzahlen, Heatmaps, das Video mit Overlay und die 2D-Ansicht.
          Ein Klipp von fünfzehn Sekunden braucht auf einer RTX A2000 rund vier
          Minuten.
        </p>
        <p>
          <Link
            href="/video-analyse"
            className="text-body text-accent-text hover:underline"
          >
            Zur Video-Analyse
          </Link>
        </p>
      </Abschnitt>

      <section className="mt-s7 border-t border-hairline pt-s6">
        <h2 className="text-heading-panel">Fundstellen</h2>
        <ul className="mt-s4 flex flex-col gap-s2 text-meta text-text-muted">
          <li>
            These der Studie:{" "}
            <span className="num">
              planning-artifacts/sprint-change-proposal-2026-07-30.md
            </span>
          </li>
          <li>
            Erkennung über zehn Venues:{" "}
            <span className="num">implementation-artifacts/formatspanne-detektor.md</span>
          </li>
          <li>
            Stabilität des Overlays:{" "}
            <span className="num">
              implementation-artifacts/befund-overlay-tragfaehigkeit-2026-07-29.md
            </span>
          </li>
          <li>
            Positionsfehler und Stauchung:{" "}
            <span className="num">
              implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md
            </span>
          </li>
          <li>
            Ursache im Linien-Fit:{" "}
            <span className="num">
              implementation-artifacts/befund-linien-fit-lokalisiert-2026-08-02.md
            </span>
          </li>
        </ul>
        <p className="mt-s5 text-meta text-text-muted">
          Bildmaterial: SoccerTrack v2 von Atom Scott, Ikuma Uchida, Kento Kuroda,
          Yufi Kim und Keisuke Fujii, lizenziert unter{" "}
          <a
            href="https://creativecommons.org/licenses/by/4.0/"
            className="text-accent-text hover:underline"
          >
            CC BY 4.0
          </a>
          . Die Standbilder sind zeitlich ausgeschnitten, neu kodiert, skaliert und
          mit den Markierungen des Laufs versehen. Änderungen je Bild in{" "}
          <span className="num">public/studie-bilder/ATTRIBUTION.md</span>.
        </p>
      </section>
    </div>
  );
}
