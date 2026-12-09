"""Load floor plans and divide them into equal-area grid cells."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np


Point = tuple[float, float]
BANDS = (2.4, 5.0)
EPS = 1e-9


def _number(value, name, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
        raise ValueError(f"{name} must be a finite number.")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return float(value)


def _point(value):
    x, y = value
    return _number(x, "x"), _number(y, "y")


@dataclass(frozen=True)
class Zone:
    name: str
    polygon: tuple[Point, ...]
    weight: float


@dataclass(frozen=True)
class Material:
    reference_thickness_m: float
    loss_db: dict[float, float]


@dataclass(frozen=True)
class Wall:
    start: Point
    end: Point
    material: str
    thickness_m: float


@dataclass(frozen=True)
class AccessPoint:
    name: str
    position: Point
    tx_dbm: float
    gain_dbi: float


@dataclass(frozen=True)
class FloorPlan:
    name: str
    zones: tuple[Zone, ...]
    walls: tuple[Wall, ...]
    materials: dict[str, Material]
    candidates: tuple[AccessPoint, ...]
    existing: tuple[int, ...]
    grid_step_m: float
    rx_gain_dbi: float


@dataclass(frozen=True)
class Grid:
    x_edges: np.ndarray
    y_edges: np.ndarray
    zone_index: np.ndarray
    points: np.ndarray
    weights: np.ndarray

    def image(self, values):
        image = np.full(self.zone_index.shape, np.nan)
        image[self.zone_index >= 0] = values
        return image


def _zone_membership(polygon, points):
    """Use the even–odd rule and report boundary points separately."""
    inside = np.zeros(len(points), dtype=bool)
    boundary = np.zeros_like(inside)
    x, y = points.T
    for (x1, y1), (x2, y2) in zip(polygon, (*polygon[1:], polygon[0])):
        dx, dy = x2 - x1, y2 - y1
        edge_length = np.hypot(dx, dy)
        on_line = np.abs(dx * (y - y1) - dy * (x - x1)) <= EPS * edge_length
        on_segment = (
            (x >= min(x1, x2) - EPS) & (x <= max(x1, x2) + EPS)
            & (y >= min(y1, y2) - EPS) & (y <= max(y1, y2) + EPS)
        )
        boundary |= on_line & on_segment
        if dy:
            inside ^= ((y1 > y) != (y2 > y)) & (x < x1 + dx * (y - y1) / dy)
    return inside & ~boundary, boundary


def zones_at(plan, points):
    points = np.reshape(points, (-1, 2))
    interior = np.full(len(points), -1, dtype=int)
    edge = interior.copy()
    for index, zone in enumerate(plan.zones):
        inside, boundary = _zone_membership(zone.polygon, points)
        if np.any(inside & (interior >= 0)):
            raise ValueError("Zone interiors must be disjoint.")
        interior[inside] = index
        edge[boundary & (edge < 0)] = index
    return np.where(interior >= 0, interior, edge)


def load_floorplan(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    zones = []
    for item in data["zones"]:
        polygon = tuple(map(_point, item["polygon"]))
        if len(polygon) < 3 or len(set(polygon)) != len(polygon):
            raise ValueError("Each zone needs at least three distinct vertices, listed without repeating the first.")
        vertices = np.asarray(polygon) - polygon[0]
        x, y = vertices.T
        if abs(x @ np.roll(y, -1) - y @ np.roll(x, -1)) <= EPS:
            raise ValueError(f"Zone {item['name']} has zero area.")
        zones.append(Zone(item["name"], polygon, _number(item.get("weight", 1), "Weight", EPS)))
    materials = {
        name: Material(
            _number(item["reference_thickness_m"], "Reference thickness", EPS),
            {band: _number(item["loss_db"][f"{band:g}"], "Attenuation", 0) for band in BANDS},
        )
        for name, item in data["materials"].items()
    }
    walls = []
    for item in data["walls"]:
        start, end = sorted((_point(item["start"]), _point(item["end"])))
        if start == end or item["material"] not in materials:
            raise ValueError("Each wall segment needs two distinct endpoints and a defined material.")
        walls.append(Wall(start, end, item["material"], _number(item["thickness_m"], "Thickness", EPS)))
    candidates = tuple(
        AccessPoint(item["name"], _point(item["position"]),
                    _number(item.get("tx_dbm", 17), "Transmit power"),
                    _number(item.get("gain_dbi", 2), "Antenna gain"))
        for item in data["candidates"]
    )
    names = {ap.name: index for index, ap in enumerate(candidates)}
    if not zones or not candidates:
        raise ValueError("The floor plan needs at least one zone and one candidate AP location.")
    if len(names) != len(candidates) or len({ap.position for ap in candidates}) != len(candidates):
        raise ValueError("AP names and locations must be unique.")
    existing_names = data.get("existing", [])
    if len(set(existing_names)) != len(existing_names) or not set(existing_names) <= names.keys():
        raise ValueError("The existing configuration must refer to distinct candidate APs.")
    plan = FloorPlan(
        data["name"], tuple(zones), tuple(walls), materials, candidates,
        tuple(names[name] for name in existing_names),
        _number(data.get("grid_step_m", 0.25), "Grid spacing", EPS),
        _number(data.get("rx_gain_dbi", 0), "Receive antenna gain"),
    )
    if np.any(zones_at(plan, [ap.position for ap in candidates]) < 0):
        raise ValueError("All candidate AP locations must be within the building.")
    return plan


def make_grid(plan, step_m=None):
    step = plan.grid_step_m if step_m is None else _number(step_m, "Grid spacing", EPS)
    vertices = np.asarray([point for zone in plan.zones for point in zone.polygon])
    lower, upper = vertices.min(axis=0), vertices.max(axis=0)
    nx, ny = (int(np.ceil(side / step)) for side in upper - lower)
    x_edges = np.linspace(lower[0], upper[0], nx + 1)
    y_edges = np.linspace(lower[1], upper[1], ny + 1)
    x, y = np.meshgrid((x_edges[1:] + x_edges[:-1]) / 2, (y_edges[1:] + y_edges[:-1]) / 2)
    points = np.column_stack((x.ravel(), y.ravel()))
    zones = zones_at(plan, points)
    mask = zones >= 0
    if not mask.any():
        raise ValueError("The floor plan contains no grid cell centers. Choose a smaller grid spacing.")
    weights = np.array([zone.weight for zone in plan.zones])
    return Grid(x_edges, y_edges, zones.reshape(x.shape), points[mask], weights[zones[mask]])
