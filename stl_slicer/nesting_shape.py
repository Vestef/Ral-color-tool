"""True-shape nesting: disposizione delle fette usando il perimetro reale.

A differenza del nesting rettangolare (`nesting.py`), qui ogni pezzo viene
incastrato usando la sua sagoma effettiva. Attorno a ogni pezzo viene lasciata
un'"abbondanza" (clearance) decisa dall'utente, e un margine di bordo lastra.

Strategia: Bottom-Left-Fill con rilevamento collisioni via Shapely.
Per ogni pezzo (dal piu' grande) si provano alcune rotazioni e, per ciascuna,
si scandisce la lastra dal basso-sinistra cercando la prima posizione valida
(il pezzo deve stare nella lastra e non collidere, tenendo conto della
clearance, con i pezzi gia' piazzati). Tra le rotazioni si sceglie quella che
posiziona il pezzo piu' in basso/sinistra.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon
from shapely.strtree import STRtree


@dataclass
class ShapePlacement:
    item_id: int
    angle: float                 # rotazione applicata, in gradi
    geometry: object             # sagoma gia' posizionata sulla lastra
    x: float                     # bbox-min della sagoma posizionata
    y: float


@dataclass
class ShapeSheet:
    width: float
    height: float
    placements: List[ShapePlacement] = field(default_factory=list)

    @property
    def used_area(self) -> float:
        return sum(p.geometry.area for p in self.placements)

    def utilization(self) -> float:
        total = self.width * self.height
        return self.used_area / total if total else 0.0


def _normalize(geom):
    """Trasla la geometria in modo che il suo bbox-min sia nell'origine."""
    minx, miny, _, _ = geom.bounds
    return affinity.translate(geom, xoff=-minx, yoff=-miny)


def angles_from_count(n: int) -> List[float]:
    """Genera n rotazioni equispaziate su 360 gradi (1->[0], 4->[0,90,180,270])."""
    n = max(1, int(n))
    return [round(i * 360.0 / n, 4) for i in range(n)]


def _place_in_sheet(geom, obstacles: List, inner_w: float, inner_h: float,
                    margin: float, clearance: float, angles: Sequence[float],
                    step: float) -> Optional[Tuple[object, float]]:
    """Cerca una posizione valida per `geom`; ritorna (sagoma_posizionata, angolo)."""
    tree = STRtree(obstacles) if obstacles else None
    best = None  # (y, x, geometria, angolo)

    for a in angles:
        rot = _normalize(affinity.rotate(geom, a, origin="centroid"))
        rb = rot.buffer(clearance) if clearance > 0 else rot
        _, _, w, h = rot.bounds  # bbox-min in origine, quindi w,h = max
        if w > inner_w + 1e-6 or h > inner_h + 1e-6:
            continue

        found = None
        y = 0.0
        while y <= inner_h - h + 1e-9:
            x = 0.0
            while x <= inner_w - w + 1e-9:
                tx, ty = margin + x, margin + y
                candb = affinity.translate(rb, xoff=tx, yoff=ty)
                collides = False
                if tree is not None:
                    for idx in tree.query(candb):
                        if candb.intersects(obstacles[int(idx)]):
                            collides = True
                            break
                if not collides:
                    cand = affinity.translate(rot, xoff=tx, yoff=ty)
                    found = (y, x, cand, a)
                    break
                x += step
            if found:
                break
            y += step

        if found and (best is None or (found[0], found[1]) < (best[0], best[1])):
            best = found

    if best is None:
        return None
    return best[2], best[3]


def nest_shapes(parts: List[Tuple[int, object]],
                sheet_width: float,
                sheet_height: float,
                clearance: float = 10.0,
                margin: float = 10.0,
                rotations: int = 4,
                step: float = 10.0) -> List[ShapeSheet]:
    """Nesting a sagoma reale di `parts` = [(id, poligono_shapely), ...].

    - clearance: abbondanza lasciata attorno a ogni pezzo (gap tra i pezzi).
    - margin:    bordo non utilizzabile lungo il perimetro della lastra.
    - rotations: numero di orientamenti provati (4 -> 0/90/180/270 gradi).
    - step:      passo della griglia di ricerca (piu' piccolo = piu' preciso
                 ma piu' lento).
    Ritorna la lista delle lastre necessarie.
    """
    inner_w = sheet_width - 2 * margin
    inner_h = sheet_height - 2 * margin
    angles = angles_from_count(rotations)

    # ordina per area decrescente: i pezzi grandi vanno piazzati per primi
    order = sorted(parts, key=lambda p: p[1].area, reverse=True)

    placeable: List[Tuple[int, object]] = []
    too_big: List[int] = []
    for iid, geom in order:
        ok = False
        for a in angles:
            r = _normalize(affinity.rotate(geom, a, origin="centroid"))
            _, _, w, h = r.bounds
            if w <= inner_w + 1e-6 and h <= inner_h + 1e-6:
                ok = True
                break
        (placeable if ok else too_big).append((iid, geom) if ok else iid)

    sheet_obstacles: List[List] = []
    sheet_places: List[List[ShapePlacement]] = []

    for iid, geom in placeable:
        placed = False
        for si in range(len(sheet_obstacles)):
            res = _place_in_sheet(geom, sheet_obstacles[si], inner_w, inner_h,
                                  margin, clearance, angles, step)
            if res:
                final_geom, angle = res
                sheet_obstacles[si].append(final_geom)
                minx, miny, _, _ = final_geom.bounds
                sheet_places[si].append(
                    ShapePlacement(iid, angle, final_geom, minx, miny))
                placed = True
                break
        if not placed:
            res = _place_in_sheet(geom, [], inner_w, inner_h, margin,
                                  clearance, angles, step)
            if res:
                final_geom, angle = res
                sheet_obstacles.append([final_geom])
                minx, miny, _, _ = final_geom.bounds
                sheet_places.append(
                    [ShapePlacement(iid, angle, final_geom, minx, miny)])

    sheets = [ShapeSheet(sheet_width, sheet_height, places)
              for places in sheet_places]

    nest_shapes.too_big = too_big  # type: ignore[attr-defined]
    return sheets
