"""Benchmark the simulation and exhaustive search sequentially or with MPI."""

import argparse
import csv
import os
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from .floorplan import BANDS, load_floorplan, make_grid
from .optimize import Objective, Scoring, exhaustive, merge_searches
from .propagation import Model, received_dbm


def _trial(plan, grid, band, max_aps, objective, comm, mpi):
    rank, size = (comm.rank, comm.size) if comm is not None else (0, 1)
    model = Model("Multi-Wall")
    points = grid.points
    if comm is not None:
        points = points[len(points) * rank // size:len(points) * (rank + 1) // size]
        comm.Barrier()
    start = perf_counter()
    signals = received_dbm(plan, plan.candidates, points, band, model)
    if comm is not None:
        signals = np.concatenate(comm.allgather(signals), axis=1)
    simulation_done = perf_counter()
    result = exhaustive(Scoring(signals, grid.weights, objective), max_aps, rank, size)
    if comm is not None:
        result = merge_searches(comm.allgather(result))
    done = perf_counter()
    seconds = (simulation_done - start, done - simulation_done, done - start)
    if comm is not None:
        durations = np.array(seconds)
        maximums = np.empty_like(durations)
        comm.Allreduce(durations, maximums, op=mpi.MAX)
        seconds = maximums.tolist()
    return result, seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=Path("data/buero.json"))
    parser.add_argument("--steps", type=float, nargs="+", default=[0.5, 0.25, 0.125])
    parser.add_argument("--band", type=float, choices=BANDS, default=5.0)
    parser.add_argument("--max-aps", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--mpi", action="store_true", help="Run with multiple processes via mpiexec.")
    parser.add_argument("--output", type=Path, help="Write a CSV file. Defaults to standard output.")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1.")
    mpi = comm = None
    if args.mpi:
        from mpi4py import MPI

        mpi, comm = MPI, MPI.COMM_WORLD
    elif any(int(os.environ.get(key, "1")) > 1 for key in ("PMI_SIZE", "OMPI_COMM_WORLD_SIZE")):
        parser.error("--mpi is required when running with mpiexec.")
    plan = load_floorplan(args.plan)
    if not 1 <= args.max_aps <= len(plan.candidates):
        parser.error("--max-aps must be between 1 and the number of candidate locations.")
    objective = Objective()
    rows = []
    for step in args.steps:
        grid = make_grid(plan, step)
        _trial(plan, grid, args.band, args.max_aps, objective, comm, mpi)  # Warm-up
        trials = [_trial(plan, grid, args.band, args.max_aps, objective, comm, mpi) for _ in range(args.repeats)]
        result = trials[-1][0]
        simulation, search, total = map(median, zip(*(seconds for _, seconds in trials)))
        rows.append(dict(
            plan=plan.name, band_ghz=args.band, step_m=step, cells=len(grid.points),
            candidates=len(plan.candidates), max_aps=args.max_aps, configurations=result.evaluations,
            mode="mpi" if comm is not None else "sequential", processes=comm.size if comm is not None else 1,
            repeats=args.repeats, simulation_s=simulation, search_s=search, total_s=total,
            selection="|".join(plan.candidates[i].name for i in result.best.selection),
            score=result.best.score,
        ))
    if comm is None or comm.rank == 0:
        if args.output is None:
            write_rows(sys.stdout, rows)
        else:
            args.output.parent.mkdir(exist_ok=True, parents=True)
            with args.output.open("w", newline="", encoding="utf-8") as file:
                write_rows(file, rows)


def write_rows(file, rows):
    writer = csv.DictWriter(file, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
