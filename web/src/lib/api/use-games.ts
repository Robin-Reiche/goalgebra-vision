"use client";

import { useQuery } from "@tanstack/react-query";

import type { components } from "./types.gen";
import { fetchApi } from "./use-data";

export type GamesResponse = components["schemas"]["GamesResponse"];
export type GamesGroup = components["schemas"]["GamesGroup"];
export type GameRow = components["schemas"]["GameRow"];
export type GameStatus = GameRow["status"];
export type GameDetailResponse = components["schemas"]["GameDetailResponse"];
export type GameDetailData = components["schemas"]["GameDetailData"];
export type GameWeather = components["schemas"]["GameWeather"];
export type H2hEntry = components["schemas"]["H2hEntry"];
export type TeamForm = components["schemas"]["TeamForm"];
export type FormAusgang = components["schemas"]["FormEntry"]["ausgang"];
export type StatistikenSlot = components["schemas"]["StatistikenSlot"];
export type StatsPeriode = components["schemas"]["StatsPeriode"];
export type StatsKategorie = components["schemas"]["StatsKategorie"];
export type StatsPeriodeName = StatsPeriode["periode"];
export type TimelineSlot = components["schemas"]["TimelineSlot"];
export type TimelineEvent = components["schemas"]["TimelineEvent"];
export type SpielerRef = components["schemas"]["SpielerRef"];
export type MomentumData = components["schemas"]["MomentumData"];
export type MomentumTor = components["schemas"]["MomentumTor"];
export type AufstellungenSlot = components["schemas"]["AufstellungenSlot"];
export type AufstellungenData = components["schemas"]["AufstellungenData"];
export type AufstellungSpieler = components["schemas"]["AufstellungSpieler"];
export type BankSpieler = components["schemas"]["BankSpieler"];

/**
 * Tagesliste eines Europe/Berlin-Kalendertages (Story 2.1). Status und
 * Spielminute kommen ausschließlich aus der Response (datenstand-first),
 * nie aus der Systemuhr.
 */
export function useGames(date: string) {
  return useQuery({
    queryKey: ["games", date],
    queryFn: () => fetchApi<GamesResponse>(`/api/games?date=${date}`),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

/**
 * Spieldetail (Story 2.2): Spielkopf, Wetter, H2H, Form und die typisierten
 * Panel-Slots der Tabs. Eine unbekannte ID antwortet als 404 problem+json,
 * fetchApi wirft dann die deutsche detail-Meldung.
 */
export function useGameDetail(gameId: string) {
  return useQuery({
    queryKey: ["games", "detail", gameId],
    queryFn: () =>
      fetchApi<GameDetailResponse>(`/api/games/${encodeURIComponent(gameId)}`),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}
