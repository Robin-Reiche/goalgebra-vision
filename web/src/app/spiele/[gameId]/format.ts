// Gemeinsame Anzeige-Formate des Spieldetails (Spielkopf und Details-Tab).

/** ISO-Datum (YYYY-MM-DD) als deutsches Datum, ohne Zeitzonen-Umweg. */
export function formatDatum(iso: string): string {
  const [jahr, monat, tag] = iso.split("-");
  return tag && monat && jahr ? `${tag}.${monat}.${jahr}` : iso;
}
