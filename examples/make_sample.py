"""Genera un STL di esempio per provare lo slicer.

Crea una specie di "collina" 3D con uno sporto, alta abbastanza da
produrre piu' fette da 8 cm. Unita': millimetri.
"""

import numpy as np
import trimesh


def main(path="examples/sample.stl"):
    # corpo principale: un tronco di cono alto 320 mm (4 fette da 80 mm)
    cone = trimesh.creation.cone(radius=400, height=320, sections=64)
    # base squadrata per dare una sagoma piu' interessante
    box = trimesh.creation.box(extents=[700, 500, 80])
    box.apply_translation([0, 0, 40])
    # uno sporto laterale a meta' altezza
    arm = trimesh.creation.box(extents=[600, 160, 120])
    arm.apply_translation([300, 0, 180])

    mesh = trimesh.util.concatenate([cone, box, arm])
    mesh.export(path)
    print(f"Scritto {path}: ingombro {mesh.extents}")


if __name__ == "__main__":
    main()
