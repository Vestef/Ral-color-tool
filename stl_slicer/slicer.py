"""Affettamento di una mesh STL in fette (slab) di spessore costante.

Per la fresatura a strati su CNC a 3 assi il modello viene tagliato in
fette orizzontali spesse quanto la lastra di materiale. Ogni fetta verra'
poi fresata singolarmente e infine le fette vengono impilate e incollate.

Questo modulo, per ogni fetta:
  - estrae la geometria 3D della fetta (esportabile in STL per il CAM);
  - calcola la SAGOMA reale (silhouette proiettata su XY di tutta la
    geometria compresa nella fetta, quindi tiene conto degli sporti);
  - ricava l'ingombro rettangolare (il "blank" di materiale da tagliare).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import trimesh
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union


@dataclass
class Slab:
    """Una fetta orizzontale del modello."""

    index: int
    z_bottom: float
    z_top: float
    mesh: Optional[trimesh.Trimesh]        # geometria 3D della fetta
    footprint: Optional[MultiPolygon]      # sagoma proiettata su XY
    width: float = 0.0                     # ingombro X del blank
    height: float = 0.0                    # ingombro Y del blank
    area: float = 0.0                      # area reale della sagoma

    @property
    def thickness(self) -> float:
        return self.z_top - self.z_bottom

    @property
    def is_empty(self) -> bool:
        return self.footprint is None or self.footprint.is_empty


def _footprint_from_mesh(slab_mesh: trimesh.Trimesh,
                         simplify_tol: float) -> Optional[MultiPolygon]:
    """Silhouette XY di una mesh proiettando i triangoli e unendoli.

    Robusto rispetto agli sporti: l'unione di tutti i triangoli proiettati
    da' esattamente l'area che la fetta occupa vista dall'alto.
    """
    if slab_mesh is None or len(slab_mesh.faces) == 0:
        return None

    tris = slab_mesh.triangles[:, :, :2]  # (n, 3, 2) -> coordinate XY
    polys = []
    for tri in tris:
        # scarta i triangoli degeneri (area ~ 0 in proiezione)
        a, b, c = tri
        area2 = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]))
        if area2 < 1e-9:
            continue
        p = Polygon(tri)
        if p.is_valid and p.area > 0:
            polys.append(p)

    if not polys:
        return None

    merged = unary_union(polys)
    if simplify_tol > 0:
        merged = merged.simplify(simplify_tol, preserve_topology=True)
    # pulizia di eventuali artefatti
    merged = merged.buffer(0)
    if merged.is_empty:
        return None
    if isinstance(merged, Polygon):
        merged = MultiPolygon([merged])
    return merged


def slice_mesh(mesh: trimesh.Trimesh,
               slice_height: float,
               axis: str = "z",
               simplify_tol: float = 0.5) -> List[Slab]:
    """Affetta la mesh lungo l'asse dato in fette di altezza `slice_height`.

    Le unita' sono quelle del modello STL (di norma millimetri): per fette
    da 8 cm passare slice_height=80.
    """
    axis_idx = {"x": 0, "y": 1, "z": 2}[axis.lower()]

    # orienta sempre l'asse di taglio verso Z per semplificare la proiezione
    if axis_idx != 2:
        mesh = mesh.copy()
        # ruota in modo che l'asse scelto diventi Z
        rot = np.eye(4)
        if axis_idx == 0:      # X -> Z
            rot = trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0])
        elif axis_idx == 1:    # Y -> Z
            rot = trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])
        mesh.apply_transform(rot)

    z_min, z_max = mesh.bounds[0][2], mesh.bounds[1][2]
    total = z_max - z_min
    n = max(1, int(np.ceil(total / slice_height - 1e-9)))

    slabs: List[Slab] = []
    for i in range(n):
        z0 = z_min + i * slice_height
        z1 = min(z0 + slice_height, z_max)

        # taglia la fetta con due piani; cap=True chiude i tagli cosi' la
        # fetta e' un solido e la proiezione risulta piena (niente anelli)
        lower = mesh.slice_plane(plane_origin=[0, 0, z0], plane_normal=[0, 0, 1],
                                 cap=True)
        slab_mesh = None
        if lower is not None and len(lower.faces) > 0:
            slab_mesh = lower.slice_plane(plane_origin=[0, 0, z1],
                                          plane_normal=[0, 0, -1], cap=True)

        footprint = _footprint_from_mesh(slab_mesh, simplify_tol)

        slab = Slab(index=i, z_bottom=z0, z_top=z1,
                    mesh=slab_mesh, footprint=footprint)
        if footprint is not None and not footprint.is_empty:
            minx, miny, maxx, maxy = footprint.bounds
            slab.width = maxx - minx
            slab.height = maxy - miny
            slab.area = footprint.area
        slabs.append(slab)

    return slabs


def load_mesh(path: str, scale: float = 1.0) -> trimesh.Trimesh:
    """Carica uno STL (o altro formato supportato) come singola Trimesh."""
    obj = trimesh.load(path, force="mesh")
    if isinstance(obj, trimesh.Scene):
        obj = obj.dump(concatenate=True)
    if scale != 1.0:
        obj.apply_scale(scale)
    return obj
