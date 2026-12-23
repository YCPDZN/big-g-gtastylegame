"""
The part of London you can walk round, and how the map's degrees become the game's metres.

Everything is in metres east (x) and north (y) of Big Ben, like Westminster. The city is cut into square cells: the game loads the
ones near the player and drops the rest. Westminster itself (REGION) was built first, by Tools/Blender, and isn't rebuilt here.
"""
import math

from shapely.geometry import LineString, box
from shapely.ops import unary_union

LAT, LON = 51.500729, -0.124625
KX, KY = 69423.6, 111275.0          # metres to a degree here, fitted to the streets Westminster was built from
CELL = 300

# Waterloo Bridge cuts across the corner of Westminster, which was built without it: the new city has that strip
SPAN = LineString([(487, 965), (653, 662), (735, 515)]).buffer(12.5, cap_style=2, join_style=2).intersection(box(-1345, -745, 640, 905))
REGION = box(-1345, -745, 640, 905).difference(SPAN)     # Westminster
AREAS = {                               # in whole cells
    "West End and the City": box(-1800, 300, 4800, 2400),
    "West End, river": box(-1800, 0, 3900, 300),
    "South Bank": box(600, -300, 3900, 0),
    "Lambeth to Brixton": box(-600, -4800, 1500, 0),
}
PLAY = unary_union([REGION] + list(AREAS.values()))
NEW = PLAY.difference(REGION)
SKYLINE = 1100.0        # how far past the edge the city carries on as scenery; the haze hides what is further
TOWERS = 2600.0         # towers can be seen from further off


def metres(lon, lat):
    return (lon - LON) * KX, (lat - LAT) * KY


def degrees(x, y):
    return LON + x / KX, LAT + y / KY


def cell_of(x, y):
    return math.floor(x / CELL), math.floor(y / CELL)


def cell_box(i, j):
    return box(i * CELL, j * CELL, (i + 1) * CELL, (j + 1) * CELL)


def far_cells():
    """The cells the game can draw from far off: the new city, Westminster, and the scenery past the edges."""
    x0, y0, x1, y1 = PLAY.buffer(SKYLINE).bounds
    (a, b), (c, d) = cell_of(x0, y0), cell_of(x1, y1)
    return [(i, j) for i in range(a, c + 1) for j in range(b, d + 1) if cell_box(i, j).distance(PLAY) < SKYLINE - 150]


def cells():
    """The cells that hold some of the new city."""
    x0, y0, x1, y1 = NEW.bounds
    a, b = cell_of(x0, y0)
    c, d = cell_of(x1 - 1, y1 - 1)
    return [(i, j) for i in range(a, c + 1) for j in range(b, d + 1) if cell_box(i, j).intersection(NEW).area > 1]
