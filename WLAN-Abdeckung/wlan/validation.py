"""Calibrate by frequency band and evaluate on spatially held-out measurements."""

import csv
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np

from .floorplan import BANDS, zones_at
from .propagation import Model, distance_term, received_dbm, reference_loss_db, wall_losses_db


MEASUREMENT_FIELDS = ("x_m", "y_m", "ap", "band_ghz", "rssi_dbm", "split")


@dataclass(frozen=True)
class Measurements:
    points: np.ndarray
    ap: np.ndarray
    band: np.ndarray
    rssi: np.ndarray
    calibration: np.ndarray


def load_measurements(path, plan):
    """Load observed RSSI per AP and check that each location belongs to a single split."""
    ap_indices = {ap.name: index for index, ap in enumerate(plan.candidates)}
    points, aps, bands, values, training = [], [], [], [], []
    split_by_location = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        if not set(MEASUREMENT_FIELDS) <= set(rows.fieldnames or []):
            raise ValueError(f"The measurement file must include these columns: {', '.join(MEASUREMENT_FIELDS)}")
        for line, row in enumerate(rows, start=2):
            point = float(row["x_m"]), float(row["y_m"])
            band, rssi = float(row["band_ghz"]), float(row["rssi_dbm"])
            split = row["split"]
            if split not in ("calibration", "test") or band not in BANDS or row["ap"] not in ap_indices:
                raise ValueError(f"Line {line} contains an unknown split, frequency band, or AP.")
            if not np.all(np.isfinite([*point, rssi])):
                raise ValueError(f"Line {line} contains non-finite measurement data.")
            location = tuple(round(value, 6) for value in point)
            if split_by_location.setdefault(location, split) != split:
                raise ValueError(f"Line {line} contains a location assigned to both splits.")
            points.append(point)
            aps.append(ap_indices[row["ap"]])
            bands.append(band)
            values.append(rssi)
            training.append(split == "calibration")
    if not points or np.any(zones_at(plan, points) < 0):
        raise ValueError("Provide a measurement file with at least one row and all locations within the floor plan.")
    return Measurements(np.array(points), np.array(aps), np.array(bands), np.array(values), np.array(training))


def calibrate(plan, measurements, band, model):
    mask = (measurements.band == band) & measurements.calibration
    points, rssi = measurements.points[mask], measurements.rssi[mask]
    if not len(rssi):
        raise ValueError(f"Calibration data are required for {band:g} GHz.")
    senders = [plan.candidates[index] for index in measurements.ap[mask]]
    positions = np.array([ap.position for ap in senders])
    link_budget = np.array([ap.tx_dbm + ap.gain_dbi for ap in senders])
    target = rssi - link_budget - plan.rx_gain_dbi + reference_loss_db(band)
    log_distance = -distance_term(positions, points)
    columns = [np.ones(len(rssi))]
    parameter_names = ["offset_db"]
    lower_bounds = [-np.inf]
    parameters = {"exponent": model.exponent, "wall_scale": model.wall_scale}
    features = [("exponent", log_distance, 0.1)]
    if model.name == "Multi-Wall":
        features.append(("wall_scale", -wall_losses_db(plan, positions, points, band), 0.0))
    if model.name == "FSPL":
        target -= 2 * log_distance
        features = []
    for name, column, bound in features:
        if np.linalg.matrix_rank(np.column_stack((*columns, column))) > len(columns):
            columns.append(column)
            parameter_names.append(name)
            lower_bounds.append(bound)
        else:
            # Keep the default value when collinearity prevents a separate estimate.
            target -= parameters[name] * column
    design = np.column_stack(columns)
    lower = np.array(lower_bounds)
    best_error = np.inf
    best_coefficients = None
    # At most two lower bounds can be active. Each active set needs one linear least-squares fit.
    for count in range(len(columns)):
        for fixed in combinations(range(1, len(columns)), count):
            free = np.ones(len(columns), dtype=bool)
            free[list(fixed)] = False
            coeff = lower.copy()
            coeff[free], *_ = np.linalg.lstsq(design[:, free], target - design[:, ~free] @ lower[~free], rcond=None)
            if np.any(coeff < lower):
                continue
            error = np.linalg.norm(design @ coeff - target)
            if error < best_error:
                best_error, best_coefficients = error, coeff
    parameters.update(zip(parameter_names, best_coefficients))
    return Model(model.name, **parameters)


def test_predictions(plan, measurements, band, model):
    mask = (measurements.band == band) & ~measurements.calibration
    points, ap_indices = measurements.points[mask], measurements.ap[mask]
    if not len(points):
        raise ValueError(f"Test data are required for {band:g} GHz.")
    predicted = np.empty(len(points))
    for index in np.unique(ap_indices):
        rows = ap_indices == index
        predicted[rows] = received_dbm(plan, [plan.candidates[index]], points[rows], band, model)[0]
    return measurements.rssi[mask], predicted


def error_metrics(actual, predicted):
    residuals = predicted - actual
    return float(np.mean(np.abs(residuals))), float(np.sqrt(np.mean(residuals ** 2)))
