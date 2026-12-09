"""Bereite die öffentlichen CampusRSSI-High-Obs-Messungen lokal für die Evaluation auf."""

import argparse
import csv
from collections import defaultdict
from math import floor, isfinite
from pathlib import Path
from statistics import median
from urllib.request import urlretrieve

from .floorplan import load_floorplan, zones_at
from .validation import MEASUREMENT_FIELDS


SOURCE_URL = (
    "https://raw.githubusercontent.com/jinyi-yoon/CampusRSSI/"
    "ebec1ee0c5662d95f37d073101cedbd82b57f568/highObs_10.8x12/nodeloc_ss.csv"
)


def prepare(source, output, plan):
    sites = defaultdict(list)
    names = [ap.name for ap in plan.candidates]
    with source.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            sites[float(row["X"]), float(row["Y"])].append(tuple(float(row[name]) for name in names))
    locations = sorted(sites)
    accepted = zones_at(plan, locations) >= 0
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(MEASUREMENT_FIELDS)
        for (x, y), inside in zip(locations, accepted):
            if not inside:
                continue
            block_x, block_y = floor((x + 1e-8) / 2.4), floor((y + 1e-8) / 2.4)
            split = "test" if (block_x + 2 * block_y) % 4 == 0 else "calibration"
            for name, samples in zip(names, zip(*sites[x, y])):
                observed = [value for value in samples if isfinite(value) and -127 < value < 0]
                if observed:
                    writer.writerow((x, y, name, 2.4, median(observed), split))
    return int(accepted.sum()), int((~accepted).sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Lokale nodeloc_ss.csv. Ohne Angabe von GitHub laden.")
    parser.add_argument("--output", type=Path, default=Path("ergebnisse/campusrssi_messungen.csv"))
    args = parser.parse_args()
    source = args.source
    if source is None:
        source = args.output.parent / "campusrssi_nodeloc_ss.csv"
        source.parent.mkdir(parents=True, exist_ok=True)
        urlretrieve(SOURCE_URL, source)
    if source.resolve() == args.output.resolve():
        parser.error("Quelldatei und Ausgabedatei müssen verschiedene Pfade haben.")
    valid, excluded = prepare(source, args.output, load_floorplan("data/campusrssi.json"))
    print(f"{valid} Positionen behalten, {excluded} außerhalb der modellierten Fläche verworfen.")
    print(args.output)


if __name__ == "__main__":
    main()
