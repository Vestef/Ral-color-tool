"""Nesting degli ingombri delle fette sulla lastra di lavorazione.

Implementazione di MaxRects (Best Short Side Fit) con possibilita' di
rotazione a 90 gradi e spaziatura/margine. Ogni fetta viene trattata come
un rettangolo (il blank di materiale da tagliare prima della fresatura):
e' l'approccio standard per il taglio delle lastre, robusto e prevedibile.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class Placement:
    item_id: int
    x: float            # angolo in basso a sinistra del blank, nel sistema lastra
    y: float
    w: float            # ingombro effettivo (gia' ruotato se rotated=True)
    h: float
    rotated: bool


@dataclass
class Sheet:
    width: float
    height: float
    placements: List[Placement] = field(default_factory=list)

    @property
    def used_area(self) -> float:
        return sum(p.w * p.h for p in self.placements)

    def utilization(self) -> float:
        total = self.width * self.height
        return self.used_area / total if total else 0.0


class _MaxRectsBin:
    def __init__(self, width: float, height: float, allow_rotation: bool):
        self.width = width
        self.height = height
        self.allow_rotation = allow_rotation
        self.free: List[Tuple[float, float, float, float]] = [(0, 0, width, height)]
        self.placements: List[Placement] = []

    def insert(self, item_id: int, w: float, h: float) -> bool:
        best = self._find_best(w, h)
        if best is None:
            return False
        x, y, pw, ph, rotated = best
        self.placements.append(Placement(item_id, x, y, pw, ph, rotated))
        self._split(x, y, pw, ph)
        self._prune()
        return True

    def _find_best(self, w, h):
        best_score = None
        best = None
        for (fx, fy, fw, fh) in self.free:
            for rotated in (False, True) if self.allow_rotation else (False,):
                pw, ph = (h, w) if rotated else (w, h)
                if pw <= fw + 1e-9 and ph <= fh + 1e-9:
                    leftover_h = abs(fw - pw)
                    leftover_v = abs(fh - ph)
                    short = min(leftover_h, leftover_v)
                    long_ = max(leftover_h, leftover_v)
                    score = (short, long_)
                    if best_score is None or score < best_score:
                        best_score = score
                        best = (fx, fy, pw, ph, rotated)
        return best

    def _split(self, x, y, w, h):
        new_free = []
        for (fx, fy, fw, fh) in self.free:
            # se non si sovrappone, resta invariato
            if x >= fx + fw - 1e-9 or x + w <= fx + 1e-9 or \
               y >= fy + fh - 1e-9 or y + h <= fy + 1e-9:
                new_free.append((fx, fy, fw, fh))
                continue
            # genera i rettangoli liberi attorno al pezzo piazzato
            if x > fx + 1e-9:
                new_free.append((fx, fy, x - fx, fh))
            if x + w < fx + fw - 1e-9:
                new_free.append((x + w, fy, fx + fw - (x + w), fh))
            if y > fy + 1e-9:
                new_free.append((fx, fy, fw, y - fy))
            if y + h < fy + fh - 1e-9:
                new_free.append((fx, y + h, fw, fy + fh - (y + h)))
        self.free = new_free

    def _prune(self):
        pruned = []
        for i, a in enumerate(self.free):
            contained = False
            for j, b in enumerate(self.free):
                if i != j and _contains(b, a):
                    # in caso di rettangoli identici, tieni solo il primo
                    if a == b and j > i:
                        continue
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        self.free = pruned


def _contains(outer, inner) -> bool:
    ox, oy, ow, oh = outer
    ix, iy, iw, ih = inner
    return (ix >= ox - 1e-9 and iy >= oy - 1e-9 and
            ix + iw <= ox + ow + 1e-9 and iy + ih <= oy + oh + 1e-9)


def nest(items: List[Tuple[int, float, float]],
         sheet_width: float,
         sheet_height: float,
         spacing: float = 0.0,
         margin: float = 0.0,
         allow_rotation: bool = True) -> List[Sheet]:
    """Dispone gli `items` (id, larghezza, altezza) su una o piu' lastre.

    - spacing: distanza minima tra i pezzi (kerf + sicurezza).
    - margin:  bordo non utilizzabile lungo il perimetro della lastra.
    Ritorna la lista delle lastre necessarie, ciascuna con i piazzamenti.
    """
    usable_w = sheet_width - 2 * margin
    usable_h = sheet_height - 2 * margin

    # ordina per lato lungo decrescente: migliora il riempimento
    order = sorted(items, key=lambda it: max(it[1], it[2]), reverse=True)

    # scarta o segnala pezzi piu' grandi della lastra
    too_big = []
    placeable = []
    for (iid, w, h) in order:
        ew, eh = w + spacing, h + spacing
        fits = (ew <= usable_w + 1e-9 and eh <= usable_h + 1e-9)
        fits_rot = allow_rotation and (eh <= usable_w + 1e-9 and ew <= usable_h + 1e-9)
        if not (fits or fits_rot):
            too_big.append(iid)
        else:
            placeable.append((iid, w, h))

    bins: List[_MaxRectsBin] = []
    bin_dims: List[Tuple[float, float]] = []

    for (iid, w, h) in placeable:
        ew, eh = w + spacing, h + spacing
        placed = False
        for b, dims in zip(bins, bin_dims):
            if b.insert(iid, ew, eh):
                placed = True
                break
        if not placed:
            b = _MaxRectsBin(usable_w, usable_h, allow_rotation)
            bins.append(b)
            bin_dims.append((usable_w, usable_h))
            b.insert(iid, ew, eh)

    sheets: List[Sheet] = []
    for b in bins:
        s = Sheet(width=sheet_width, height=sheet_height)
        for p in b.placements:
            # riporta nel sistema lastra (offset del margine) e togli lo spacing
            s.placements.append(Placement(
                item_id=p.item_id,
                x=p.x + margin,
                y=p.y + margin,
                w=p.w - spacing,
                h=p.h - spacing,
                rotated=p.rotated,
            ))
        sheets.append(s)

    if too_big:
        # esposto come attributo per la CLI
        nest.too_big = too_big  # type: ignore[attr-defined]
    else:
        nest.too_big = []  # type: ignore[attr-defined]
    return sheets
