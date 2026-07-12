import { redirect } from "next/navigation";

// Root leitet match-first auf die Spielübersicht (IA: App-Start ist /spiele).
export default function Home() {
  redirect("/spiele");
}
