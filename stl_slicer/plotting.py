"""Visualizzazione dei layout di nesting su lastra."""

from __future__ import annotations

import math
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from shapely import affinity
from shapely.geometry import MultiPolygon

from .nesting import Sheet


def _placed_footprint(footprint, placement):
    """Trasla/ruota la sagoma reale nella posizione assegnata sulla lastra."""
    geom = footprint
    if placement.rotated:
        geom = affinity.rotate(geom, 90, origin="centroid")
    minx, miny, _, _ = geom.bounds
    return affinity.translate(geom, xoff=placement.x - minx, yoff=placement.y - miny)


def _draw_polys(ax, geom, **kw):
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    for p in polys:
        xs, ys = p.exterior.xy
        ax.fill(xs, ys, **kw)
        for ring in p.interiors:
            ix, iy = ring.xy
            ax.fill(ix, iy, color="white")


def plot_sheets(sheets: List[Sheet],
                footprints: Dict[int, MultiPolygon],
                out_path: str,
                unit: str = "mm",
                title: str = "Layout di nesting"):
    n = len(sheets)
    if n == 0:
        return
    cols = min(2, n)
    rows = math.ceil(n / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(7 * cols, 4.2 * rows))
    if n == 1:
        axes = [axes]
    else:
        axes = list(axes.flat)

    for idx, (ax, sheet) in enumerate(zip(axes, sheets)):
        ax.add_patch(Rectangle((0, 0), sheet.width, sheet.height,
                               fill=False, edgecolor="black", lw=1.5))
        for p in sheet.placements:
            # blank rettangolare (materiale da tagliare)
            ax.add_patch(Rectangle((p.x, p.y), p.w, p.h, fill=False,
                                   edgecolor="#888", lw=0.8, ls="--"))
            fp = footprints.get(p.item_id)
            if fp is not None and not fp.is_empty:
                placed = _placed_footprint(fp, p)
                _draw_polys(ax, placed, facecolor="#4C9BE8",
                            edgecolor="#1f4e79", lw=0.6, alpha=0.85)
            ax.text(p.x + p.w / 2, p.y + p.h / 2, str(p.item_id),
                    ha="center", va="center", fontsize=9, weight="bold")
        ax.set_xlim(-sheet.width * 0.02, sheet.width * 1.02)
        ax.set_ylim(-sheet.height * 0.02, sheet.height * 1.02)
        ax.set_aspect("equal")
        ax.set_title(f"Lastra {idx + 1}  -  riempimento {sheet.utilization() * 100:.1f}%")
        ax.set_xlabel(unit)

    for ax in axes[n:]:
        ax.axis("off")

    fig.suptitle(title, fontsize=14)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(out_path, dpi=130)
    plt.close(fig)


def plot_shape_sheets(sheets,
                      out_path: str,
                      clearance: float = 0.0,
                      unit: str = "mm",
                      title: str = "Layout di nesting (sagoma reale)"):
    """Disegna i layout del nesting a sagoma reale."""
    n = len(sheets)
    if n == 0:
        return
    cols = min(2, n)
    rows = math.ceil(n / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(7 * cols, 4.2 * rows))
    axes = [axes] if n == 1 else list(axes.flat)

    for idx, (ax, sheet) in enumerate(zip(axes, sheets)):
        ax.add_patch(Rectangle((0, 0), sheet.width, sheet.height,
                               fill=False, edgecolor="black", lw=1.5))
        for p in sheet.placements:
            if clearance > 0:
                _draw_polys(ax, p.geometry.buffer(clearance),
                            facecolor="#FBE5A6", edgecolor="none", alpha=0.5)
            _draw_polys(ax, p.geometry, facecolor="#4C9BE8",
                        edgecolor="#1f4e79", lw=0.6, alpha=0.9)
            c = p.geometry.representative_point()
            ax.text(c.x, c.y, str(p.item_id), ha="center", va="center",
                    fontsize=9, weight="bold")
        ax.set_xlim(-sheet.width * 0.02, sheet.width * 1.02)
        ax.set_ylim(-sheet.height * 0.02, sheet.height * 1.02)
        ax.set_aspect("equal")
        ax.set_title(f"Lastra {idx + 1}  -  riempimento {sheet.utilization() * 100:.1f}%")
        ax.set_xlabel(unit)

    for ax in axes[n:]:
        ax.axis("off")

    fig.suptitle(title, fontsize=14)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(out_path, dpi=130)
    plt.close(fig)
