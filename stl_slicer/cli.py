"""Interfaccia a riga di comando.

Esempio (fette da 8 cm, lastra 200x120 cm, modello in mm):

    python -m stl_slicer modello.stl \
        --slice-height 80 --sheet 2000 1200 \
        --spacing 10 --margin 10 --out output
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys

from .slicer import load_mesh, slice_mesh
from .nesting import nest
from .nesting_shape import nest_shapes
from .plotting import plot_sheets, plot_shape_sheets


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="stl_slicer",
        description="Affetta uno STL per fresatura a strati su CNC 3 assi "
                    "e dispone le fette sulla lastra di lavorazione.")
    p.add_argument("stl", help="file STL di ingresso")
    p.add_argument("--slice-height", type=float, default=80.0,
                   help="spessore di ogni fetta, nelle unita' del modello "
                        "(default 80 = 8 cm se il modello e' in mm)")
    p.add_argument("--sheet", type=float, nargs=2, metavar=("W", "H"),
                   default=[2000.0, 1200.0],
                   help="dimensioni lastra L x H (default 2000 1200 = 200x120 cm)")
    p.add_argument("--axis", choices=["x", "y", "z"], default="z",
                   help="asse di affettamento (default z)")
    p.add_argument("--scale", type=float, default=1.0,
                   help="fattore di scala sul modello (es. 25.4 da pollici a mm)")
    p.add_argument("--nesting", choices=["rect", "shape"], default="rect",
                   help="rect = ingombri rettangolari (veloce); "
                        "shape = sagoma reale, abbondanza attorno al perimetro")
    p.add_argument("--spacing", type=float, default=10.0,
                   help="abbondanza/distanza minima tra i pezzi (kerf + sicurezza)")
    p.add_argument("--margin", type=float, default=10.0,
                   help="bordo non utilizzabile della lastra")
    p.add_argument("--no-rotation", action="store_true",
                   help="vieta la rotazione dei pezzi nel nesting")
    p.add_argument("--rotations", type=int, default=4,
                   help="[shape] numero di orientamenti provati (4 = 0/90/180/270)")
    p.add_argument("--step", type=float, default=10.0,
                   help="[shape] passo della griglia di ricerca (piu' piccolo = "
                        "piu' preciso ma piu' lento)")
    p.add_argument("--simplify", type=float, default=0.5,
                   help="tolleranza di semplificazione della sagoma (unita' modello)")
    p.add_argument("--out", default="output", help="cartella di output")
    p.add_argument("--no-stl", action="store_true",
                   help="non esportare gli STL delle singole fette")
    p.add_argument("--unit", default="mm", help="etichetta unita' per i grafici")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    if not os.path.isfile(args.stl):
        print(f"Errore: file non trovato: {args.stl}", file=sys.stderr)
        return 2

    os.makedirs(args.out, exist_ok=True)
    slab_dir = os.path.join(args.out, "fette")
    if not args.no_stl:
        os.makedirs(slab_dir, exist_ok=True)

    print(f"Carico {args.stl} ...")
    mesh = load_mesh(args.stl, scale=args.scale)
    size = mesh.extents
    print(f"  ingombro modello: {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} {args.unit}")

    print(f"Affetto lungo {args.axis} con passo {args.slice_height} {args.unit} ...")
    slabs = slice_mesh(mesh, args.slice_height, axis=args.axis,
                       simplify_tol=args.simplify)
    valid = [s for s in slabs if not s.is_empty]
    print(f"  {len(slabs)} fette, di cui {len(valid)} con geometria.")

    # esporta gli STL delle fette
    if not args.no_stl:
        for s in valid:
            if s.mesh is not None and len(s.mesh.faces) > 0:
                path = os.path.join(slab_dir, f"fetta_{s.index:02d}.stl")
                s.mesh.export(path)

    # nesting
    footprints = {s.index: s.footprint for s in valid}
    png = os.path.join(args.out, "layout.png")

    if args.nesting == "shape":
        parts = [(s.index, s.footprint) for s in valid if s.footprint is not None]
        rotations = 1 if args.no_rotation else args.rotations
        print(f"Nesting a sagoma reale (abbondanza {args.spacing} {args.unit}, "
              f"{rotations} orientamenti, passo {args.step} {args.unit})...")
        sheets = nest_shapes(parts, args.sheet[0], args.sheet[1],
                             clearance=args.spacing, margin=args.margin,
                             rotations=rotations, step=args.step)
        too_big = getattr(nest_shapes, "too_big", [])
        plot_shape_sheets(sheets, png, clearance=args.spacing, unit=args.unit)
    else:
        items = [(s.index, s.width, s.height) for s in valid]
        sheets = nest(items, args.sheet[0], args.sheet[1],
                      spacing=args.spacing, margin=args.margin,
                      allow_rotation=not args.no_rotation)
        too_big = getattr(nest, "too_big", [])
        plot_sheets(sheets, footprints, png, unit=args.unit)

    print(f"Lastre {args.sheet[0]:.0f} x {args.sheet[1]:.0f} {args.unit}:")
    print(f"  lastre necessarie: {len(sheets)}")
    for i, sh in enumerate(sheets):
        print(f"    lastra {i + 1}: {len(sh.placements)} pezzi, "
              f"riempimento {sh.utilization() * 100:.1f}%")
    if too_big:
        print(f"  ATTENZIONE: {len(too_big)} fette eccedono la lastra "
              f"(indici {too_big}). Riduci slice-height o suddividi i pezzi.")
    print(f"  layout salvato in {png}")

    # report JSON + CSV
    report = {
        "input": os.path.abspath(args.stl),
        "unit": args.unit,
        "slice_height": args.slice_height,
        "sheet": {"width": args.sheet[0], "height": args.sheet[1]},
        "nesting": args.nesting,
        "spacing": args.spacing,
        "margin": args.margin,
        "n_slabs": len(valid),
        "n_sheets": len(sheets),
        "too_big": too_big,
        "sheets": [],
    }
    csv_rows = []
    for i, sh in enumerate(sheets):
        sdata = {"index": i + 1, "utilization": round(sh.utilization(), 4),
                 "placements": []}
        for p in sh.placements:
            slab = next(s for s in valid if s.index == p.item_id)
            if args.nesting == "shape":
                minx, miny, maxx, maxy = p.geometry.bounds
                entry = {
                    "fetta": p.item_id,
                    "x": round(minx, 2), "y": round(miny, 2),
                    "w": round(maxx - minx, 2), "h": round(maxy - miny, 2),
                    "angolo": round(p.angle, 2),
                    "z_bottom": round(slab.z_bottom, 2),
                    "z_top": round(slab.z_top, 2),
                }
            else:
                entry = {
                    "fetta": p.item_id,
                    "x": round(p.x, 2), "y": round(p.y, 2),
                    "w": round(p.w, 2), "h": round(p.h, 2),
                    "ruotato": p.rotated,
                    "z_bottom": round(slab.z_bottom, 2),
                    "z_top": round(slab.z_top, 2),
                }
            sdata["placements"].append(entry)
            csv_rows.append({"lastra": i + 1, **entry})
        report["sheets"].append(sdata)

    with open(os.path.join(args.out, "layout.json"), "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    with open(os.path.join(args.out, "report.csv"), "w", newline="") as f:
        if csv_rows:
            w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
            w.writeheader()
            w.writerows(csv_rows)

    print(f"  report salvato in {os.path.join(args.out, 'layout.json')} e report.csv")
    print("Fatto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
