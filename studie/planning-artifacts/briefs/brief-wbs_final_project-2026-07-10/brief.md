---
title: "Product Brief: SquadVector"
status: final
created: 2026-07-10
updated: 2026-07-10
---

# Product Brief: SquadVector

**Zweck dieses Projekts:** Portfolio-Showcase für Bewerbungen. Es soll potenziellen Arbeitgebern in wenigen Minuten belegen, dass Robin Data-Science- und AI-Expertise besitzt und ein modernes, datengetriebenes Produkt end-to-end bauen kann. Adressaten sind bewusst beide Seiten: Fußball- und Sportdaten-Firmen und Vereine sowie allgemeine Data-Science- und AI-Arbeitgeber, bei denen Fußball nur die Domäne ist. Die Anwendung läuft zunächst rein lokal.

## Executive Summary

SquadVector ist eine webbasierte Scouting-Plattform, die frei verfügbare Fußballdaten aus mehreren Quellen zu einer Spieler-Datenbank zusammenführt und Data Science darüber legt: positionsbasierte Ähnlichkeitssuche mit entdeckten Unterrollen, ein eigenes Spieler-Rating, Heatmaps, Radar-Vergleiche, Marktwert und Biografie, dazu experimentelle Modelle für Transferpassung und Spielprognose. Der Kern ist Tiefe. Nicht "hier sind Statistiken", sondern "hier ist Analyse, die abbildet, wie eine moderne Scouting-Abteilung denkt".

Als Showcase funktioniert das gerade deshalb, weil die Daten zwar frei sind, aber über viele Quellen verstreut liegen und keinen gemeinsamen Schlüssel haben. Wer das glaubwürdig baut, zeigt die ganze Kette: von unsauberer Multi-Quellen-Beschaffung über Entity Resolution und Feature Engineering bis zu klassischem und Deep-Learning-basiertem Machine Learning, einem Computer-Vision-Modul für die Videoanalyse und einem fertigen, interaktiven Produkt. Genau diese Tiefe will ein Fachgutachter sehen. Mit reinen Lebenslauf-Stichpunkten ist sie nicht belegbar.

Ehrliche Einordnung der Datenlage: Das Projekt zieht Daten aus vielen Quellen und nimmt je Datenpunkt die Quelle mit der besten Abdeckung. Transfermarkt, FBref, Understat, StatsBomb, ClubElo und weitere haben unterschiedliche Stärken, keine deckt allein alles ab. Welche Quellen und Felder am Ende tragen, entscheidet die Daten-Inventur anhand echter Coverage, nicht eine Vorfestlegung. Eine bekannte Einschränkung: FBrefs Advanced-Statistiken sind seit Januar 2026 entfernt, das verschiebt Gewicht auf andere Quellen. Ein eingefrorener historischer Dump bleibt eine Option unter mehreren. Die volle Recherche mit Quellen und Risiken liegt in `docs/datenquellen-recherche.md`.

## Das Problem

Zwei Ebenen, weil das Projekt zwei Dinge gleichzeitig sein muss.

Produktseite: Scouting unterhalb der Topklubs ist noch stark Bauchgefühl und Zettelwirtschaft. Vereine und Scouts der unteren Ligen haben nicht die Datenwerkzeuge der großen Klubs. Spieler fair zu vergleichen, positions- und rollengerecht, einzuschätzen, ob einer zum Verein passt, das Transferrisiko abzuwägen: all das passiert manuell oder gar nicht.

Showcase-Seite: Ein Lebenslauf behauptet DS/AI-Expertise. Ein Hiring Manager kann das aus Stichpunkten nicht überprüfen. Er braucht ein echtes, nicht-triviales Projekt mit echten unsauberen Daten und echten Modellen, präsentiert als Produkt, nicht als Notebook.

## Die Lösung

Eine Plattform, zwei Schichten. Ein Python-Backend für Daten und ML (FastAPI) über einem eingefrorenen, reproduzierbaren Datensatz und ein modernes React-Frontend, das sich wie ein echtes SaaS-Werkzeug anfühlt.

Der Nutzer wählt einen Spieler und sieht Leistungshistorie, ein rollenbewusstes Rating, Radar- und Heatmap-Vergleiche, Marktwert und Biografie, eine Liste wirklich ähnlicher Spieler, gefiltert nach Position und entdeckter Unterrolle, sowie experimentelle Panels für Transferpassung und Spielausblick. Vereine können ein Profil hinterlegen, das Tool bewertet dann, wie gut ein Spieler zu ihnen passt. Das ist der Gedanke hinter Schalkes "Stats Libuda" und dem DNA-Score, übertragen auf frei verfügbare Daten.

Neben der Spieler-Sicht gibt es ein Match-Center, eine vollwertige Detailseite je Spiel nach Sofascore-Vorbild: Ergebnisse und Statistiken, die Event-Timeline mit Toren, Karten und Ein- und Auswechslungen, Spielmomentum, voraussichtliche und reale Aufstellungen, Spieler-Scores pro Spiel und Wetterdaten zum Anpfiff. Für kommende Partien liefert das eigene ML-Modell eine Vorhersage im Stil von Forebet: Wahrscheinlichkeiten für Sieg, Unentschieden und Niederlage, ein vorhergesagtes Ergebnis und eine Empfehlung. Die Vorhersagen lassen sich gegen historische Buchmacherquoten benchmarken, was die Güte des Modells ehrlich messbar macht.

