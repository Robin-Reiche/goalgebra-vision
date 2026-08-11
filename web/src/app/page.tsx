import { redirect } from "next/navigation";

// Root leitet auf den Befund der Studie: das Projekt beantwortet eine Frage,
// und die Antwort ist der Einstieg. Der frühere match-first-Start auf /spiele
// gilt nicht mehr, seit Scout- und Forecast-Umfang gestrichen sind
// (planning-artifacts/sprint-change-proposal-2026-07-30.md).
export default function Home() {
  redirect("/machbarkeitsstudie");
}
