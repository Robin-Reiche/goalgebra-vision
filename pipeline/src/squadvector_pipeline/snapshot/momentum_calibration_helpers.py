"""Korrelations-Primitive fuer den Momentum-Güte-Lauf (Story 10.3).

Bewusst ohne numpy/scipy (kleine n, keine neue Abhaengigkeit): Pearson und
Spearman auf Python-Listen plus die Vorzeichen-Uebereinstimmung. Eigenes Modul,
damit die Primitive testbar sind, ohne die DuckDB-Phase zu laden.
"""

from __future__ import annotations

import math


def pearson(xs: list[float], ys: list[float]) -> float:
    """Pearson-Korrelation; nan bei zu wenig Punkten oder Nullvarianz."""
    n = len(xs)
    if n < 2 or n != len(ys):
        return float("nan")
    mx = sum(xs) / n
    my = sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx <= 0.0 or syy <= 0.0:
        return float("nan")
    return sxy / math.sqrt(sxx * syy)


def _raenge(werte: list[float]) -> list[float]:
    """Mittelrang je Wert (Ties bekommen den Durchschnittsrang)."""
    geordnet = sorted(range(len(werte)), key=lambda i: werte[i])
    raenge = [0.0] * len(werte)
    i = 0
    while i < len(geordnet):
        j = i
        while j + 1 < len(geordnet) and werte[geordnet[j + 1]] == werte[geordnet[i]]:
            j += 1
        mittel = (i + j) / 2.0 + 1.0  # 1-basiert
        for k in range(i, j + 1):
            raenge[geordnet[k]] = mittel
        i = j + 1
    return raenge


def spearman(xs: list[float], ys: list[float]) -> float:
    """Spearman-Rangkorrelation: Pearson auf den Raengen."""
    if len(xs) < 2 or len(xs) != len(ys):
        return float("nan")
    return pearson(_raenge(xs), _raenge(ys))


def _vorzeichen(wert: float) -> int:
    if wert > 0:
        return 1
    if wert < 0:
        return -1
    return 0


def vorzeichen_uebereinstimmung(xs: list[float], ys: list[float]) -> float:
    """Anteil der Minuten mit gleichem Vorzeichen (0 zaehlt als eigene Klasse)."""
    if not xs or len(xs) != len(ys):
        return float("nan")
    treffer = sum(1 for x, y in zip(xs, ys) if _vorzeichen(x) == _vorzeichen(y))
    return treffer / len(xs)
