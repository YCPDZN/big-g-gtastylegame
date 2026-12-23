"""
The plan of London round Westminster: ground, streets, traffic lanes, lights, pavements, parking, props, districts and the maps.

    python Tools/London/london_plan.py <project root>       (needs shapely, numpy and Pillow)

It starts from london_data.json.gz (see london_data.py) and joins every street that runs off the edge of Westminster to the same
street in the new city, so traffic, people and the player go from one to the other without noticing. Seeded: the same city every time.
Coordinates are (east, north) in metres from Big Ben. london_build.py turns the plan into geometry.
"""
import collections
import gzip
import heapq
import json
import math
import os
import pickle
import random
import sys
import time

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, substring, unary_union
from shapely.prepared import prep

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "Blender")]
import london_area as A  # noqa: E402
from london_plan_tools import spread  # noqa: E402
import westminster_plan as W  # noqa: E402

SEED = 1666
KERB, WATER_Z = W.KERB, W.WATER_Z
REGION, NEW, PLAY = A.REGION, A.NEW, A.PLAY
with gzip.open(os.path.join(HERE, "london_data.json.gz"), "rt", encoding="utf8") as _f:
    DATA = json.load(_f)
parts, lines, polygon = W.parts, W.lines, W.polygon


_started = time.time()


def step(name):
    print(f"{time.time() - _started:5.1f} s  {name}", flush=True)


def points(flat):
    return list(zip(flat[::2], flat[1::2]))


def tidy(g):
    """Simplifying can make an outline cross itself, which upsets everything after it."""
    return g if g.is_valid else unary_union(parts(shapely.make_valid(g)))


def union(shapes):
    return unary_union([tidy(g) for g in shapes if not g.is_empty])


# ----------------------------------------------------------------------------- water and buildings

_osm_river = union([polygon(r) for r in DATA["river"]])
_old_river = W.RIVER.intersection(REGION)
RIVER = union([_osm_river.difference(REGION), _old_river]).buffer(0.05).buffer(-0.05)
RIVER = union([p for p in parts(RIVER) if p.area > 300])
PONDS = union([polygon(r) for r in DATA["ponds"]]).intersection(NEW).difference(RIVER.buffer(1))

BUILDINGS = []
_old_solid = STRtree([b["g"] for b in W.STANDING])
for _b in DATA["buildings"]:
    _g = polygon(_b["p"])
    if _g.is_empty or _g.geom_type != "Polygon" and not parts(_g):
        continue
    _dup = sum(W.STANDING[i]["g"].intersection(_g).area for i in _old_solid.query(_g)) if _g.distance(REGION) < 60 else 0
    if _dup > 0.3 * _g.area:                     # Westminster has it already
        continue
    if _g.intersection(RIVER).area > 0.5 * _g.area and _b.get("k") not in ("commercial", "office"):
        continue                                 # piers and moored things
    BUILDINGS.append(dict(_b, g=_g))
GROUNDED = [b for b in BUILDINGS if b.get("b", 0) < 3 and b.get("k") not in ("roof",)]
_fat = [b["g"].buffer(0.6, join_style=2) for b in GROUNDED if b["g"].area > 25]
_fat_tree = STRtree(_fat)
_tree = STRtree([b["g"] for b in GROUNDED])


def near_building(x, y, margin):
    return len(_tree.query(Point(x, y), predicate="dwithin", distance=margin)) > 0


step("buildings")

# ----------------------------------------------------------------------------- streets

# width and lanes each way: for a two-way street, and for a one-way one
SIZES = {"motorway": ((14, 2), (7.2, 2)), "trunk": ((14, 2), (7.2, 2)), "primary": ((14, 2), (7.2, 2)), "secondary": ((11, 1), (7.2, 2)), "tertiary": ((11, 1), (6.4, 1)),
         "unclassified": ((9, 1), (6.4, 1)), "residential": ((9, 1), (6.4, 1)), "living_street": ((5.4, 1), (4.2, 1)), "service": ((5.4, 1), (4.2, 1)), "unknown": ((5.4, 1), (4.2, 1))}
MAIN = {"trunk", "primary", "secondary", "tertiary"}       # never shut: buses go down the ones that cars may not
LADDER = (14, 12.8, 11, 9, 7.2, 6.4, 5.4, 4.2, 3.6)


