"""Registry of task families. Add a new family by writing a module with the same 5 functions."""
from . import bar, clock, grid, line, pie, table
from .objects import Count, Spatial


def _wrap(mod):
    name = getattr(mod, "NAME")
    return name, mod


FAMILIES = dict(_wrap(m) for m in (bar, line, pie, Count, Spatial, table, clock, grid))
DIFFICULTIES = ["easy", "medium", "hard"]

# How close a pixel-derived answer must be to the stored answer to count as verified.
VERIFY_TOL = {"number": 1.5, "time": 1}
