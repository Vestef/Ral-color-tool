"""STL CNC layered-milling slicer + sheet nesting.

Affetta un modello STL in fette di spessore costante (pensate per la
fresatura a strati su CNC a 3 assi) ed effettua il nesting delle sagome
risultanti su una lastra di lavorazione di dimensioni date.
"""

from .slicer import Slab, slice_mesh
from .nesting import Placement, Sheet, nest

__all__ = ["Slab", "slice_mesh", "Placement", "Sheet", "nest"]
