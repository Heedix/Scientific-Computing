"""Vergleiche AP-Konfigurationen über eine gemeinsame Zielfunktion."""

from dataclasses import dataclass
from itertools import combinations
from math import comb, isfinite

import numpy as np

from .propagation import strongest_signal


@dataclass(frozen=True)
class Objective:
    threshold_dbm: float = -67.0
    ap_cost: float = 0.045
    min_signal_weight: float = 0.02

    def __post_init__(self):
        if not all(map(isfinite, (self.threshold_dbm, self.ap_cost, self.min_signal_weight))):
            raise ValueError("Zielparameter müssen endlich sein.")
        if self.ap_cost < 0 or self.min_signal_weight < 0:
            raise ValueError("AP-Kosten und Gewicht der minimalen Signalstärke müssen nichtnegativ sein.")


@dataclass(frozen=True)
class Configuration:
    selection: tuple[int, ...]
    coverage: float
    weighted_coverage: float
    weakest_dbm: float
    score: float


def configuration_order(result):
    return -result.score, len(result.selection), result.selection


class Scoring:
    def __init__(self, signals, weights, objective):
        self.signals = signals
        self.weights = weights
        self.total_weight = weights.sum()
        self.objective = objective

    def evaluate(self, selection, combined=None):
        if combined is None:
            combined = strongest_signal(self.signals, selection)
        covered = combined >= self.objective.threshold_dbm
        weighted_coverage = self.weights[covered].sum() / self.total_weight
        weakest = combined.min()
        score = (
            weighted_coverage
            + self.objective.min_signal_weight * (weakest - self.objective.threshold_dbm) / 10
            - self.objective.ap_cost * len(selection)
        )
        return Configuration(selection, float(covered.mean()), float(weighted_coverage), float(weakest), float(score))


@dataclass(frozen=True)
class SearchResult:
    by_count: dict[int, Configuration]
    evaluations: int

    @property
    def best(self):
        return min(self.by_count.values(), key=configuration_order)


def _validate_budget(candidate_count, max_aps):
    if not 1 <= max_aps <= candidate_count:
        raise ValueError("Das AP-Budget muss zwischen 1 und der Anzahl der Kandidaten liegen.")


def exhaustive(scoring, max_aps, rank=0, size=1):
    """Jeder Rank bekommt eigene Präfixe. Alle Kombinationen erscheinen genau einmal."""
    candidate_count = len(scoring.signals)
    _validate_budget(candidate_count, max_aps)
    best = {}
    evaluations = 0
    for count in range(1, max_aps + 1):
        # Längere Restmengen enthalten mehr Kombinationen. Verteile große
        # Präfixe im Zickzack über die Ranks, damit beide Enden zusammenfallen.
        for first in range(candidate_count - count + 1):
            block, offset = divmod(first, size)
            owner = offset if block % 2 == 0 else size - 1 - offset
            if owner != rank:
                continue
            evaluations += comb(candidate_count - first - 1, count - 1)
            for rest in combinations(range(first + 1, candidate_count), count - 1):
                result = scoring.evaluate((first, *rest))
                if count not in best or configuration_order(result) < configuration_order(best[count]):
                    best[count] = result
    return SearchResult(best, evaluations)


def merge_searches(results):
    best = {}
    for result in results:
        for count, candidate in result.by_count.items():
            if count not in best or configuration_order(candidate) < configuration_order(best[count]):
                best[count] = candidate
    return SearchResult(best, sum(result.evaluations for result in results))


def greedy(scoring, max_aps):
    """Erweitert die aktuelle Konfiguration um den jeweils besten Kandidaten."""
    candidate_count = len(scoring.signals)
    _validate_budget(candidate_count, max_aps)
    chosen = ()
    combined = np.full(scoring.signals.shape[1], -np.inf)
    best = {}
    evaluations = 0
    for count in range(1, max_aps + 1):
        best[count] = min(
            (scoring.evaluate(tuple(sorted((*chosen, index))), np.maximum(combined, signal))
             for index, signal in enumerate(scoring.signals) if index not in chosen),
            key=configuration_order,
        )
        evaluations += candidate_count - len(chosen)
        chosen = best[count].selection
        combined = strongest_signal(scoring.signals, chosen)
    return SearchResult(best, evaluations)
