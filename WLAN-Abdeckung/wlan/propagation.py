"""Deterministische Modelle für den direkten Ausbreitungspfad."""

from dataclasses import dataclass

import numpy as np

from .floorplan import BANDS, EPS


LIGHT_SPEED_M_S = 299_792_458
REFERENCE_M = 1.0
MODEL_NAMES = ("FSPL", "Log-Distance", "Multi-Wall")


@dataclass(frozen=True)
class Model:
    name: str
    exponent: float = 2.4
    wall_scale: float = 1.0
    offset_db: float = 0.0

    def __post_init__(self):
        if self.name not in MODEL_NAMES:
            raise ValueError(f"Unbekanntes Ausbreitungsmodell: {self.name}")
        if not np.all(np.isfinite([self.exponent, self.wall_scale, self.offset_db])):
            raise ValueError("Modellparameter müssen endlich sein.")
        if self.exponent <= 0 or self.wall_scale < 0:
            raise ValueError("Der Exponent muss positiv und der Wandfaktor nichtnegativ sein.")


def reference_loss_db(band_ghz):
    if band_ghz not in BANDS:
        raise ValueError(f"Unbekanntes Frequenzband: {band_ghz}")
    return 20 * np.log10(4 * np.pi * REFERENCE_M * band_ghz * 1e9 / LIGHT_SPEED_M_S)


def distance_term(positions, points):
    delta = points - positions
    distance = np.hypot(delta[..., 0], delta[..., 1])
    return 10 * np.log10(np.maximum(distance, REFERENCE_M) / REFERENCE_M)


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def wall_losses_db(plan, positions, points, band_ghz):
    """Kreuzungen mit Liniensegmenten, linear mit Dicke und Weglänge skaliert."""
    direction = points - positions
    path_length = np.hypot(direction[..., 0], direction[..., 1])
    losses = np.zeros_like(path_length)
    for wall in plan.walls:
        segment = np.subtract(wall.end, wall.start)
        relative = np.subtract(wall.start, positions)
        denominator = _cross(direction, segment)
        length_product = path_length * np.hypot(*segment)
        cos_incidence = np.divide(
            np.abs(denominator), length_product, out=np.zeros_like(losses), where=length_product > 0,
        )
        nonparallel = cos_incidence > EPS
        t = np.divide(_cross(relative, segment), denominator, out=np.zeros_like(losses), where=nonparallel)
        u = np.divide(_cross(relative, direction), denominator, out=np.zeros_like(losses), where=nonparallel)
        crossing = nonparallel & (t > EPS) & (t < 1 - EPS) & (u >= -EPS) & (u < 1 - EPS)
        material = plan.materials[wall.material]
        normal_loss = material.loss_db[band_ghz] * wall.thickness_m / material.reference_thickness_m
        losses += np.where(crossing, normal_loss / np.maximum(cos_incidence, 0.25), 0)
    return losses


def received_dbm(plan, access_points, points, band_ghz, model):
    """Eine RSSI-Zeile je Access Point, eine Spalte je Empfangspunkt."""
    reference = reference_loss_db(band_ghz)
    points = np.reshape(np.asarray(points, dtype=float), (-1, 2))
    signals = np.empty((len(access_points), len(points)))
    exponent = 2 if model.name == "FSPL" else model.exponent
    for index, ap in enumerate(access_points):
        signal = ap.tx_dbm + ap.gain_dbi + plan.rx_gain_dbi - reference
        signal = signal + model.offset_db - exponent * distance_term(ap.position, points)
        if model.name == "Multi-Wall":
            signal -= model.wall_scale * wall_losses_db(plan, ap.position, points, band_ghz)
        signals[index] = signal
    return signals


def strongest_signal(signals, selection):
    """Empfangsleistung des jeweils stärksten APs einer Konfiguration."""
    if len(selection) == 0:
        raise ValueError("Eine Netzwerkkonfiguration braucht mindestens einen AP.")
    combined = signals[selection[0]].copy()
    for index in selection[1:]:
        np.maximum(combined, signals[index], out=combined)
    return combined