## Was es besonders macht

Ehrlich: Als Portfolio-Stück ist der Vorteil kein Geschäfts-Burggraben, sondern die demonstrierte Kombination, die die meisten Projekte auslassen. Der Schwerpunkt liegt auf Machine Learning, Deep Learning und Computer Vision.

→ ML und Deep Learning in der Tiefe: unüberwachte Rollenentdeckung per Clustering, die "nicht jeder Sechser ist ein Abräumer" beantwortet und Unterrollen benennt, die ein Scout wiedererkennt. Dazu Ähnlichkeits-Embeddings für die Spielersuche, ein validiertes Rating und Modelle für Transferpassung und Prognose.
→ Computer Vision als eigenes Aushängeschild: aus einem einzelnen Kameravideo Spielstatistiken ziehen, mit Erkennung, Tracking und Feldkalibrierung. Der technisch anspruchsvollste Teil des Projekts.
→ Echte Entity Resolution über Quellen ohne gemeinsamen Schlüssel. Die unglamouröse Arbeit, die ein System von einer Spielerei trennt.
→ Validierte Ergebnisse und Produkt-Politur. Gegen professionelle Ratings und bekannte Vergleichsspieler geprüft, interaktiv und responsiv, sieht aus wie etwas, das eine Firma ausliefern würde.

Die Fußball-Domänentiefe und das ML-, Deep-Learning- und Computer-Vision-Handwerk bedienen zusammen genau die beiden Publikumsseiten aus dem Zweck.

## Für wen

Showcase-Publikum (der eigentliche Zweck): Hiring Manager und technische Gutachter bei Sportdaten-Firmen und Vereinen sowie bei allgemeinen DS/AI-Arbeitgebern. Erfolg heißt, sie gehen überzeugt raus.

Produkt-Nutzer (die Geschichte, die das Produkt erzählt): Scouts und Analysten bei Vereinen, vor allem unterhalb der Topliga, die positionsgerechten Vergleich, Passungsbewertung und Transferrisiko-Signale brauchen und keine eigene Datenabteilung haben.

## Umfang

Robin will den vollen Funktionsumfang, der Aufwand ist bewusst kein Kürzungskriterium. "Umfang" heißt hier Baureihenfolge und Grenzen der lokalen Version, nicht Feature-Streichung. Die Reihenfolge ist so gewählt, dass früh etwas Vorzeigbares steht und die Tiefe darauf gestapelt wird.

Enthalten, in sinnvoller Baureihenfolge:
0. Daten-Inventur: Scraper gegen die Top-5-Ligen Europas plus sinnvoll verwertbare deutsche Ligen laufen lassen, katalogisieren, was ankommt, den ID-Mapping-Sockel bauen. Die konkrete Feldauswahl fällt hier, nicht vorab.
1. Spieler-Datenbank mit Leistungsdaten, Marktwert und Soft-Facts.
2. Positionsbasierte Similar-Player-Suche mit entdeckten Unterrollen per Clustering.
3. Eigenes Spieler-Rating, gegen Profi-Ratings validiert.
4. Radar-Charts und Heatmaps mit Vergleich.
5. Modernes SaaS-Frontend über allem.
6. Transfer-Fit- bzw. Vereins-DNA-Score und Transferbewertung.
7. Match-Center nach Sofascore-Vorbild, dazu die ML-Spielvorhersage für kommende Partien im Forebet-Stil, beides wie in der Lösung beschrieben.
8. Next-Match-Forecast auf Spielerebene, ehrlich als Verteilung mit Unsicherheit.
9. News-NLP als separates Signal, bewusst nicht rating-tragend.
10. Computer-Vision-Modul: Spielstatistiken aus einem einzelnen Kameravideo, mit Erkennung, Tracking und Feldkalibrierung.

Nicht in dieser lokalen Version, bewusst der Vision zugeordnet: echtes Hosting, Multi-Tenant-Accounts und Login-Infrastruktur, Live-Produktiv-Datenpipelines sowie die Lizenz- und Datenschutzklärung für kommerzielle Nutzung.

Datenrealität als Leitplanke: Die reichen Analytics leben von den Big-5, der deutsche Unterbau ist datenärmer (kein Understat, dünneres ID-Mapping, manuelles Liga-Mapping je Quelle). Das größte technische Risiko ist das quellenübergreifende ID-Mapping, es kommt deshalb bewusst als Sockel zuerst. Details in `docs/datenquellen-recherche.md`.

## Vision

Wenn es über den Showcase hinauswächst: ein bezahlbares Scouting-Werkzeug für Vereine der 4. bis 6. Liga, die sich keine Enterprise-Datenabteilung leisten können. Sie hinterlegen ihr Profil, das Tool bewertet Kaderkandidaten nach Passung und Transferrisiko, ergänzt um die experimentelle Videoauswertung, mit der sich aus einem einzelnen Kameravideo eigene Statistiken ziehen lassen. Der Weg dahin ist in der Rechts- und Datendoku bereits vorgezeichnet, der kommerzielle Ausbau bräuchte eine Lizenz- und Datenschutzklärung.
