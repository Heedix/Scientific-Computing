"""Matplotlib plots for floor plans and received power grids."""

import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.patches import Polygon


def draw_floorplan(ax, plan, selection=(), labels=False):
    for zone in plan.zones:
        patch = Polygon(zone.polygon, fill=False, linestyle=":", linewidth=0.8, edgecolor="#727b80")
        ax.add_patch(patch)
        if labels:
            # Place labels at the centers of the rectangular example zones.
            x, y = np.mean(zone.polygon, axis=0)
            ax.text(x, y, f"{zone.name}\nWeight {zone.weight:g}", ha="center", va="center", fontsize=8)
    colors = {"concrete": "#233541", "drywall": "#4d6775", "glass": "#278992", "wood_door": "#a26036"}
    walls = LineCollection(
        [(wall.start, wall.end) for wall in plan.walls],
        colors=[colors.get(wall.material, "#233541") for wall in plan.walls],
        linewidths=[1 + 6 * wall.thickness_m for wall in plan.walls],
        zorder=3,
    )
    ax.add_collection(walls)
    if selection:
        x, y = zip(*(plan.candidates[index].position for index in selection))
        ax.scatter(x, y, marker="^", s=42, edgecolors="#182234", c="white", linewidths=1, zorder=4)
    ax.autoscale_view()
    ax.set(aspect="equal", xlabel="x [m]", ylabel="y [m]")


def draw_heatmap(ax, plan, grid, values, selection, threshold, vmin, vmax):
    image = grid.image(values)
    artist = ax.pcolormesh(grid.x_edges, grid.y_edges, image, cmap="viridis", vmin=vmin, vmax=vmax)
    if min(image.shape) > 1 and values.min() < threshold < values.max():
        x = (grid.x_edges[1:] + grid.x_edges[:-1]) / 2
        y = (grid.y_edges[1:] + grid.y_edges[:-1]) / 2
        ax.contour(x, y, image, levels=[threshold], colors="white", linewidths=0.8, linestyles="--")
    draw_floorplan(ax, plan, selection)
    return artist
