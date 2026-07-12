"use client";

import { useQuery } from "@tanstack/react-query";

import type { components } from "./types.gen";
import { fetchApi } from "./use-data";

export type GamesResponse = components["schemas"]["GamesResponse"];
export type GamesGroup = components["schemas"]["GamesGroup"];
export type GameRow = components["schemas"]["GameRow"];
export type GameStatus = GameRow["status"];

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