def room(g):
    """How much space there is between the buildings on either side: the narrow quarter of the street decides."""
    n = max(3, int(g.length // 7))
    at = [g.interpolate((i + 0.5) / n, normalized=True) for i in range(n)]
    ix, d = _tree.query_nearest(at, max_distance=14, return_distance=True, all_matches=False)
    far = np.full(n, 14.0)
    far[ix[0]] = d
    return 2 * float(np.percentile(far, 25))


def sized(r, g):
    (w, l), one = SIZES[r["k"]][1 if r.get("ow") else 0], bool(r.get("ow"))
    if r.get("w") and w - 4 < r["w"] < w:
        w = min(LADDER, key=lambda v: abs(v - r["w"]))
    space = room(g) - 3.4
    if space < w:
        w = max([v for v in LADDER if v <= space], default=0)
    w = max(w, 3.6 if one else 5.4)
    if l == 2 and w < (6.4 if one else 12.8):
        l = 1
    return w, l


def border_ends():
    """Where Westminster's streets stop at the edge of its map."""
    out = []
    for r in W.ROADS:
        for end, node in ((0, r["a"]), (-1, r["b"])):
            p = r["c"][end]
            if REGION.boundary.distance(Point(p)) < 0.6 and r["foot"] in (0, 2):
                out.append((p, node, r))
    return out


def plan_roads():
    inside, roads = prep(REGION.buffer(-0.01)), []
    ends = border_ends()
    taken, new_ends = set(), []
    fresh = iter(range(500000, 900000))
    for r in DATA["roads"]:
        whole = LineString(points(r["c"]))
        left = whole.difference(REGION).intersection(PLAY) if whole.intersects(REGION) or not PLAY.contains(whole) else whole
        for g in lines(left):
            if g.length < 1.5:
                continue
            c = list(g.coords)
            if whole.project(Point(c[0])) > whole.project(Point(c[-1])):
                c = c[::-1]
            q = dict(n=r.get("n"), k=r["k"], ow=r.get("ow", 0), foot=2 if (r.get("shut") and r["k"] not in MAIN) or r["k"] in ("service", "unknown", "living_street") else 0, a=100000 + r["a"], b=100000 + r["b"], c=c)
            q["w"], q["l"] = sized(r, LineString(c))
            for key, i, first in (("a", 0, 0), ("b", -1, -1)):
                if math.dist(c[i], whole.coords[first]) > 0.2:             # cut short: at Westminster, or at the edge of the world
                    q[key] = next(fresh)
                    if REGION.boundary.distance(Point(c[i])) < 0.5:
                        new_ends.append((q, key, i))
                    else:
                        q["edge" + key] = 1
            roads.append(q)
    # the same street on both sides of the line, nearest first
    pairs = sorted(((math.dist(q["c"][i], p) + (0 if q["n"] == old["n"] else 4), m, k) for m, (q, _, i) in enumerate(new_ends) for k, (p, _, old) in enumerate(ends)), key=lambda t: t[0])
    used = set()
    for d, m, k in pairs:
        if d > 12 or m in used or k in taken:
            continue
        used.add(m)
        taken.add(k)
        q, key, i = new_ends[m]
        p, node, old = ends[k]
        q[key] = node
        q["c"][i] = tuple(p)
        q["w"], q["l"], q["joins"] = old["w"], old["l"], 1
        if not q["ow"] and not old["ow"] and old["foot"] == 2 and q["foot"] == 0:
            old["foot"] = 0                                                # it leads somewhere now
        elif q["foot"] == 0 and old["foot"] == 2:
            old["foot"], old["ow"] = 0, q["ow"]
            if q["ow"] and (key == "b") == (old["c"][-1] == p or tuple(old["c"][-1]) == tuple(p)):   # runs the other way: turn the old one round
                old["c"], old["a"], old["b"] = old["c"][::-1], old["b"], old["a"]
                old["g"] = LineString(old["c"])
            if q["ow"]:
                old["l"] = q["l"] = 1
    print(f"streets that reach Westminster's edge: {len(ends)} there, {len(new_ends)} here, {len(used)} joined")
    for m, (q, key, i) in enumerate(new_ends):
        if m not in used:
            q["foot"] = 2
    for r in roads:
        r["g"] = LineString(r["c"])
    shut = {(round(ends[k][0][0]), round(ends[k][0][1])) for k in range(len(ends)) if k not in taken}
    return [r for r in roads if r["g"].length > 1.5], shut, fresh


def cross_roads(roads, fresh):
    """The land is flat, so a flyover meets the street below it: give them a junction."""
    cars = [r for r in roads if r["foot"] == 0]
    tree = STRtree([r["g"] for r in cars])
    cuts = collections.defaultdict(list)
    for i, r in enumerate(cars):
        for j in tree.query(r["g"], predicate="crosses"):
            if j <= i or {r["a"], r["b"]} & {cars[j]["a"], cars[j]["b"]}:
                continue
            p = r["g"].intersection(cars[j]["g"])
            for q in getattr(p, "geoms", [p]):
                if q.geom_type != "Point":
                    continue
                s, t = r["g"].project(q), cars[j]["g"].project(q)
                if 6 < s < r["g"].length - 6 and 6 < t < cars[j]["g"].length - 6:
                    node = next(fresh)
                    cuts[i].append((s, node))
                    cuts[int(j)].append((t, node))
    out = [r for r in roads if r["foot"] != 0]
    for i, r in enumerate(cars):
        at = [(0.0, r["a"])] + sorted(cuts[i]) + [(r["g"].length, r["b"])]
        for (s, a), (t, b) in zip(at, at[1:]):
            g = substring(r["g"], s, t)
            if g.length > 0.5:
                out.append(dict(r, a=a, b=b, g=g, c=list(g.coords)))
    print("streets crossing without a junction:", sum(map(len, cuts.values())) // 2)
    return out


ROADS, SHUT_ENDS, _fresh = plan_roads()
ROADS = cross_roads(ROADS, _fresh)
CARS = [r for r in ROADS if r["foot"] == 0]


def mainland():
    """Traffic keeps to the streets that all join up."""
    group = {}

    def root(n):
        while group.setdefault(n, n) != n:
            group[n] = group[group[n]]
            n = group[n]
        return n
    old = [r for r in W.ROADS if r["foot"] == 0]
    for r in CARS + old:
        group[root(r["a"])] = root(r["b"])
    size = collections.Counter(root(r["a"]) for r in CARS + old)
    main = size.most_common(1)[0][0]
    for r in CARS:
        if root(r["a"]) != main:
            r["foot"] = 2
    return [r for r in CARS if r["foot"] == 0], old


CARS, OLD_CARS = mainland()
OPENED = [r for r in OLD_CARS if not any(r is q for q in W.CARS)]      # Westminster's dead ends, which have no white lines yet
for r in ROADS:
    if r["foot"] == 0 and r["l"] == 1 and r["ow"] and r["w"] >= 6.4:
        r["side"] = 1 if hash((round(r["c"][0][0]), round(r["c"][0][1]))) % 2 else -1       # parked cars on one side, traffic on the other
        r["o"] = [-0.85 * r["side"]]
ALL_CARS = CARS + OLD_CARS
NODES, NODE_AT = W.meet(ALL_CARS)
W.set_axes(NODES)
NODE_ID = {n: i for i, n in enumerate(sorted(NODES))}

# traffic lights where the map has them
_lights = STRtree([Point(p) for p in DATA["signals"] + DATA["crossing_lights"]])
_mine = {n for r in CARS for n in (r["a"], r["b"])} - {n for r in W.ROADS for n in (r["a"], r["b"])}
SIGNALS = {n for n in _mine if len(NODES[n]) >= 3 and sum(a.hw >= 3.2 for a in NODES[n]) >= 2 and len(_lights.query(Point(NODE_AT[n]), predicate="dwithin", distance=20))}
_order = sorted(SIGNALS, key=lambda n: (-len(NODES[n]), -max(a.hw for a in NODES[n]), n))
_kept = [NODE_AT[n] for n in W.SIGNALS]
for n in _order:                    # not two sets of lights within a car's length of each other
    if any(math.dist(NODE_AT[n], p) < 32 for p in _kept):
        SIGNALS.discard(n)
    else:
        _kept.append(NODE_AT[n])
NEW_SIGNALS = set(SIGNALS)
SIGNALS |= W.SIGNALS


def through(lanes):
    """The lanes with a way on from their end, and from the end of that, and so on: nothing may drive to the end of a cul-de-sac and vanish."""
    before = collections.defaultdict(list)
    for i, l in enumerate(lanes):
        for n in l["n"]:
            before[n].append(i)
    ways, stuck = [len(l["n"]) for l in lanes], [i for i, l in enumerate(lanes) if not l["n"]]
    gone = set(stuck)
    while stuck:
        for i in before[stuck.pop()]:
            ways[i] -= 1
            if not ways[i]:
                gone.add(i)
                stuck.append(i)
    number = {old: new for new, old in enumerate(i for i in range(len(lanes)) if i not in gone)}
    return [dict(l, n=[number[n] for n in l["n"] if n in number]) for i, l in enumerate(lanes) if i in number]


LANES = through(W.plan_lanes(ALL_CARS, NODES, SIGNALS, NODE_ID))

step("streets and lanes")

# ----------------------------------------------------------------------------- bridges


def plan_decks():
    """Whatever takes a street or a footpath over the river: (outline, name, walkway or not)."""
    wet = prep(RIVER)
    streets, feet = collections.defaultdict(list), collections.defaultdict(list)
    for r in ROADS:
        if wet.intersects(r["g"]) and r["g"].intersection(RIVER).length > 4:
            streets[r["n"] or "a bridge"].append(r["g"].buffer(r["w"] / 2 + (3.2 if r["g"].intersection(RIVER).length > 80 else 2.0), cap_style=2))
    for p in DATA["paths"]:
        g = LineString(points(p["c"]))
        over = g.intersection(RIVER)
        if over.is_empty or over.length < 4 or REGION.contains(over) or p["k"] == "steps":
            continue
        feet["footbridge"].append(g.buffer(2.0 if over.length > 60 else 1.5, cap_style=2))
    out = []
    for name, gs in streets.items():
        whole = union(gs).buffer(2.5).buffer(-2.5)
        for p in parts(whole.intersection(RIVER.buffer(3)).intersection(NEW)):
            if p.intersection(RIVER).area > 20:
                out.append((p, name, False))
    roads = union([d[0] for d in out])
    for p in parts(union(feet["footbridge"]).difference(roads.buffer(0.3)).intersection(RIVER.buffer(2)).intersection(NEW)):
        if p.intersection(RIVER).area > 12 and p.intersection(RIVER).area > 0.4 * p.area:
            out.append((p, "footbridge", True))
    return out


DECKS = plan_decks()
DECK = union([d[0] for d in DECKS])

step("bridges")

# ----------------------------------------------------------------------------- ground

TILE, MARGIN = 2 * A.CELL, 30.0


def nearby(tree, shapes, area):
    return union([shapes[i] for i in tree.query(area, predicate="intersects")])


_strip = lambda r, d: r["g"].buffer(d, quad_segs=3)
_paths = [p for p in DATA["paths"] if not p["up"]]
_walk_shapes = [LineString(points(p["c"])).buffer(1.5, quad_segs=2) for p in _paths if p["k"] != "steps"]
_track_shapes = [polygon(g) for g in DATA["trackbed"]] + [LineString(points(r["c"])).buffer(2.4, quad_segs=2) for r in DATA["rails"] if not r["up"]]
_IN = {name: (STRtree(shapes), shapes) for name, shapes in dict(
    road=[_strip(r, r["w"] / 2) for r in ROADS] + [_strip(r, r["w"] / 2) for r in W.ROADS if r["g"].distance(REGION.boundary) < 1], core=[_strip(r, max(1.8, r["w"] / 2 - 0.9)) for r in CARS],
    solid=_fat, river=parts(RIVER), deck=[d[0] for d in DECKS], pond=parts(PONDS), walk=_walk_shapes, track=_track_shapes,
    green=[polygon(g) for g in DATA["green"]], wood=[polygon(g) for g in DATA["wood"]], square=[polygon(g) for g in DATA["square"] + DATA["trackbed"]]).items()}
_south = union([box(-600, -4800, 1500, -1100), box(3700, 1000, 4800, 2400)])           # terraces with gardens behind them


def lay(tile):
    """What the ground is made of in one square of the city. Worked out a little beyond its edges, so that the squares fit together."""
    area = tile.buffer(MARGIN, join_style=2)
    get = {k: nearby(t, shapes, area).intersection(area) for k, (t, shapes) in _IN.items()}
    new = NEW.intersection(area)
    river, deck, pond, solid, walk = get["river"], get["deck"], get["pond"], get["solid"], get["walk"]
    road = get["road"].buffer(4.0, quad_segs=4).buffer(-4.0, quad_segs=4)                   # rounded kerbs at the corners
    road = road.difference(solid).union(get["core"]).difference(river.difference(deck)).difference(pond).intersection(new)
    road = tidy(union([p for p in parts(road.buffer(0)) if p.area > 30]).simplify(0.08))
    yards = _south.intersection(new).difference(union([road.buffer(6.5, quad_segs=2), solid, walk.buffer(1, quad_segs=2), get["square"]])).buffer(-3, quad_segs=2).buffer(3, quad_segs=2)
    green = union([get["green"].buffer(1.5, quad_segs=2).buffer(-1.5, quad_segs=2), yards]).intersection(new)
    green = green.difference(union([road.buffer(2.2, quad_segs=3), solid, river.buffer(3, quad_segs=2), pond, deck]))
    green = tidy(union([p for p in parts(green.buffer(-0.8, quad_segs=2).buffer(0.8, quad_segs=2)) if p.area > 30]).simplify(0.2))
    paths = tidy(walk.intersection(green.buffer(2, quad_segs=2)).difference(union([road, solid, pond, river])).simplify(0.15))
    paths = union([p for p in parts(paths) if p.area > 6])
    track = get["track"].intersection(new).difference(union([road.buffer(1, quad_segs=2), river.buffer(1, quad_segs=2), pond])).simplify(0.4)
    track = tidy(track)
    grass = green.difference(union([paths, track]))
    gravel = union([paths, track]).difference(grass)
    paving = new.difference(river).union(deck.intersection(new)).difference(union([road, grass, gravel, pond]))
    # where people walk: along the pavement, a stride from the kerb, and down the alleys and park paths
    wet = union([river.buffer(1.0, quad_segs=2).difference(deck.buffer(-0.6)), pond])
    inside = NEW.buffer(-4).intersection(tile)
    no = union([solid.buffer(-0.35, join_style=2), wet, get["track"].difference(road)])
    kerb = []
    for p in parts(road.buffer(1.5, quad_segs=3)):
        kerb += [LineString(ring.coords).simplify(0.4) for ring in [p.exterior] + list(p.interiors)]
    kerb = union(kerb).intersection(inside).difference(no) if kerb else LineString()
    lanes = union([LineString(points(p["c"])) for p in (_paths[i] for i in _path_tree.query(area))]).intersection(inside).difference(union([no, road.buffer(2.6, quad_segs=2)]))
    cut = lambda g: union(parts(g.intersection(tile)))
    merge = lambda g: lines(linemerge(g) if g.geom_type == "MultiLineString" else g)
    return dict(verge=cut(road.buffer(0.3, quad_segs=2)), bushy=cut(union([paths.buffer(2.4, quad_segs=2), road.buffer(3, quad_segs=2)])), road=cut(road), green=cut(green), grass=cut(grass), gravel=cut(gravel), paving=cut(paving), paths=cut(paths), yards=cut(yards.intersection(grass)), wood=cut(get["wood"].intersection(grass)),
                kerb=merge(kerb), alleys=merge(lanes))


_path_tree = STRtree([LineString(points(p["c"])) for p in _paths])
_x0, _y0, _x1, _y1 = NEW.bounds
TILES = [box(x, y, x + TILE, y + TILE) for x in range(int(_x0), int(_x1), TILE) for y in range(int(_y0), int(_y1), TILE)]
TILES = [t for t in TILES if t.intersection(NEW).area > 1]


_laid = spread(lay, TILES)
LAID = {(int(t.bounds[0]) // TILE, int(t.bounds[1]) // TILE): g for t, g in zip(TILES, _laid)}           # the ground, by square


def ground(kind):
    return [p for t in _laid for p in parts(t[kind])]


def on(kind, x, y):
    t = LAID.get((int(x // TILE), int(y // TILE)))
    return t is not None and not t[kind].is_empty and shapely.contains_xy(t[kind], x, y)


for _t in _laid:
    for _k in ("green", "verge", "bushy"):
        shapely.prepare(_t[_k])
step("ground laid")
KERB_LINES, ALLEYS = [l for t in _laid for l in t["kerb"]], [l for t in _laid for l in t["alleys"]]

# Where a street and a building disagree the building gives way; where the street really goes through, it gets an archway.
_core_tree, _core_shapes = _IN["core"]
for _b in BUILDINGS:
    if _b.get("b", 0) > 6:
        continue
    hits = [_core_shapes[i] for i in _core_tree.query(_b["g"], predicate="dwithin", distance=0.7)]
    if not hits:
        continue
    way = union(hits).buffer(0.7, quad_segs=2)
    left = _b["g"].difference(way)
    big = [p for p in parts(left) if p.area > 0.12 * _b["g"].area and p.area > 25]
    if len(big) >= 2 and _b.get("h", 12) > 9 and left.area > 0.45 * _b["g"].area:
        _b["arch"] = way
    else:
        big = [p.simplify(0.3) for p in parts(left.buffer(-0.7, join_style=2).buffer(0.7, join_style=2)) if p.area > 10]
        _b["g"] = union(big) if big else Polygon()
BUILDINGS = [b for b in BUILDINGS if not b["g"].is_empty]

step("buildings trimmed")

# ----------------------------------------------------------------------------- the railway on its arches

VIADUCT_Z = 7.2
VIADUCT = union([LineString(points(r["c"])).buffer(2.7, cap_style=2) for r in DATA["rails"] if r["up"]]).buffer(1.6).buffer(-1.6).intersection(NEW)
_line = prep(VIADUCT)
VIADUCT = union([p for p in parts(VIADUCT.difference(union([b["g"].buffer(0.2, join_style=2) for b in BUILDINGS if b.get("k") != "train_station" and b["g"].area > 60 and _line.intersects(b["g"])]))) if p.area > 40]).simplify(0.25)
_near = VIADUCT.buffer(5)
_gaps = union([union([t["road"].intersection(_near) for t in _laid if t["road"].intersects(_near)]).buffer(1.6), RIVER.buffer(1), nearby(_IN["walk"][0], _walk_shapes, _near).buffer(0.7)])
ARCHES = VIADUCT.difference(_gaps).buffer(-0.8).buffer(0.8).intersection(VIADUCT)          # brick to the ground here, girders in the gaps
ARCHES = union([p for p in parts(ARCHES) if p.area > 12])
_arches = prep(ARCHES)

step("railway")

# ----------------------------------------------------------------------------- crossings and pavements


def side_road(x, y, within=9.0):
    """The street a spot is on: (street, distance along it)."""
    i = _cars.query_nearest(Point(x, y), max_distance=within, all_matches=False)
    if len(i) == 0:
        return None
    r = CARS[int(i[0])]
    return r, r["g"].project(Point(x, y))


_cars = STRtree([r["g"] for r in CARS])
CROSSINGS = []           # at the lights: (centre, unit direction away from the junction, half width, arm)
for n in sorted(NEW_SIGNALS):
    for a in NODES[n]:
        g = a.road["g"]
        if g.length < a.trim + 14:
            continue
        s = a.trim + 2.6
        p, q = g.interpolate(s if a.start else g.length - s), g.interpolate(s + 2 if a.start else g.length - s - 2)
        CROSSINGS.append(((p.x, p.y), W._unit((q.x - p.x, q.y - p.y)), a.hw, a))
ZEBRAS = []              # (centre, unit direction along the street, half width)
for x, y in DATA["zebras"]:
    hit = side_road(x, y)
    if not hit or not 7 < hit[1] < hit[0]["g"].length - 7:
        continue
    r, s = hit
    p, q = r["g"].interpolate(s), r["g"].interpolate(s + 1)
    if all(math.dist((p.x, p.y), z[0]) > 14 for z in ZEBRAS) and all(math.dist((p.x, p.y), c[0]) > 14 for c in CROSSINGS):
        ZEBRAS.append(((p.x, p.y), W._unit((q.x - p.x, q.y - p.y)), r["w"] / 2))

_all_solid = [b["g"].buffer(-0.15) for b in BUILDINGS if b.get("b", 0) < 2 and b.get("k") != "roof" and "arch" not in b] + [b["g"].buffer(-0.15) for b in W.STANDING if "arch" not in b]
_all_solid += parts(ARCHES) + parts(RIVER.difference(DECK).difference(W._deck).buffer(-0.5)) + parts(PONDS.buffer(-0.3))
_walls = STRtree(_all_solid)


def clear(p, q):
    return len(_walls.query(LineString([p, q]), predicate="intersects")) == 0


def plan_walks():
    nodes, edges, index = [], set(), {}

    def node(x, y):
        key = (round(x * 2), round(y * 2))
        if key not in index:
            index[key] = len(nodes)
            nodes.append((x, y))
        return index[key]

    def link(a, b):
        if a != b:
            edges.add((min(a, b), max(a, b)))

    loops = []
    for l in KERB_LINES:
        l = l.difference(ARCHES) if _arches.intersects(l) else l
        loops += [q for q in lines(l) if q.length > 6]
    tree = STRtree(loops)
    stops, pairs = [set() for _ in loops], []
    across = [(c, d, hw) for c, d, hw, _ in CROSSINGS] + ZEBRAS
    for flat in DATA["crossings"]:
        c = points(flat)
        m = LineString(c).interpolate(0.5, normalized=True)
        hit = side_road(m.x, m.y)
        if hit:
            r, s = hit
            p, q = r["g"].interpolate(max(0, s - 0.5)), r["g"].interpolate(s + 0.5)
            d = W._unit((q.x - p.x, q.y - p.y))
            if d:
                across.append(((p.x, p.y), d, r["w"] / 2))
    for (cx, cy), d, hw in across:
        ends = []
        for s in (1, -1):
            p = Point(cx - d[1] * s * (hw + 1.5), cy + d[0] * s * (hw + 1.5))
            i = int(tree.nearest(p))
            if loops[i].distance(p) < 3.5:
                t = round(loops[i].project(p), 2)
                stops[i].add(t)
                ends.append((i, t))
        if len(ends) == 2:
            pairs.append(ends)
    made = {}
    for i, l in enumerate(loops):
        ts = {0.0, round(l.length, 2)} | stops[i]
        d = 0.0
        c = list(l.coords)
        for a, b in zip(c, c[1:]):
            d += math.dist(a, b)
            ts.add(round(min(d, l.length), 2))
        ts = sorted(ts)
        thin = [ts[0]]
        for t in ts[1:]:                                  # points a stride apart are no use to anybody
            if t - thin[-1] > 1.6 or t in stops[i] or t == ts[-1]:
                thin.append(t)
        full = []
        for a, b in zip(thin, thin[1:]):
            k = max(1, int((b - a) // 26))
            full += [a + (b - a) * j / k for j in range(k)]
        full.append(thin[-1])
        prev = None
        for t in full:
            p = l.interpolate(t)
            m = node(p.x, p.y)
            made[(i, round(t, 2))] = m
            if prev is not None:
                link(prev, m)
            prev = m
    for a, b in pairs:
        if a in made and b in made:
            link(made[a], made[b])
    # alleys, squares and park paths, away from the pavements that are there already
    net = union(ALLEYS).difference(ARCHES)
    net = linemerge(net) if net.geom_type == "MultiLineString" else net
    for l in lines(net):
        if l.length < 5:
            continue
        k, prev = max(1, int(l.length // 20)), None
        for j in range(k + 1):
            p = l.interpolate(l.length * j / k)
            m = node(p.x, p.y)
            if prev is not None:
                link(prev, m)
            prev = m
    # Westminster's own
    first = len(nodes)
    nodes += list(W.WALK_NODES)
    edges.update((a + first, b + first) for a, b in W.WALK_EDGES)

    group = list(range(len(nodes)))

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    for a, b in edges:
        group[root(a)] = root(b)
    # join what is a few steps apart with nothing in between, nearest first
    from scipy.spatial import cKDTree
    xy = np.array(nodes)
    near = cKDTree(xy).query_pairs(18.0, output_type="ndarray")
    d = np.hypot(*(xy[near[:, 0]] - xy[near[:, 1]]).T)
    joins = 0
    for k in np.argsort(d):
        a, b = int(near[k, 0]), int(near[k, 1])
        if root(a) == root(b) or not clear(nodes[a], nodes[b]):
            continue
        link(a, b)
        group[root(a)] = root(b)
        joins += 1
    # One piece is not enough: without a way over the road where the map has none, it can be miles round to the other side.
    beside = collections.defaultdict(list)
    for a, b in edges:
        beside[a].append(b)
        beside[b].append(a)

    def walk(start, wanted, limit=160.0):
        """Which of the wanted can't be walked to within the limit."""
        wanted, best, todo = set(wanted), {start: 0.0}, [(0.0, start)]
        while todo and wanted:
            far, i = heapq.heappop(todo)
            if far > best[i]:
                continue
            wanted.discard(i)
            for j in beside[i]:
                e = far + math.dist(nodes[i], nodes[j])
                if e < limit and e < best.get(j, limit):
                    best[j] = e
                    heapq.heappush(todo, (e, j))
        return wanted

    others = collections.defaultdict(list)
    for a, b in near.tolist():
        others[a].append(b)
    starts = sorted(others)
    parted = [ab for some in spread(lambda block: [(a, b) for a in block for b in walk(a, others[a])], [starts[i:i + 2000] for i in range(0, len(starts), 2000)]) for ab in some]
    short = 0
    for a, b in sorted(parted, key=lambda ab: math.dist(nodes[ab[0]], nodes[ab[1]])):
        if root(a) == root(b) and walk(a, [b]) and clear(nodes[a], nodes[b]):
            link(a, b)
            beside[a].append(b)
            beside[b].append(a)
            short += 1
    size = collections.Counter(root(i) for i in range(len(nodes)))
    main, count = size.most_common(1)[0]
    print(f"pavements: {len(nodes)} points, {joins} gaps joined, {short} short cuts over the road, {count} in one piece")
    keep = [i for i in range(len(nodes)) if root(i) == main]
    ren = {o: i for i, o in enumerate(keep)}
    return [nodes[o] for o in keep], sorted((ren[a], ren[b]) for a, b in edges if a in ren and b in ren)


WALK_NODES, WALK_EDGES = plan_walks()
step("pavements")

# ----------------------------------------------------------------------------- parking and props


def plan_parking():
    r = random.Random(SEED + 2)
    out = list(W.PARKING)
    busy = STRtree([Point(p) for p in [c[0] for c in CROSSINGS] + [z[0] for z in ZEBRAS] + DATA["bus"]])
    for road in CARS:
        if road["w"] == 9 and not road["ow"]:
            sides = [(1, 3.45), (-1, 3.45)]
        elif "side" in road:
            sides = [(road["side"], road["w"] / 2 - 1.05)]
        else:
            continue
        for side, off in sides:
            if len(road["mid"]) < 2 or LineString(road["mid"]).length < 24:
                continue
            l = LineString(W.offset(road["mid"] if side > 0 else road["mid"][::-1], off))
            t = 9.0
            while t < l.length - 9:
                if r.random() < 0.40:
                    p, q = l.interpolate(t), l.interpolate(t + 1)
                    if not near_building(p.x, p.y, 1.3) and not len(busy.query(p, predicate="dwithin", distance=9)):
                        out.append([round(p.x, 2), 0.0, round(p.y, 2), round(math.degrees(math.atan2(q.x - p.x, q.y - p.y)), 1)])
                t += 6.4
    return out


PARKING = plan_parking()
step("parking")
LEAFY = prep(union([box(-600, -4800, 1500, -745), box(3700, 1000, 4800, 2400)]))


def plan_props():
    r = random.Random(SEED + 1)
    out, taken = [], collections.defaultdict(list)
    new_p, wet_p = prep(NEW.buffer(-1)), prep(RIVER.union(PONDS))
    arch_p = prep(ARCHES.buffer(1.5))
    shapely.prepare(DECK)
    face = W.face

    def put(kind, x, y, yaw, z=None, gap=1.2, building=0.5, road=True, **more):
        pt = Point(x, y)
        gx, gy = int(x // 8), int(y // 8)
        if not new_p.contains(pt) or any(math.hypot(x - a, y - b) < gap for i in (-1, 0, 1) for j in (-1, 0, 1) for a, b in taken[(gx + i, gy + j)]) or near_building(x, y, building):
            return False
        if road and on("verge", x, y) or arch_p.contains(pt) or (wet_p.contains(pt) and not DECK.contains(pt)):
            return False
        taken[(gx, gy)].append((x, y))
        out.append(dict(t=kind, x=x, y=y, z=(0.1 if on("green", x, y) else KERB) if z is None else z, r=yaw, **more))
        return True

    def along(g, step):
        n = max(1, int(g.length // step))
        for i in range(n):
            t = (i + 0.5) * g.length / n
            p, q = g.interpolate(t), g.interpolate(min(g.length, t + 0.5))
            d = W._unit((q.x - p.x, q.y - p.y))
            if d:
                yield i, p.x, p.y, d

    # traffic lights: on the left-hand kerb at each stop line, facing the traffic they stop
    for n in sorted(NEW_SIGNALS):
        for a in NODES[n]:
            road = a.road
            if road["ow"] and a.start:
                continue
            g, s = road["g"], a.trim + 0.4
            p = g.interpolate(s if a.start else g.length - s)
            q = g.interpolate(s + 1 if a.start else g.length - s - 1)
            d = W._unit((q.x - p.x, q.y - p.y))
            for side in ((1, -1) if road["l"] >= 2 else (1,)):
                for out_by, back in ((0.7, 0), (0.7, 1.5), (1.3, 3), (0.5, 4.5), (2.0, 0)):       # clear of the corner and of the walls
                    o = (a.hw + out_by) * side
                    if put("TrafficSignal", p.x + d[1] * o + d[0] * back, p.y - d[0] * o + d[1] * back, face(*d), z=KERB, gap=0.5, building=0.1, j=NODE_ID[n], a=a.axis):
                        break
    kerbs = STRtree([q["g"] for q in CARS])
    for x, y in DATA["bus"]:
        i = kerbs.query_nearest(Point(x, y), max_distance=16, all_matches=False)
        if not len(i):
            continue
        g, hw = CARS[int(i[0])]["g"], CARS[int(i[0])]["w"] / 2
        t = g.project(Point(x, y))
        if t > g.length - 1.5:
            continue
        p, q = g.interpolate(t), g.interpolate(t + 1)
        d = W._unit((q.x - p.x, q.y - p.y))
        side = 1 if d[0] * (y - p.y) - d[1] * (x - p.x) > 0 else -1
        px, py = p.x - d[1] * side * (hw + 0.8), p.y + d[0] * side * (hw + 0.8)
        if put("BusStop", px, py, face(d[1] * side, -d[0] * side), gap=3, building=0.4):
            put("BusShelter", px - d[1] * side * 1.4 + d[0] * 3.4, py + d[0] * side * 1.4 + d[1] * 3.4, face(d[1] * side, -d[0] * side), gap=3.2, building=1.3)
    # the trees that are really there: planes in the parks and on the big streets, smaller ones elsewhere
    big = STRtree([q["g"] for q in CARS if q["w"] >= 11])
    for x, y in DATA["trees"]:
        pt = Point(x, y)
        grand = on("green", x, y) or len(big.query(pt, predicate="dwithin", distance=16)) > 0
        put(r.choice(("PlaneA", "PlaneB", "PlaneC") if grand and r.random() < 0.8 else ("TreeA", "TreeB", "TreeC")), x, y, round(r.uniform(0, 360), 1), gap=3.6, building=1.6)

    def scatter(area, density, kinds):
        for p in ground(area):
            x0, y0, x1, y1 = p.bounds
            q = prep(p)
            for _ in range(int((x1 - x0) * (y1 - y0) / density)):
                x, y = r.uniform(x0, x1), r.uniform(y0, y1)
                if q.contains(Point(x, y)) and not on("bushy", x, y):
                    put(r.choice(kinds), x, y, round(r.uniform(0, 360), 1), z=0.05, gap=6.0, building=3.0, road=False)
    scatter("wood", 130, ("PlaneA", "PlaneB", "TreeA", "TreeB"))
    scatter("yards", 420, ("TreeA", "TreeB", "TreeC"))
    # street lamps, on alternate sides
    for road in ROADS:
        if road["k"] in ("service", "unknown") and road["g"].length < 40:
            continue
        for i, x, y, d in along(road["g"], 30):
            for s in ((1, -1) if road["l"] == 2 and not road["ow"] else (1 if i % 2 else -1,)):
                o = road["w"] / 2 + 0.6
                put("StreetLamp", x - d[1] * s * o, y + d[0] * s * o, face(d[1] * s, -d[0] * s), gap=2.2, building=0.25)
    for p in _paths:
        if p["k"] == "steps" or len(p["c"]) < 4:
            continue
        for i, x, y, d in along(LineString(points(p["c"])), 34):
            put("RiverLamp", x - d[1] * 1.9, y + d[0] * 1.9, 0.0, gap=9, building=0.4)
    for x, y in DATA["benches"]:
        put("Bench", x, y, round(r.choice((0, 90, 180, 270)) + r.uniform(-8, 8), 1), gap=2.2, building=0.6)
    # the Embankment's dolphins, all the way along the river
    bank = LineString()
    rim = union([LineString(p.exterior.coords) for p in parts(RIVER) if p.area > 60000]).intersection(NEW.buffer(-4)).difference(DECK.buffer(4))
    for l in lines(linemerge(rim) if rim.geom_type == "MultiLineString" else rim):
        for i, x, y, d in along(l, 30):
            nx, ny = d[1], -d[0]
            if RIVER.contains(Point(x + nx, y + ny)):
                nx, ny = -nx, -ny
            put("DolphinLamp", x + nx * 0.35, y + ny * 0.35, face(-nx, -ny), z=1.2, gap=4, building=0.3, road=False)
    for (cx, cy), d, hw, _ in CROSSINGS:
        s = r.choice((1, -1))
        x, y = cx - d[1] * s * (hw + 1.4) + d[0] * 3, cy + d[0] * s * (hw + 1.4) + d[1] * 3
        k = r.random()
        if k < 0.4:
            put("Bin", x, y, 0.0, gap=1.5)
        elif k < 0.55:
            put("PhoneBox", x, y, face(d[1] * s, -d[0] * s), gap=1.6, building=0.5)
    # barriers where streets leave the world
    for road in ROADS:
        for key, end in (("edgea", 0), ("edgeb", 1)):
            g = road["g"]
            if key not in road or g.length < 10:
                continue
            p, q = g.interpolate(6 if end == 0 else g.length - 6), g.interpolate(8 if end == 0 else g.length - 8)
            d = W._unit((q.x - p.x, q.y - p.y))
            k = max(1, int(road["w"] // 2.1))
            for i in range(k):
                o = (i - (k - 1) / 2) * 2.1
                out.append(dict(t="Barrier", x=p.x - d[1] * o, y=p.y + d[0] * o, z=0.0, r=face(*d)))
    return out


PROPS = plan_props()
step("street furniture")


def old_props():
    """Westminster's, less the barriers across streets that go somewhere now, and with the junctions' new numbers."""
    node = {i: n for n, i in W.NODE_ID.items()}
    out = []
    for p in W.PROPS:
        if A.SPAN.buffer(1).contains(Point(p["p"][0], p["p"][2])):
            continue
        if p["t"] == "Barrier":
            x, y = p["p"][0], p["p"][2]
            near = [e for e in border_ends_all if math.dist(e, (x, y)) < 14]
            if near and (round(min(near, key=lambda e: math.dist(e, (x, y)))[0]), round(min(near, key=lambda e: math.dist(e, (x, y)))[1])) not in SHUT_ENDS:
                continue
        out.append(dict(p, j=NODE_ID[node[p["j"]]]) if "j" in p else p)
    return out


border_ends_all = [e[0] for e in border_ends()]
OLD_PROPS = old_props()

# ----------------------------------------------------------------------------- names

DISTRICTS = W.DISTRICTS + [      # name, (west, south, east, north); the smallest one you're standing in wins
    ("Soho", (-1090, 1010, -430, 1640)), ("Chinatown", (-560, 1060, -270, 1240)), ("Leicester Square", (-480, 950, -230, 1130)), ("Piccadilly Circus", (-770, 940, -600, 1080)),
    ("Covent Garden", (-260, 1000, 420, 1620)), ("Fitzrovia", (-1180, 1680, -420, 2400)), ("Bloomsbury", (-420, 1760, 560, 2400)), ("Holborn", (200, 1560, 900, 1960)), ("Mayfair", (-1800, 300, -1010, 1600)),
    ("Marylebone", (-1800, 1560, -1180, 2400)), ("Oxford Street", (-1800, 1560, -400, 1690)), ("Strand", (60, 905, 700, 1230)), ("Temple", (700, 1010, 1250, 1400)), ("Fleet Street", (800, 1370, 1480, 1500)),
    ("Clerkenwell", (560, 1960, 1700, 2400)), ("Smithfield", (1420, 1760, 1820, 2060)), ("Barbican", (1800, 1880, 2420, 2400)), ("City of London", (1200, 880, 3500, 2100)), ("St Paul's", (1650, 1340, 1960, 1590)),
    ("Cannon Street", (1900, 1090, 2600, 1290)), ("Bank", (2380, 1330, 2700, 1560)), ("Monument", (2600, 950, 2800, 1130)), ("Moorgate", (2400, 1700, 2750, 2200)), ("Liverpool Street", (2750, 1750, 3150, 2150)),
    ("Old Street", (1700, 2200, 3100, 2400)), ("Spitalfields", (3100, 1900, 3560, 2400)), ("Brick Lane", (3560, 1800, 3850, 2400)), ("Aldgate", (3250, 1300, 3900, 1780)), ("Whitechapel", (3850, 1400, 4800, 2400)),
    ("Tower Hill", (3150, 900, 3600, 1200)), ("Tower of London", (3200, 660, 3530, 900)), ("Tower Bridge", (3300, 330, 3560, 680)), ("St Katharine Docks", (3530, 560, 3940, 900)), ("Wapping", (3900, 300, 4800, 980)),
    ("Shadwell", (3900, 980, 4800, 1420)), ("Bankside", (1200, 420, 2250, 950)), ("Borough", (1500, -300, 2700, 450)), ("London Bridge", (2250, 380, 2900, 900)), ("Bermondsey", (2700, -300, 3900, 450)),
    ("South Bank", (600, 330, 1250, 1000)), ("Waterloo", (600, -20, 1300, 420)), ("Lambeth", (225, -1450, 1500, 10)), ("Pimlico", (-600, -1500, -60, -745)), ("Vauxhall", (-280, -2000, 480, -1380)),
    ("Nine Elms", (-600, -2700, -230, -1700)), ("Kennington", (700, -2050, 1500, -1050)), ("Oval", (420, -2500, 1050, -1850)), ("South Lambeth", (-300, -2800, 480, -1950)), ("Stockwell", (-420, -3750, 750, -2700)),
    ("Clapham", (-600, -4800, -180, -3600)), ("Brixton", (-180, -4800, 1200, -3700)), ("Loughborough Junction", (1200, -4400, 1500, -3500)), ("Myatt's Fields", (750, -3700, 1500, -2500)),
]
MINOR = {"Horse Guards", "Smith Square", "St Thomas' Hospital", "Lambeth Bridge", "Victoria Street", "Parliament Square", "Westminster Bridge", "Pall Mall", "Embankment", "Whitehall", "10 Downing Street", "County Hall",
         "Westminster Abbey", "Houses of Parliament", "Green Park", "The Mall", "St James's Park", "Lambeth Palace", "Westminster Cathedral", "River Thames"}
PLACES = [(n, p, n in MINOR) for n, p in W.PLACES] + [         # the last is True where the big map has no room for a label
    ("Soho", (-740, 1400), False), ("Oxford Circus", (-1203, 1637), False), ("Piccadilly Circus", (-689, 1012), False), ("Covent Garden", (30, 1290), False), ("Leicester Square", (-350, 1040), True),
    ("BT Tower", (-984, 2290), False), ("Mayfair", (-1560, 1000), False), ("Tottenham Court Road", (-409, 1696), True), ("Holborn", (317, 1823), False), ("Chancery Lane", (893, 1941), True), ("Royal Courts of Justice", (793, 1430), True),
    ("St Paul's Cathedral", (1815, 1452), False), ("Barbican", (2080, 2060), False), ("Bank", (2500, 1420), False), ("Cannon Street", (2379, 1185), False), ("Monument", (2685, 1035), True), ("Liverpool Street", (2923, 1900), False),
    ("Brick Lane", (3690, 2130), False), ("Aldgate", (3440, 1540), False), ("Whitechapel", (4300, 2020), False), ("Tower of London", (3370, 800), False), ("Tower Bridge", (3417, 500), False), ("St Katharine Docks", (3700, 740), True),
    ("Wapping", (4500, 420), False), ("Tate Modern", (1743, 800), False), ("Shakespeare's Globe", (1960, 840), True), ("Borough Market", (2330, 520), True), ("The Shard", (2651, 380), False), ("London Waterloo", (739, 253), False),
    ("Elephant & Castle", (1480, -650), True), ("Imperial War Museum", (1150, -520), False), ("Vauxhall", (40, -1640), False), ("Kennington", (1301, -1400), False), ("The Oval", (640, -1890), False), ("Oval station", (849, -2103), True),
    ("Stockwell", (147, -3173), False), ("Brixton", (700, -4230), False), ("Electric Avenue", (800, -4330), True), ("Brixton Academy", (690, -3930), True), ("Clapham North", (-348, -3942), False), ("Loughborough Junction", (1440, -3836), True),
    ("Myatt's Fields", (1290, -3060), False), ("River Thames", (2900, 740), True)]


PROMENADES = [dict(g=g, n=p["n"], k="pedestrian", w=6.0) for p in _paths if p.get("n") for g in lines(LineString(points(p["c"])).difference(REGION).intersection(PLAY))]      # Carnaby Street, Electric Avenue and so on


def street_names():
    by = collections.defaultdict(list)
    for r in ROADS + PROMENADES:
        if r["n"]:
            by[r["n"]].append(r["g"])
    out = W.street_names()
    for n, gs in sorted(by.items()):
        whole = linemerge(union(gs)) if len(gs) > 1 else gs[0]
        out += [dict(name=n, p=[round(v, 1) for p in l.simplify(1.5).coords for v in p[:2]]) for l in lines(whole)]
    return out


# ----------------------------------------------------------------------------- output

MAP_BOUNDS = tuple(v + d for v, d in zip(PLAY.bounds, (-A.CELL, -A.CELL, A.CELL, A.CELL)))
MAP_TILE, MAP_PIXELS = 600.0, 1024          # the radar's map comes in squares


def write_json(path, cells, far, **more):
    old = json.load(open(os.path.join(HERE, "../../Assets/_BigG/Environment/Westminster/Westminster.json"), encoding="utf8"))
    flat = lambda pts: [v for p in pts for v in W.U(*p)]
    edge = PLAY.simplify(0.1)
    data = dict(
        credit=DATA["credit"] + " Street lines in Westminster contain OS data (c) Crown copyright and database right.",
        bounds=list(PLAY.bounds), map=dict(bounds=list(MAP_BOUNDS), scale=2.0, tile=MAP_TILE), joined=True, cell=A.CELL, cells=[v for c in cells for v in c], far=[v for c in far for v in c],
        edge=[round(v, 1) for p in edge.exterior.coords for v in p], centre=list(REGION.bounds),
        districts=[dict(name=n, rect=list(q)) for n, q in DISTRICTS], places=[dict(name=n, p=list(q), minor=m) for n, q, m in PLACES], streets=street_names(),
        lanes=[dict(p=flat(l["p"]), n=l["n"], s=l["s"], j=l["j"], sig=l["sig"], ax=l["ax"], turn=l["turn"], wide=l["wide"]) for l in LANES],
        junctions=[dict(p=W.U(*NODE_AT[n]), sig=n in SIGNALS, h=[max(a.trim for a in NODES[n])] * 2) for n in sorted(NODES)],
        walkNodes=[round(v, 2) for x, y in WALK_NODES for v in W.U(x, y, W.ground_z(x, y) + KERB)], walkEdges=[v for e in WALK_EDGES for v in e],
        parking=[v for p in PARKING for v in p], props=OLD_PROPS, clocks=old["clocks"], wheel=old["wheel"], river=[round(v, 0) for v in river_line()], **more)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf8") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
    print("wrote", path, os.path.getsize(path) // 1024, "KB")


def river_line():
    """Points down the banks of the Thames, for telling how far off it is."""
    out = []
    for p in parts(RIVER.intersection(PLAY.buffer(150))):
        if p.area > 60000:
            g = LineString(p.exterior.coords)
            out += [v for i in range(int(g.length // 60)) for v in g.interpolate(i * 60).coords[0]]
    return out


def paint_maps(folder, overview):
    """The radar's squares, and the whole thing on one sheet for the big map. North is up."""
    from PIL import Image, ImageDraw
    pave, water, grass, off = (70, 76, 84), (34, 74, 104), (58, 98, 56), (38, 44, 50)
    x0, y0, x1, y1 = MAP_BOUNDS
    every = [(g, c) for shapes, c in (([PLAY], pave), (parts(_osm_river.intersection(box(x0, y0, x1, y1))) + parts(RIVER), water), (ground("green") + parts(W.GREEN), grass), (ground("wood") + parts(W.WOOD), (50, 86, 50)),
                                      (parts(PONDS) + parts(W.LAKE), water), (parts(W.PARADE), (120, 108, 92)), (ground("paths") + parts(W.PATHS), (150, 142, 116))) for g in shapes]
    roads = sorted(ROADS + W.ROADS, key=lambda r: r["w"])
    for r in roads:
        c = (150, 154, 160) if r["w"] < 11 else (210, 210, 214)
        if r["foot"] in (1, 2, 3):
            c = (118, 122, 128)
        if r["n"] in W.RED_ROADS:
            c = (196, 150, 140)
        every.append((r["g"].buffer(r["w"] / 2), c))
    rail = [(p, (92, 84, 88)) for p in parts(VIADUCT)]
    houses = sorted([(b["g"], b.get("h", 10), b.get("k")) for b in BUILDINGS if b["g"].area > 12] + [(b["g"], b["h"], "old") for b in W.BUILDINGS], key=lambda t: t[1])
    grand = {"cathedral", "church", "castle", "palace"}
    every += [(p, (176, 156, 112) if k in grand else (104, 110, 120) if h < 45 else (128, 136, 148)) for g, h, k in houses for p in parts(g)] + rail
    tree = STRtree([g for g, _ in every])

    def sheet(bx, by, size, pixels, least):
        img = Image.new("RGB", (pixels, round(pixels * size[1] / size[0])), off)
        d = ImageDraw.Draw(img)
        k = pixels / size[0]
        at = lambda p: ((p[0] - bx) * k, (by + size[1] - p[1]) * k)
        for i in sorted(tree.query(box(bx, by, bx + size[0], by + size[1]))):
            g, c = every[i]
            if g.area < least:
                continue
            if g.interiors:
                g = g.intersection(box(bx - 5, by - 5, bx + size[0] + 5, by + size[1] + 5))
            for p in parts(g):
                if not p.interiors:
                    d.polygon([at(q) for q in p.exterior.coords], fill=c)
                    continue
                for t in shapely.constrained_delaunay_triangles(p).geoms:
                    d.polygon([at(q) for q in t.exterior.coords], fill=c, outline=c)
        return img, at

    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if f.endswith(".png"):
            os.remove(os.path.join(folder, f))
    squares = [(i, j) for i in range(int(math.ceil((x1 - x0) / MAP_TILE))) for j in range(int(math.ceil((y1 - y0) / MAP_TILE)))]
    near = prep(PLAY.buffer(130))
    squares = [(i, j) for i, j in squares if near.intersects(box(x0 + i * MAP_TILE, y0 + j * MAP_TILE, x0 + (i + 1) * MAP_TILE, y0 + (j + 1) * MAP_TILE))]

    def paint(q):
        img, _ = sheet(x0 + q[0] * MAP_TILE, y0 + q[1] * MAP_TILE, (MAP_TILE, MAP_TILE), MAP_PIXELS, 0)
        f = os.path.join(folder, f"m_{q[0]}_{q[1]}.png")
        img.quantize(64).save(f, optimize=True)
        return os.path.getsize(f)

    sizes = spread(paint, squares)
    img, at = sheet(x0, y0, (x1 - x0, y1 - y0), 4096, 25)
    img = img.resize((2048, round(2048 * img.size[1] / img.size[0])), Image.LANCZOS)
    img.save(overview, optimize=True)
    print("maps:", len(sizes), "squares,", sum(sizes) // 1024, "KB; overview", img.size, os.path.getsize(overview) // 1024, "KB")


def summary():
    print(len(ROADS), "streets,", len(CARS), "with traffic,", len(OPENED), "opened in Westminster,", len(LANES), "lanes,", len(NEW_SIGNALS), "new sets of lights,", len(CROSSINGS), "crossings,", len(ZEBRAS), "zebras,",
          len(WALK_NODES), "pavement points,", len(PARKING), "parking spaces,", len(BUILDINGS), "buildings,", len(DECKS), "bridges", collections.Counter(d[1] for d in DECKS).most_common(12))
    print(dict(collections.Counter(p["t"] for p in PROPS)))


PLAN = os.path.join(HERE, ".cache", "plan.pickle")
KEEP = ("PROMENADES RIVER PONDS DECKS DECK LAID TILE BUILDINGS VIADUCT ARCHES VIADUCT_Z ROADS CARS OPENED NODES NODE_AT NODE_ID NEW_SIGNALS SIGNALS CROSSINGS ZEBRAS PROPS PARKING WALK_NODES").split()


def save():
    """For london_build.py, so that the shapes can be worked on without planning the city again."""
    os.makedirs(os.path.dirname(PLAN), exist_ok=True)
    with open(PLAN, "wb") as f:
        pickle.dump({k: globals()[k] for k in KEEP}, f, -1)


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..")
    summary()
    save()
    write_json(os.path.join(root, "Assets/_BigG/Environment/London/London.json"), A.cells(), A.far_cells())
    step("plan written")
    paint_maps(os.path.join(root, "Assets/_BigG/Resources/London/Map"), os.path.join(root, "Assets/_BigG/Environment/London/LondonMap.png"))
    step("maps painted")
