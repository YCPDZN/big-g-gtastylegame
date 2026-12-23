"""
Builds the new city's shapes from the plan, and writes them out for the game.

    python Tools/London/london_plan.py       first, when the plan has changed
    python Tools/London/london_build.py [project root]

Writes, in Assets/_BigG/Resources/London (see london_mesh.py for the format):
  n_<i>_<j>.bytes    a 300 m cell close to: streets, kerbs, white lines, buildings with their windows, what is solid, street furniture
  f_<i>_<j>.bytes    the same cell from far off: one mesh, one material (and one more for the part that is Westminster, which has its full version in the
                     scene, not here). The game keeps these further out than the others
and in Assets/_BigG/Environment/London: River.bytes (the Thames, for the scene) and FarCity_*.png (what the far cells are painted with).

The walls, roofs and windows come from Tools/Blender/westminster_city.py, so that both halves of London look alike. Seeded.
"""
import collections
import gzip
import json
import math
import os
import pickle
import random
import sys
import time
import types

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.prepared import prep

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "Blender")]
sys.modules.setdefault("bpy", types.ModuleType("bpy"))      # westminster_city only needs Blender for writing its file
import london_area as A  # noqa: E402
import london_mesh as M  # noqa: E402
import westminster_city as C  # noqa: E402
import westminster_plan as W  # noqa: E402

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "Assets/_BigG/Resources/London")
ENV = os.path.join(ROOT, "Assets/_BigG/Environment/London")
_started = time.time()


def step(name):
    print(f"{time.time() - _started:5.1f} s  {name}", flush=True)


with open(os.path.join(HERE, ".cache", "plan.pickle"), "rb") as _f:
    P = types.SimpleNamespace(**pickle.load(_f))
with gzip.open(os.path.join(HERE, "london_data.json.gz"), "rt", encoding="utf8") as _f:
    SKYLINE = json.load(_f)["skyline"]
parts, lines, K, WATER = W.parts, W.lines, W.KERB, W.WATER_Z
FACADES, TRIM = C.FACADES, C.TRIM
FACADES["FacadeWarehouse"], FACADES["Castle"] = (4.0, 4.2), (6.0, 5.0)
TRIM["FacadeWarehouse"], TRIM["Castle"] = "BrickRed", "AbbeyStone"
SEED = 1666

# ----------------------------------------------------------------------------- what everything is made of

ZONES = [      # the first that holds the spot
    ("city", box(1330, 880, 3250, 2130)), ("east", box(3000, 300, 9000, 4000)), ("west", box(-4000, -20, 640, 4000)), ("bankside", box(560, -320, 3950, 960)),
    ("holborn", box(560, 900, 3100, 4000)), ("south", box(-9000, -9000, 9000, 0))]
SOHO = unary_union([box(-1090, 1010, -430, 1640), box(-560, 950, 420, 1620)])
MAYFAIR = box(-4000, 300, -1010, 4000)
STYLES = {      # what buildings are made of, where the map doesn't say: small ones, big ones
    "city": ({"FacadePortland": 4, "FacadeStone": 3, "FacadeStock": 1, "FacadeRed": 1}, {"FacadePortland": 4, "FacadeStone": 3, "FacadeGlass": 3, "FacadeGlassBlue": 2, "FacadeBronze": 1}),
    "west": ({"FacadeStock": 4, "FacadeRed": 3, "FacadeStucco": 3, "FacadePortland": 1}, {"FacadePortland": 5, "FacadeRed": 2, "FacadeStone": 2, "FacadeStucco": 1, "FacadeBanded": 1}),
    "holborn": ({"FacadeStock": 4, "FacadeRed": 3, "FacadeStucco": 1, "FacadePortland": 1}, {"FacadePortland": 3, "FacadeStone": 3, "FacadeRed": 2, "FacadeGlass": 2}),
    "east": ({"FacadeStock": 6, "FacadeRed": 4, "FacadeWarehouse": 1, "FacadeStucco": 1}, {"FacadeStock": 3, "FacadeRed": 3, "FacadeConcrete": 3, "FacadeWarehouse": 2, "FacadeGlass": 1}),
    "bankside": ({"FacadeStock": 6, "FacadeRed": 3, "FacadeWarehouse": 2}, {"FacadeStock": 3, "FacadeWarehouse": 2, "FacadeConcrete": 3, "FacadeStone": 2, "FacadeGlass": 1}),
    "south": ({"FacadeStock": 7, "FacadeRed": 3, "FacadeStucco": 2}, {"FacadeRed": 4, "FacadeStock": 3, "FacadeConcrete": 3})}
FLOORS = {"city": (5, 7), "west": (4, 6), "holborn": (4, 6), "east": (3, 4), "bankside": (3, 5), "south": (3, 4)}
HOMES = {"house", "terrace", "semidetached_house", "detached", "residential", "bungalow"}
LOW = {"garages", "garage", "shed", "hut", "kiosk", "shelter", "service", "greenhouse", "roof", "carport", "bunker"}
ROOFS = {"gabled": 1, "gambrel": 1, "saltbox": 1, "round": 1, "mansard": 2, "half_hipped": 2, "hipped": 2, "pyramidal": 3, "skillion": 4, "dome": 5, "onion": 5}


def zone(x, y):
    return next((n for n, b in ZONES if b.bounds[0] <= x < b.bounds[2] and b.bounds[1] <= y < b.bounds[3]), "south")


def pick(r, weights):
    return r.choices(list(weights), list(weights.values()))[0]


def hue(c):
    """The colour on the map as the nearest thing there is."""
    try:
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    except (TypeError, ValueError):
        return None
    if r > g * 1.45 and r > 90:
        return "FacadeRed"
    if min(r, g, b) > 215:
        return "FacadeStucco"
    if b > r * 1.08:
        return "FacadeGlassBlue"
    if r > b * 1.35:
        return "FacadeStock"
    return "FacadePortland" if min(r, g, b) > 150 else None


def dress():
    """Gives every building a height, a style and a roof. Houses in a terrace match."""
    shapes = [b["g"] for b in P.BUILDINGS]
    tree = STRtree(shapes)
    a, b = tree.query(shapes, predicate="dwithin", distance=0.35)
    near = collections.defaultdict(list)
    for i, j in zip(a.tolist(), b.tolist()):
        if i != j:
            near[i].append(j)
    group = list(range(len(shapes)))

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i
    small = lambda q: q["g"].area < 260 and (q.get("k") in HOMES or q.get("k") is None) and "of" not in q
    for i, js in near.items():
        for j in js:
            if small(P.BUILDINGS[i]) and small(P.BUILDINGS[j]):
                group[root(i)] = root(j)
    # heights: what the map says, or what the neighbours are, or what is usual
    known = {i: float(q["h"]) for i, q in enumerate(P.BUILDINGS) if q.get("h")}
    sheds = {i for i, q in enumerate(P.BUILDINGS) if i not in known and (q.get("k") in LOW or q["g"].area < 22)}
    todo = collections.deque(i for i in known if known[i] > 6 and P.BUILDINGS[i].get("b", 0) == 0 and "of" not in P.BUILDINGS[i])
    guess = {}
    while todo:
        i = todo.popleft()
        h = known.get(i, guess.get(i))
        for j in near[i]:
            if j in known or j in guess or j in sheds:
                continue
            p, q = P.BUILDINGS[i], P.BUILDINGS[j]
            if 0.3 < q["g"].area / max(1, p["g"].area) < 3 or q["g"].area < 400:
                step_ = random.Random(j * 7 + SEED).choice((0, 0, 0, 0, 1, -1)) if zone(q["g"].centroid.x, q["g"].centroid.y) in ("west", "city", "holborn") else 0
                guess[j] = min(32.0, max(7.0, h + 3.2 * step_))
                todo.append(j)
    for i, q in enumerate(P.BUILDINGS):
        c, area, k = q["g"].centroid, q["g"].area, q.get("k")
        q["z"] = z = zone(c.x, c.y)
        r = random.Random(i * 31 + SEED)
        t = random.Random(root(i) * 17 + SEED)
        whole = random.Random(str(q.get("of", i)) + "whole")
        if i in known:
            h = known[i]
        elif i in sheds:
            h = 3.0
        elif i in guess:
            h = guess[i]
        elif k in HOMES or (k is None and small(q)):
            h = 3.2 * t.randint(*(FLOORS[z] if z != "south" else (2, 3))) + 1.2
        elif k in ("church", "chapel", "cathedral"):
            h = 13.0
        elif k in ("industrial", "warehouse", "train_station", "parking"):
            h = 9.0
        else:
            h = 3.4 * r.randint(*FLOORS[z]) + 1.0
        q["h"] = max(h, q.get("b", 0) + 0.4)
        # style
        big = area > 420 or h > 24
        m, col, s = q.get("m"), hue(q.get("c")), None
        if m == "glass" or m == "metal":
            s = whole.choice(("FacadeGlass", "FacadeGlassBlue"))
        elif m == "brick":
            s = col if col in ("FacadeRed", "FacadeStock") else pick(t, {"FacadeStock": 3, "FacadeRed": 2})
        elif m == "stone":
            s = pick(whole, {"FacadePortland": 3, "FacadeStone": 1})
        elif m == "plaster":
            s = "FacadeStucco"
        elif m == "concrete":
            s = "FacadeConcrete"
        elif col:
            s = col if col != "FacadeGlassBlue" or h > 15 else "FacadeStone"
        elif k in ("church", "chapel"):
            s = "FacadePortland" if z == "city" else "FacadeAbbey"
        elif k == "cathedral":
            s = "FacadePortland" if z == "city" else "FacadeAbbey"
        elif h > 48 or (h > 34 and z == "city"):
            s = pick(whole, {"FacadeGlassBlue": 4, "FacadeGlass": 4, "FacadeStone": 1})
        elif h > 26 and z in ("south", "east", "bankside") and k in (None, "apartments", "residential"):
            s = pick(whole, {"FacadeConcrete": 4, "FacadeRed": 1, "FacadeGlass": 1})
        elif k in ("industrial", "warehouse"):
            s = "FacadeWarehouse"
        elif big:
            s = pick(whole, STYLES[z][1])
        else:
            s = pick(t if t.random() < (0.35 if z in ("west", "holborn", "city") else 0.9) else r, STYLES[z][0])
        if s == "FacadeAbbey" and h < 7:
            s = "FacadeStone"
        q["s"] = s
        q["rs"] = ROOFS.get(q.get("rs"), 0) if not isinstance(q.get("rs"), int) else q["rs"]
        if q["rs"] and not q.get("rh"):
            q["rh"] = min(h * 0.4, {1: 3.0, 2: 3.0, 3: 4.0, 4: 1.5, 5: math.sqrt(area / math.pi)}[q["rs"]])
        if k in ("church", "chapel") and "of" not in q and not q["rs"] and area > 120:
            q["rs"], q["rh"], q["h"] = 1, 5.0, h + 3
        q["solo"] = not near[i]
    return near


NEAR = dress()
step("buildings dressed")

# ----------------------------------------------------------------------------- shops

SHOPPING = unary_union([SOHO, box(-1090, 1500, -300, 1700), box(3560, 1700, 3850, 2400), box(3060, 1950, 3500, 2160)])          # every street is a street of shops
HIGH_STREETS = {"Oxford Street", "Regent Street", "Piccadilly", "New Bond Street", "Old Bond Street", "Tottenham Court Road", "Charing Cross Road", "Shaftesbury Avenue", "Strand", "Fleet Street", "Ludgate Hill", "Cheapside",
                "Cannon Street", "Holborn", "High Holborn", "Kingsway", "Goodge Street", "Leadenhall Market", "Bishopsgate", "Liverpool Street", "Whitechapel High Street", "Whitechapel Road", "Commercial Road", "Commercial Street",
                "Middlesex Street", "Wentworth Street", "Aldgate High Street", "Brick Lane", "Hanbury Street", "Borough High Street", "Stoney Street", "Lower Marsh", "The Cut", "Waterloo Road", "Walworth Road", "Lambeth Walk",
                "Kennington Road", "Kennington Park Road", "Clapham Road", "South Lambeth Road", "Wandsworth Road", "Stockwell Road", "Brixton Road", "Atlantic Road", "Electric Avenue", "Electric Lane", "Coldharbour Lane",
                "Brixton Station Road", "Acre Lane", "Brixton Hill", "Effra Road", "Clapham High Street", "Bedford Road", "Landor Road", "Tooley Street", "Bermondsey Street", "Tower Bridge Road", "Long Lane", "Marylebone High Street",
                "Mortimer Street", "Great Portland Street", "Lamb's Conduit Street", "Theobalds Road", "Clerkenwell Road", "Hatton Garden", "Leather Lane", "Exmouth Market", "Cable Street", "Wilcox Road", "Vauxhall Bridge Road", "Wilton Road"}
NO_SHOPS = C.NO_SHOPS | {"FacadeConcrete", "FacadeWarehouse"}
QUIET = {"church", "chapel", "cathedral", "school", "hospital", "garages", "garage", "industrial", "warehouse", "government", "castle", "tower", "museum", "service", "shed", "terrace", "semidetached_house"}
STREETS = [r for r in P.ROADS if r["k"] not in ("service",) or r["w"] > 5] + P.PROMENADES
_street_tree = STRtree([r["g"] for r in STREETS])
_shopping = prep(SHOPPING)


def faces_street(p, q, reach=11.0):
    """The street outside a wall, if there is one."""
    L = math.dist(p, q)
    nx, ny = (q[1] - p[1]) / L, -(q[0] - p[0]) / L
    x, y = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    ray = LineString([(x + nx * 0.3, y + ny * 0.3), (x + nx * reach, y + ny * reach)])
    hit = _street_tree.query(ray, predicate="intersects")
    if not len(hit):
        return None
    return STREETS[int(min(hit, key=lambda i: STREETS[i]["g"].distance(Point(x, y))))]


_last = [0]


def shopfront(p, q):
    """A row of shops, never the same one twice running."""
    L = math.dist(p, q)
    n = max(1, round(L / 5.2))
    at = lambda t: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
    for k in range(n):
        _last[0] = i = (_last[0] + C.rnd.randint(1, 5)) % 8
        u, w = (i % 4) * 0.25, 0.5 if i < 4 else 0.0
        a, b = at(k / n), at((k + 1) / n)
        BASKET.face("Shopfront", [(*a, 0.0), (*b, 0.0), (*b, C.SHOP_H), (*a, C.SHOP_H)], [(u, w), (u + 0.25, w), (u + 0.25, w + 0.5), (u, w + 0.5)])


def sells(road, x, y):
    return road["n"] in HIGH_STREETS or (_shopping.contains(Point(x, y)) and road["k"] != "service")


# ----------------------------------------------------------------------------- walls

BASKET = None                    # what the shapes of westminster_city.py go into


def _face(mat, pts, uvs):
    BASKET.face(mat, pts, uvs)


def _flat(mat, poly, z, scale=4.0, down=False):
    """A horizontal polygon, sharing its corners when it's level."""
    if callable(z):
        for p in parts(poly):
            for t in C.triangles(p):
                BASKET.face(mat, [(q[0], q[1], z(q[0], q[1])) for q in t], [(q[0] / scale, q[1] / scale) for q in t])
        return
    for p in parts(poly):
        xy, ix = triangulate(p)
        if down:
            ix = ix.reshape(-1, 3)[:, ::-1].reshape(-1)
        BASKET.patch(mat, [(x, y, z) for x, y in xy], ix, uv=M.WORLD, scale=scale)


_windows = C.facade


def _facade(style, p, q, z0, z1, floors_from=0.0, seed=0):
    if style != "Castle":
        return _windows(style, p, q, z0, z1, floors_from, seed)
    C.wall("AbbeyStone", p, q, z0, z1, seed % 4 / 4, 4.0, 4.0)
    L = math.dist(p, q)
    n = int(L // 5.5)
    f = C.Frame(p[0], p[1], math.atan2(q[1] - p[1], q[0] - p[0]))
    for k in range(int((z1 - z0) // 5)):             # arrow slits
        for i in range(n):
            f.arch("WindowDark", L * (i + 0.5) / n, -0.04, z0 + 2.2 + k * 5, 0.55, 1.7)


def battlements(p, q, z):
    L = math.dist(p, q)
    n = max(1, round(L / 2.4))
    nx, ny = -(q[1] - p[1]) / L * 0.5, (q[0] - p[0]) / L * 0.5
    at = lambda t, o: (p[0] + (q[0] - p[0]) * t + nx * o, p[1] + (q[1] - p[1]) * t + ny * o)
    C.wall("AbbeyStone", p, q, z, z + 0.6, 0, 4.0, 4.0)
    for i in range(n):
        a, b = (i + 0.2) / n, (i + 0.8) / n
        for s, t in ((at(a, 0), at(b, 0)), (at(b, 1), at(a, 1)), (at(b, 0), at(b, 1)), (at(a, 1), at(a, 0))):
            C.wall("AbbeyStone", s, t, z + 0.6, z + 1.4, 0, 4.0, 4.0)


class Glazed:
    """Roofs of glass towers are windows too: the top of the Gherkin, the spire of the Shard."""

    def __init__(self, basket, style):
        self.basket, self.style = basket, style

    def face(self, mat, pts, uvs):
        bay, fh = FACADES[self.style]
        self.basket.face(self.style, pts, [(u * 4 / (bay * 8), w * 4 / (fh * 8)) for u, w in uvs])

    def patch(self, *a, **k):
        self.basket.patch(*a, **k)


C.face, C.flat, C.facade = _face, _flat, _facade


def triangulate(poly):
    poly = orient(poly)
    rings = [np.asarray(r.coords)[:-1] for r in [poly.exterior] + list(poly.interiors)]
    pts = np.concatenate(rings)[:, :2]
    ix = C.earcut.triangulate_float64(pts, np.cumsum([len(r) for r in rings]).astype(np.uint32)).astype(np.int64).reshape(-1, 3)
    if len(ix) == 0:
        return pts, ix.reshape(-1)
    a, b, c = pts[ix[:, 0]], pts[ix[:, 1]], pts[ix[:, 2]]
    s = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    ix[s < 0] = ix[s < 0][:, ::-1]
    return pts, ix[np.abs(s) > 1e-6].reshape(-1)


def top_of(b):
    return b["h"] - (b.get("rh", 0) if b["rs"] else 0)


def exposed(p, q, others, z0, z):
    """The stretches of a wall that can be seen: (from, to, height the neighbour hides it up to)."""
    L = math.dist(p, q)
    if not others or L < 0.4:
        return [(p, q, z0)]
    dx, dy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    ts = {0.0, L}
    for g, _, _ in others:
        for x, y in g.exterior.coords:
            t, o = (x - p[0]) * dx + (y - p[1]) * dy, abs((x - p[0]) * dy - (y - p[1]) * dx)
            if o < 0.6 and 0.4 < t < L - 0.4:
                ts.add(t)
    ts = sorted(ts)
    out = []
    for s, t in zip(ts, ts[1:]):
        if t - s < 0.02:
            continue
        m = (s + t) / 2
        x, y = p[0] + dx * m + dy * 0.3, p[1] + dy * m - dx * 0.3
        hidden = max((h for g, b, h in others if b <= z0 + 0.5 and h > z0 and shapely.contains_xy(g, x, y)), default=z0)
        if out and abs(out[-1][2] - hidden) < 0.05:
            out[-1][1] = t
        else:
            out.append([s, t, hidden])
    at = lambda t: (p[0] + dx * t, p[1] + dy * t)
    return [(at(s), at(t), h) for s, t, h in out if h < z - 0.15]


def neighbours(i):
    out = []
    for j in NEAR[i]:
        o = P.BUILDINGS[j]
        shapely.prepare(o["g"])
        out += [(g, o.get("b", 0), top_of(o)) for g in parts(o["g"])]
    return out


PLAIN = {"FacadeStock": "BrickStock", "FacadeRed": "BrickRed", "FacadeWarehouse": "BrickRed", "FacadeStucco": "TrimWhite", "FacadeConcrete": "Concrete"}


def ledge(mat, p, q, z, out, drop, rise):
    """A stone moulding along one wall."""
    L = math.dist(p, q)
    nx, ny = (q[1] - p[1]) / L * out, -(q[0] - p[0]) / L * out
    a, b = (p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny)
    u, h = L / 2, (drop + rise) / 2
    BASKET.face(mat, [(*a, z - drop), (*b, z - drop), (*b, z + rise), (*a, z + rise)], [(0, 0), (u, 0), (u, h), (0, h)])
    BASKET.face(mat, [(*a, z + rise), (*b, z + rise), (*q, z + rise), (*p, z + rise)], [(0, 0), (u, 0), (u, out / 2), (0, out / 2)])
    BASKET.face(mat, [(*p, z - drop), (*q, z - drop), (*b, z - drop), (*a, z - drop)], [(0, 0), (u, 0), (u, out / 2), (0, out / 2)])


def build(i, solid, r):
    """One building, close to."""
    global BASKET
    b = P.BUILDINGS[i]
    if b.get("skip"):
        return
    others, style = [] if "of" in b else neighbours(i), b["s"]
    z0, top = float(b.get("b", 0)), float(b["h"])
    rh = float(b.get("rh", 0)) if b["rs"] else 0.0
    if top - rh < z0 + 0.3:
        rh = max(0.0, (top - z0) * 0.65)
    z, k = top - rh, b.get("k")
    canopy = k == "roof" or (z0 > 2 and top - z0 < 1.5)
    for g in parts(b["g"]):
        g = g.simplify(0.12)
        if g.geom_type != "Polygon" or g.is_empty:
            continue
        g = orient(g)
        area, n = g.area, len(g.exterior.coords) - 1
        seed = int(abs(g.centroid.x * 3 + g.centroid.y * 7))
        arch, C.CUTS[:] = b.get("arch"), []
        if canopy:
            low = max(z0, top - 0.5)
            C.flat("RoofFlat", g, top, 6.0)
            C.flat("TrimWhite", g, low, 4.0, down=True)
            for p, q in C.ring_edges(g):
                C.wall("TrimWhite", p, q, low, top)
            continue
        walls = []
        for p, q in C.ring_edges(g):
            if math.dist(p, q) > 0.05:
                walls += [(*w, (p, q)) for w in exposed(p, q, others, z0, z)]
        house = not b["rs"] and style in ("FacadeStock", "FacadeRed", "FacadeStucco") and z0 == 0 and 24 < area < 230 and n <= 8 and not g.interiors and 5 < z < 22
        pitched = house and r.random() < {"south": 0.8, "east": 0.6, "bankside": 0.45, "holborn": 0.3, "city": 0.1, "west": 0.35}[b["z"]]
        height, flat_top = (lambda x, y: z), True
        roof = dict(b, s=style)
        if b["rs"] and rh > 0:
            flat_top = False
            if style in ("FacadeGlass", "FacadeGlassBlue") and rh > 6:
                keep, BASKET = BASKET, Glazed(BASKET, style)
                height = C.roof(g, roof, z, rh, b["rs"])
                BASKET = keep
            else:
                height = C.roof(g, roof, z, rh, b["rs"])
        elif pitched:
            _, d, L, w = C.longest_axis(g)
            hidden = [(p, q) for p, q in C.ring_edges(g) if math.dist(p, q) > 3 and not any(e[3] == (p, q) for e in walls)]
            if hidden:                                    # the ridge runs along the street, from party wall to party wall
                p, q = max(hidden, key=lambda e: math.dist(*e))
                if abs((q[0] - p[0]) * d[0] + (q[1] - p[1]) * d[1]) > 0.7 * math.dist(p, q):
                    roof["rd"], w = -2, L
            flat_top = False
            height = C.roof(g, roof, z, min(3.6, w * 0.3), 1)
        if flat_top:
            C.flat("LeadRoof" if style in ("FacadeGothic", "FacadeAbbey") else "RoofFlat", g, z, 6.0)
        if z0 > 0.5:
            C.flat(TRIM[style], g, z0, 4.0, down=True)
        base = lift = None
        if arch is not None:                              # a street goes through: raise the walls over it
            lift = 5.6
            base = g.difference(arch)
            C.flat("Concrete", g.intersection(arch), lift, 4.0, down=True)
            for piece in parts(base):
                for p, q in C.ring_edges(piece):
                    L = math.dist(p, q)
                    if L > 0.05:
                        C.wall(PLAIN.get(style, TRIM[style]) if arch.distance(LineString([p, q]).interpolate(0.5, normalized=True)) < 0.1 else TRIM[style], p, q, 0, lift, 0, 2.0, 2.0)
        ornate = style in ("FacadePortland", "FacadeStone", "FacadeStucco", "FacadeStock", "FacadeRed", "FacadeBanded") and z0 == 0 and 8 < z < 48 and area > 45
        par = 0.9 if flat_top and z0 == 0 and z > 6 and area > 25 else 0.0
        for p, q, lo, edge in walls:
            L = math.dist(p, q)
            if L < 0.05:
                continue
            lo = max(lo, lift or 0.0)
            road = faces_street(p, q) if L > 2.2 and lo < 0.5 or (lift and L > 2.2) else None
            x, y = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            if lo > z0 + 0.5 and lo != lift:              # above a lower neighbour: plain wall, or windows if there's room
                if z - lo < 5 or style in PLAIN and r.random() < 0.6:
                    C.wall(PLAIN.get(style, TRIM[style]), p, q, lo, z + par, 0, 1.8, 1.8)
                    continue
                C.facade(style, p, q, lo, z, 1, seed)
            elif road and lo == 0 and z > 6 and L > 2.6 and style not in NO_SHOPS and k not in QUIET and "of" not in b and sells(road, x, y):
                shopfront(p, q)
                C.facade(style, p, q, C.SHOP_H, z, 1, seed)
                C.wall(TRIM[style], p, q, C.SHOP_H - 0.05, C.SHOP_H + 0.3, 0, 2, 2)
            else:
                C.facade(style, p, q, lo, z, 0, seed)
            if not flat_top:
                gable(style, p, q, z, height)
            elif style == "Castle" and par:
                battlements(p, q, z)
            elif par:
                C.wall(TRIM[style], p, q, z, z + par, 0, 2.0, 2.0)
            if ornate and road and L > 2:
                ledge(TRIM[style], p, q, z, 0.4, 0.45, 0.12)
                if z > 16 and style in ("FacadePortland", "FacadeStone"):
                    ledge(TRIM[style], p, q, 4.35, 0.16, 0.25, 0.1)
        if flat_top and z0 == 0 and area > 200 and style not in C.NO_SHOPS and style != "Castle" and z > 9:      # plant on the roof
            x0, y0, x1, y1 = g.bounds
            _, d, _, _ = C.longest_axis(g)
            inn = prep(g.buffer(-3.2))
            for _ in range(min(5, 1 + int(area / 400))):
                x, y = r.uniform(x0, x1), r.uniform(y0, y1)
                if inn.contains(Point(x, y)):
                    w, l = r.uniform(1.2, 3), r.uniform(1.4, 4)
                    C.Frame(x, y, math.atan2(d[1], d[0]), z).box(r.choice(["MetalGrey", "Concrete"]), -l / 2, -w / 2, 0, l / 2, w / 2, r.uniform(1.0, 2.8), 2.0)
        if style in ("FacadeStock", "FacadeRed", "FacadeStucco") and 6 < z < 26 and 30 < area < 700 and z0 == 0 and "of" not in b:
            c, d, L, w = C.longest_axis(g)
            for s in ((-1, 1) if L > 14 else (1,)):
                x, y = c[0] + d[0] * s * (L / 2 - 1.0), c[1] + d[1] * s * (L / 2 - 1.0)
                if g.contains(Point(x, y)):
                    f, h = C.Frame(x, y, math.atan2(d[1], d[0]), z), 2.2 + (0 if flat_top else 1.6)
                    f.box("BrickRed" if style == "FacadeRed" else "BrickStock", -0.4, -1.0, 0, 0.4, 1.0, h, 1.8)
                    for m in range(2):
                        f.prism("ChimneyPot", 0, -0.45 + m * 0.9, [(h, 0.16), (h + 0.6, 0.13)], 5)
        # what you bump into
        if z0 < 3:
            for body, lo, hi in ((g, z0, top),) if arch is None else ((base, 0.0, lift), (g, lift, top)):
                for piece in parts(body.simplify(0.25)):
                    for p, q in C.ring_edges(piece):
                        solid.face("Solid", [(*p, lo), (*q, lo), (*q, hi), (*p, hi)])
            xy, ix = triangulate(g.simplify(0.25) if g.simplify(0.25).geom_type == "Polygon" else g)
            solid.patch("Solid", [(x, y, z) for x, y in xy], ix)


def gable(style, p, q, z, height):
    """The end of a pitched roof: the wall carries on up to it."""
    L = math.dist(p, q)
    ts = [0.0, 1.0]
    for cut in C.CUTS:
        x = LineString([p, q]).intersection(cut)
        if x.geom_type == "Point" and not x.is_empty:
            ts.append(math.dist(p, (x.x, x.y)) / L)
    ts.sort()
    at = lambda s: (p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s)
    hs = [height(*at(s)) for s in ts]
    mat = TRIM[style] if style in C.NO_SHOPS else PLAIN.get(style, TRIM[style])
    if style in ("FacadeGlass", "FacadeGlassBlue"):
        mat = style
    for s0, s1, h0, h1 in zip(ts, ts[1:], hs, hs[1:]):
        if s1 - s0 > 1e-4 and max(h0, h1) > z + 0.02:
            pts = [(*at(s0), z), (*at(s1), z)]
            if h1 > z + 0.005:
                pts.append((*at(s1), h1))
            if h0 > z + 0.005:
                pts.append((*at(s0), h0))
            us, vs = (FACADES[style][0] * 8, FACADES[style][1] * 8) if mat == style else (1.8, 1.8)
            BASKET.face(mat, pts, [(math.dist(p, t[:2]) / us, (t[2] - z) / vs) for t in pts])


# ----------------------------------------------------------------------------- the ground

SURFACES = (("road", "Road", 0.0, 7.0), ("paving", "Paving", K, 3.6), ("grass", "Grass", K - 0.03, 6.0), ("gravel", "Gravel", K - 0.01, 4.0))
_ponds = STRtree(parts(P.PONDS))
_river = STRtree(parts(P.RIVER))
_seams = unary_union([A.REGION.boundary, A.PLAY.boundary]).buffer(0.05)


def lay(cell, area, basket):
    laid = P.LAID.get((int(area.bounds[0]) // P.TILE, int(area.bounds[1]) // P.TILE))
    if laid is None:
        return
    for name, mat, z, scale in SURFACES:
        for p in parts(laid[name].intersection(area)):
            xy, ix = triangulate(p)
            basket.patch(mat, [(x, y, z) for x, y in xy], ix, uv=M.WORLD, scale=scale)
    road = laid["road"]
    if not road.is_empty:                       # kerbs
        rim = unary_union(lines(road.boundary)).intersection(area.buffer(-0.02)).difference(_seams)
        shapely.prepare(road)
        for l in lines(rim):
            c = list(l.coords)
            for p, q in zip(c, c[1:]):
                L = math.dist(p, q)
                if L < 0.03:
                    continue
                if not shapely.contains_xy(road, (p[0] + q[0]) / 2 + (q[1] - p[1]) / L * 0.04, (p[1] + q[1]) / 2 - (q[0] - p[0]) / L * 0.04):
                    p, q = q, p                 # the road is on the right
                basket.face("Concrete", [(*p, 0), (*q, 0), (*q, K), (*p, K)], [(0, 0), (L / 2, 0), (L / 2, K / 2), (0, K / 2)])
    for i in _ponds.query(area, predicate="intersects"):
        pond = parts(P.PONDS)[i]
        for p in parts(pond.buffer(0.5).intersection(area)):
            xy, ix = triangulate(p)
            basket.patch("Gravel", [(x, y, -0.1) for x, y in xy], ix, uv=M.WORLD, scale=4.0)
        for l in lines(unary_union(lines(pond.boundary)).intersection(area)):
            for p, q in zip(l.coords, l.coords[1:]):
                L = math.dist(p, q)
                if L > 0.03:
                    for a, b in ((p, q), (q, p)):
                        basket.face("Concrete", [(*a, -0.1), (*b, -0.1), (*b, K), (*a, K)], [(0, 0), (L / 2, 0), (L / 2, 0.1), (0, 0.1)])


def embankment(area, riverside, bank):
    """Granite river walls with a parapet you can lean on, and an invisible one you can't jump."""
    for i in _river.query(area, predicate="intersects"):
        shore = parts(P.RIVER)[i]
        rim = unary_union([LineString(orient(shore).exterior.coords)] + [LineString(x.coords) for x in shore.interiors]).intersection(area)
        rim = rim.intersection(A.NEW.buffer(0.3)).difference(P.DECK.buffer(0.15))
        shapely.prepare(shore)
        for l in lines(rim):
            c = list(l.simplify(0.15).coords)
            m = max(range(len(c) - 1), key=lambda k: math.dist(c[k], c[k + 1]))
            p, q = c[m], c[m + 1]
            L = max(0.01, math.dist(p, q))
            if not shapely.contains_xy(shore, (p[0] + q[0]) / 2 - (q[1] - p[1]) / L * 0.2, (p[1] + q[1]) / 2 + (q[0] - p[0]) / L * 0.2):
                c = c[::-1]                     # the water is on the left
            back = W.offset(c, -0.55)
            u = 0.0
            for (p, q), (r, s) in zip(zip(c, c[1:]), zip(back, back[1:])):
                L = math.dist(p, q)
                if L < 0.03:
                    continue
                for a, b, lo in ((q, p, WATER - 1.5), (r, s, 0.0)):
                    riverside.face("Quay", [(*a, lo), (*b, lo), (*b, 1.2), (*a, 1.2)], [(u, lo / 4), (u + L / 4, lo / 4), (u + L / 4, 0.3), (u, 0.3)])
                riverside.face("Quay", [(*p, 1.2), (*r, 1.2), (*s, 1.2), (*q, 1.2)], [(u, 0), (u, 0.14), (u + L / 4, 0.14), (u + L / 4, 0)])
                bank.face("Solid", [(*r, 0), (*s, 0), (*s, 9), (*r, 9)])
                u += L / 4


BRIDGES = {"Tower Bridge": ("PaleBlue", "Portland"), "Blackfriars Bridge": ("BridgeRed", "Quay"), "Southwark Bridge": ("BridgeGreen", "Quay"), "Vauxhall Bridge": ("BridgeRed", "Quay"), "London Bridge": ("Concrete", "Concrete"),
           "Waterloo Bridge": ("Portland", "Portland"), "Lancaster Place": ("Portland", "Portland"), "footbridge": ("WhiteSteel", "Concrete")}
_deck_sides = unary_union([d[0].boundary for d in P.DECKS]) if P.DECKS else LineString()


def bridge(deck, name, walkway, riverside, bank, paint):
    """What holds a deck up, and keeps you on it."""
    mat, stone = BRIDGES.get(name, ("CastIron", "Quay"))
    under, top = (-0.7, 1.15) if walkway else (-1.5, 1.15)
    for p in parts(deck):
        xy, ix = triangulate(p)
        riverside.patch(mat, [(x, y, under) for x, y in xy], ix.reshape(-1, 3)[:, ::-1].reshape(-1), uv=M.WORLD, scale=4.0)
    wet = P.RIVER.buffer(0.2)
    others = unary_union([d[0] for d in P.DECKS if d[0] is not deck and d[0].distance(deck) < 1] or [Polygon()]).buffer(0.4)
    for p in parts(deck):
        rim = LineString(orient(p).exterior.coords).intersection(wet).difference(others)
        for l in lines(rim):
            for a, b in zip(l.coords, l.coords[1:]):
                L = math.dist(a, b)
                if L < 0.05:
                    continue
                nx, ny = (b[1] - a[1]) / L * -0.3, -(b[0] - a[0]) / L * -0.3
                c, d = (a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny)
                u = L / 3
                riverside.face(mat, [(*a, under), (*b, under), (*b, top), (*a, top)], [(0, 0), (u, 0), (u, 0.6), (0, 0.6)])
                riverside.face(mat, [(*d, K), (*c, K), (*c, top), (*d, top)], [(0, 0), (u, 0), (u, 0.4), (0, 0.4)])
                riverside.face(mat, [(*a, top), (*b, top), (*d, top), (*c, top)], [(0, 0), (u, 0), (u, 0.1), (0, 0.1)])
                bank.face("Solid", [(*d, 0), (*c, 0), (*c, 9), (*d, 9)])
    # piers, in line across the stream
    (cx, cy), d, L, width = C.longest_axis(deck)
    if L < 40 or name == "Tower Bridge":       # Tower Bridge has its own: see london_landmarks.py
        return
    n = max(2, round(L / (30 if walkway else 48)))
    r = 1.0 if walkway else 2.4
    global BASKET
    BASKET = riverside
    a = math.atan2(d[1], d[0])
    for k in range(1, n):
        t = -L / 2 + L * k / n
        x, y = cx + d[0] * t, cy + d[1] * t
        if not P.RIVER.buffer(-3).contains(Point(x, y)):
            continue
        f = C.Frame(x, y, a)
        half = width / 2 + (0 if walkway else 1.2)
        f.box(stone, -r, -half, WATER - 1.5, r, half, under, 3.0, top=False)
        if not walkway:                          # arches, or brackets: the deck gets deeper towards each pier
            for s in (-1, 1):
                for o0, o1, lo in ((r, r + 5, -2.9), (r + 5, r + 11, -2.1)):
                    f.box(mat, min(s * o0, s * o1), -width / 2 + 0.2, lo, max(s * o0, s * o1), width / 2 - 0.2, under, 3.0, top=False, bottom=True)


_viaduct, _arches = STRtree(parts(P.VIADUCT)), STRtree(parts(P.ARCHES))


def railway(area, walls, solid, r):
    """Brick arches with the line on top, and girders where a street or the river goes under."""
    global BASKET
    BASKET = walls
    z = P.VIADUCT_Z
    for i in _viaduct.query(area, predicate="intersects"):
        whole = parts(P.VIADUCT)[i]
        for p in parts(whole.intersection(area)):
            C.flat("Gravel", p, z, 4.0)
            xy, ix = triangulate(p)
            solid.patch("Solid", [(x, y, z) for x, y in xy], ix)
        gap = whole.difference(P.ARCHES).intersection(area)
        for p in parts(gap):
            C.flat("CastIron", p, z - 1.5, 4.0, down=True)
        rim = unary_union(lines(whole.boundary)).intersection(area)
        shapely.prepare(whole)
        for l in lines(rim):
            for a, b in zip(l.coords, l.coords[1:]):
                L = math.dist(a, b)
                if L < 0.05:
                    continue
                if shapely.contains_xy(whole, (a[0] + b[0]) / 2 + (b[1] - a[1]) / L * 0.05, (a[1] + b[1]) / 2 - (b[0] - a[0]) / L * 0.05):
                    a, b = b, a
                m = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                iron = m.distance(P.ARCHES) > 0.3
                C.wall("CastIron" if iron else "BrickStock", a, b, z - 1.5 if iron else z - 0.4, z + 1.2, 0, 1.8, 1.8)
                C.wall("CastIron" if iron else "BrickStock", b, a, z, z + 1.2, 0, 1.8, 1.8)
    for i in _arches.query(area, predicate="intersects"):
        whole = parts(P.ARCHES)[i]
        shapely.prepare(whole)
        for l in lines(unary_union(lines(whole.boundary)).intersection(area)):
            for a, b in zip(l.coords, l.coords[1:]):
                L = math.dist(a, b)
                if L < 0.05:
                    continue
                if shapely.contains_xy(whole, (a[0] + b[0]) / 2 + (b[1] - a[1]) / L * 0.05, (a[1] + b[1]) / 2 - (b[0] - a[0]) / L * 0.05):
                    a, b = b, a
                C.wall("BrickStock", a, b, 0, z - 0.4, 0, 1.8, 1.8)
                solid.face("Solid", [(*a, 0), (*b, 0), (*b, z + 1.2), (*a, z + 1.2)])
                f = C.Frame(a[0], a[1], math.atan2(b[1] - a[1], b[0] - a[0]))
                n = int(L // 8.5)
                for k in range(n):               # what is in the arches: shutters, workshops, nothing
                    x = L * (k + 0.5) / n
                    f.arch(r.choice(("WindowDark", "WindowDark", "DoorGreen", "DoorBlue", "MetalGrey")), x, -0.05, 0.0, 5.6, 5.4, s=2.0)


# ----------------------------------------------------------------------------- paint

def paint_streets(roads, crossings, zebras, basket):
    WHITE, YELLOW, z = "PaintWhite", "PaintYellow", 0.012

    def strip(mat, pts, width):
        l, r = W.offset(pts, width / 2), W.offset(pts, -width / 2)
        for a, b, c, d in zip(r, r[1:], l[1:], l):
            basket.face(mat, [(*a[:2], z), (*b[:2], z), (*c[:2], z), (*d[:2], z)])

    def dashes(mat, pts, width, on, off):
        g = LineString(pts)
        t = off / 2
        while t + on < g.length:
            strip(mat, W.cut_line(g, t, t + on), width)
            t += on + off

    for r in roads:
        mid, w = r["mid"], r["w"]
        if len(mid) < 2 or LineString(mid).length < 8:
            continue
        if r["ow"]:
            for k in range(1, r["l"]):
                dashes(WHITE, W.offset(mid, -w / 2 + w / r["l"] * k), 0.1, 2.0, 4.0)
        elif r["l"] == 2:
            dashes(WHITE, mid, 0.15, 4.0, 2.0)
            for o in (-w / 4, w / 4):
                dashes(WHITE, W.offset(mid, o), 0.1, 2.0, 4.0)
        elif w > 6:
            dashes(WHITE, mid, 0.1, 2.0, 4.0)
        for s in (-1, 1):
            for o in (w / 2 - 0.28, w / 2 - 0.46) if w >= 9.5 else (w / 2 - 0.28,):
                strip(YELLOW, W.offset(mid, s * o), 0.08)
    for (cx, cy), d, hw, arm in crossings:
        n = (-d[1], d[0])
        at = lambda along, across: (cx + d[0] * along + n[0] * across, cy + d[1] * along + n[1] * across)
        for along in (-1.5, 1.5):
            for i in range(int(hw * 2 / 0.7)):
                o = -hw + 0.35 + i * 0.7
                strip(WHITE, [at(along - 0.07, o), at(along + 0.07, o)], 0.14)
        if not arm.road["ow"]:
            strip(WHITE, [at(2.6, -0.1), at(2.6, -(hw - 0.4))], 0.3)
        elif not arm.start:
            strip(WHITE, [at(2.6, -hw + 0.4), at(2.6, hw - 0.4)], 0.3)
    for (cx, cy), d, hw in zebras:
        n = (-d[1], d[0])
        at = lambda along, across: (cx + d[0] * along + n[0] * across, cy + d[1] * along + n[1] * across)
        k = max(3, round(hw * 2 / 1.2))
        for i in range(k):
            o = -hw + (i + 0.5) * hw * 2 / k
            strip(WHITE, [at(-1.6, o), at(1.6, o)], 0.6)
        for s in (-1, 1):
            strip(WHITE, [at(s * 2.2, -hw + 0.3), at(s * 2.2, hw - 0.3)], 0.2)


def beacons(zebras, walls):
    """The striped poles with an orange ball that stand at a zebra crossing."""
    global BASKET
    BASKET = walls
    for (cx, cy), d, hw in zebras:
        for s in (-1, 1):
            f = C.Frame(cx - d[1] * s * (hw + 0.6) + d[0] * 1.9 * s, cy + d[0] * s * (hw + 0.6) + d[1] * 1.9 * s, 0, K)
            for i in range(5):
                f.prism("PaintWhite" if i % 2 else "CastIron", 0, 0, [(i * 0.5, 0.045), (i * 0.5 + 0.5, 0.045)], 5, cap=False)
            f.ball("Gold", 0, 0, 2.68, 0.19, 0.19, 0.19, 8, 5)


def rails(area, basket):
    for r in P.RAILS:
        if not r["g"].intersects(area):
            continue
        z = (P.VIADUCT_Z if r["up"] else K - 0.01) + 0.08
        for l in lines(r["g"].intersection(area)):
            for o in (-0.72, 0.72):
                side = W.offset(list(l.coords), o)
                a, b = W.offset(side, 0.05), W.offset(side, -0.05)
                for p, q, s, t in zip(b, b[1:], a[1:], a):
                    basket.face("MetalGrey", [(*p[:2], z), (*q[:2], z), (*s[:2], z), (*t[:2], z)])


# ----------------------------------------------------------------------------- from far off

ATLAS = 4                        # tiles each way
TILES = ["FacadeStock", "FacadeRed", "FacadeStucco", "FacadeGlass", "FacadeGlassBlue", "FacadeStone", "FacadeConcrete", "FacadePortland", "FacadeGothic", "FacadeBanded", "FacadeBronze", "FacadeWarehouse", "FacadeTower", "FacadeAbbey"]
SWATCHES = {"RoofFlat": 0, "RoofSlate": 1, "LeadRoof": 2, "DomeGreen": 3, "Road": 4, "Paving": 5, "Grass": 6, "Gravel": 7, "Leaves": 8, "Concrete": 9, "Portland": 10, "BrickStock": 11, "BrickRed": 12, "CastIron": 13, "TrimWhite": 14, "Water": 15,
            "Quay": 13, "PaleBlue": 3, "BridgeRed": 12, "BridgeGreen": 3, "WhiteSteel": 14, "Limestone": 10, "MetalGrey": 2, "Bronze": 13, "AbbeyStone": 10, "Gold": 11, "WindowDark": 13, "ChimneyPot": 12, "BrickBlack": 13, "PaintWhite": 14}
PAD = 1 / 32                     # a border round each tile, so that the small mip levels don't run into each other


def swatch(mat):
    i = SWATCHES.get(mat, SWATCHES["MetalGrey" if "Glass" in mat else "Portland"])
    t = len(TILES)
    x, y = t % ATLAS, t // ATLAS
    return (x + (i % 4 + 0.5) / 4) / ATLAS, (y + (i // 4 + 0.5) / 4) / ATLAS


class Far(M.Basket):
    """Turns every material into a place on the one atlas."""

    def __init__(self):
        super().__init__(0.05, 0.02)

    def face(self, mat, pts, uvs=None, uv=M.STEPS, scale=1.0):
        super().face("FarCity", pts, [swatch(mat)] * len(pts), M.ATLAS, 1.0)

    def patch(self, mat, pts, tris, uvs=None, uv=M.STEPS, scale=1.0):
        super().patch("FarCity", pts, tris, [swatch(mat)] * len(pts), M.ATLAS, 1.0)

    def wall(self, style, p, q, z0, z1, seed):
        """Windows, eight bays and eight floors to a face."""
        if style not in TILES:
            return self.face(TRIM[style], [(*p, z0), (*q, z0), (*q, z1), (*p, z1)])
        bay, fh = FACADES[style]
        L, h = math.dist(p, q), z1 - z0
        i = TILES.index(style)
        ox, oy, size = (i % ATLAS + PAD) / ATLAS, (i // ATLAS + PAD) / ATLAS, (1 - 2 * PAD) / ATLAS
        n, f = max(1, round(L / bay)), max(1, round(h / fh))
        a, c = math.ceil(n / 8), math.ceil(f / 8)
        for j in range(a):
            u = min(8, n - j * 8) / 8
            s, t = j * 8 / n, min(1.0, (j * 8 + 8) / n)
            k0 = (seed % 8) / 8 if u < 0.9 else 0
            k0 = min(k0, 1 - u)
            m0, m1 = (p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s), (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
            for k in range(c):
                v = min(8, f - k * 8) / 8
                lo, hi = z0 + h * k * 8 / f, z0 + h * min(1.0, (k * 8 + 8) / f)
                M.Basket.face(self, "FarCity", [(*m0, lo), (*m1, lo), (*m1, hi), (*m0, hi)],
                              [(ox + k0 * size, oy), (ox + (k0 + u) * size, oy), (ox + (k0 + u) * size, oy + v * size), (ox + k0 * size, oy + v * size)], M.ATLAS, 1.0)


def distant(b, others, basket, least=45):
    """One building, from far off."""
    global BASKET
    top, z0 = float(b["h"]), float(b.get("b", 0))
    rh = float(b.get("rh", 0)) if b.get("rs") else 0.0
    z = top - rh
    for g in parts(b["g"]):
        if g.area < least or top < 4.5:
            continue
        small = g.simplify(0.9)
        g = orient(small if small.geom_type == "Polygon" and small.is_valid and small.area > 0.7 * g.area else g)
        seed = int(abs(g.centroid.x))
        if rh > 2 and b["rs"] in (1, 2, 3, 5):
            BASKET = basket
            C.roof(Polygon(g.exterior), b, z, rh, b["rs"])
        else:
            z = top
            xy, ix = triangulate(g)
            basket.patch("LeadRoof" if b["s"] == "FacadeAbbey" else "RoofFlat", [(x, y, z) for x, y in xy], ix)
        for p, q in C.ring_edges(g):
            L = math.dist(p, q)
            if L < 0.6:
                continue
            nx, ny = (q[1] - p[1]) / L * 1.2, -(q[0] - p[0]) / L * 1.2
            x, y = (p[0] + q[0]) / 2 + nx, (p[1] + q[1]) / 2 + ny
            lo = max((h for o, base, h in others if base < 1 and h > z0 and shapely.contains_xy(o, x, y)), default=z0)
            if lo < z - 1.0:
                basket.wall(b["s"], p, q, max(z0, lo - 0.5) if lo > z0 else z0, z, seed)


def blob(basket, x, y, z, r, h):
    """A tree."""
    pts = [(x, y, z)] + [(x + r * math.cos(a), y + r * math.sin(a), z + h * 0.45) for a in (0.4, 1.97, 3.54, 5.11)] + [(x, y, z + h)]
    basket.patch("Leaves", pts, [0, 2, 1, 0, 3, 2, 0, 4, 3, 0, 1, 4, 5, 1, 2, 5, 2, 3, 5, 3, 4, 5, 4, 1])


# ----------------------------------------------------------------------------- cell by cell

def by_cell(things, at):
    out = collections.defaultdict(list)
    for t in things:
        out[A.cell_of(*at(t))].append(t)
    return out


def middle(g):
    c = g.interpolate(0.5, normalized=True) if g.geom_type == "LineString" else g.representative_point()
    return c.x, c.y


import london_landmarks  # noqa: E402  (it needs what is above)

london_landmarks.prepare(P)
P.RAILS = [dict(up=r.get("up"), g=LineString(list(zip(r["c"][::2], r["c"][1::2]))).intersection(A.NEW)) for r in json.load(gzip.open(os.path.join(HERE, "london_data.json.gz"), "rt", encoding="utf8"))["rails"]]
P.RAILS = [r for r in P.RAILS if not r["g"].is_empty and not (r["up"] and not P.VIADUCT.buffer(1).intersects(r["g"]))]
HOUSES = by_cell(range(len(P.BUILDINGS)), lambda i: middle(P.BUILDINGS[i]["g"]))
_painted = by_cell([r for r in P.CARS + P.OPENED if len(r.get("mid", ())) >= 2], lambda r: middle(LineString(r["mid"])))
_crossings, _zebras = by_cell(P.CROSSINGS, lambda c: c[0]), by_cell(P.ZEBRAS, lambda c: c[0])
_props = by_cell(P.PROPS, lambda p: (p["x"], p["y"]))
_decks = by_cell(P.DECKS, lambda d: middle(d[0]))
SHORE = prep(P.RIVER.buffer(75))
CELLS = A.cells()
FAR_CELLS = A.far_cells()
_dusk = by_cell([dict(g=W.polygon(b["p"]) if isinstance(b["p"][0][0], (list, tuple)) else Polygon(list(zip(b["p"][0][::2], b["p"][0][1::2]))), h=b.get("h"), b=0) for b in SKYLINE], lambda b: middle(b["g"]))
_westminster = by_cell([b for b in W.STANDING if not SHORE.intersects(b["g"]) or b["h"] < 12], lambda b: middle(b["g"]))
_new = set(CELLS)


def near_cell(cell):
    area = A.cell_box(*cell)
    r = random.Random(cell[0] * 1009 + cell[1] * 9176 + SEED)
    C.rnd = r
    centre = (int(area.bounds[0]) + A.CELL // 2, int(area.bounds[1]) + A.CELL // 2)
    ground, paint, walls, riverside, solid, bank = M.Basket(0.01, 0.001), M.Basket(0.01, 0.001), M.Basket(), M.Basket(), M.Basket(0.02, 0.01), M.Basket(0.02, 0.01)
    lay(cell, area.intersection(A.NEW), ground)
    embankment(area, riverside, bank)
    railway(area, walls, solid, r)
    rails(area, paint)
    paint_streets(_painted[cell], _crossings[cell], _zebras[cell], paint)
    beacons(_zebras[cell], walls)
    global BASKET
    for i in HOUSES[cell]:
        BASKET = riverside if SHORE.intersects(P.BUILDINGS[i]["g"]) else walls
        build(i, solid, r)
    for deck, name, walkway in _decks[cell]:
        bridge(deck, name, walkway, riverside, bank, paint)
    BASKET = riverside
    london_landmarks.build(cell, sys.modules[__name__], riverside, solid, bank)
    props = _props[cell]
    size = M.write(os.path.join(OUT, f"n_{cell[0]}_{cell[1]}.bytes"), centre, [("ground", ground), ("paint", paint), ("walls", walls), ("riverside", riverside), ("solid", solid), ("bank", bank)], props)
    return cell, size, ground.corners() + paint.corners() + walls.corners() + riverside.corners(), ground.triangles() + paint.triangles() + walls.triangles() + riverside.triangles(), solid.triangles(), len(props)


_leafy = {"TreeA": (2.6, 6.5), "TreeB": (2.4, 6), "TreeC": (2.2, 5.5), "PlaneA": (5, 14), "PlaneB": (5, 13), "PlaneC": (4.5, 12)}
_old_trees = by_cell([p for p in W.PROPS if p["t"] in _leafy], lambda p: (p["p"][0], p["p"][2]))
_wet = P.RIVER.union(unary_union([W.polygon(g) if isinstance(g, list) else g for g in W.RIVER_FAR]).difference(A.PLAY.buffer(20)))


def far_cell(cell):
    area = A.cell_box(*cell)
    r = random.Random(cell[0] * 1009 + cell[1] * 9176 + SEED + 1)
    centre = (int(area.bounds[0]) + A.CELL // 2, int(area.bounds[1]) + A.CELL // 2)
    b, old = Far(), Far()
    laid = P.LAID.get((int(area.bounds[0]) // P.TILE, int(area.bounds[1]) // P.TILE)) if cell in _new else None
    dry, road, green = area.difference(_wet), Polygon(), Polygon()
    if laid is not None:
        road = laid["road"].intersection(area).buffer(1.0).buffer(-1.0).simplify(1.2).buffer(0)
        green = unary_union([g for g in parts(unary_union([laid["green"], laid["grass"]]).intersection(area).simplify(1.5).buffer(0).difference(road)) if g.area > 40])
    inside = A.REGION.intersection(area)
    if inside.area > 1:
        road, green = road.difference(inside), green.difference(inside)
    grounds = [(b, dry.difference(inside), road, green)]
    if inside.area > 1:
        road = W.ROAD_LAND.intersection(inside).simplify(1.2).buffer(0).intersection(inside)
        grounds.append((old, dry.intersection(inside), road, W.GRASS.intersection(inside).simplify(1.5).buffer(0).intersection(inside).difference(road)))
    for basket, land, road, green in grounds:
        for mat, g, z in (("Road", road, 0.0), ("Grass", green, 0.12), ("Paving", land.difference(road).difference(green), 0.1)):
            for p in parts(g):
                xy, ix = triangulate(p)
                basket.patch(mat, [(x, y, z) for x, y in xy], ix)
    for i in HOUSES[cell]:
        if not P.BUILDINGS[i].get("skip"):
            distant(P.BUILDINGS[i], neighbours(i), b)
    for q in _westminster[cell]:
        distant(q, [], old)
    for q in _dusk[cell]:                                # the city past the edges
        if A.PLAY.contains(q["g"].representative_point()):
            continue
        z = zone(*cell_middle(cell))
        area_ = q["g"].area
        h = q["h"] or 3.2 * r.randint(*FLOORS[z]) + (2 if area_ < 300 else 4)
        distant(dict(q, h=h, s=pick(r, STYLES[z][1 if area_ > 420 else 0]) if h < 45 else r.choice(("FacadeGlass", "FacadeGlassBlue", "FacadeConcrete")), rs=0), [], b, 60)
    for p in _props[cell]:
        if p["t"] in _leafy:
            blob(b, p["x"], p["y"], p["z"] + 0.2, *_leafy[p["t"]])
    for p in _old_trees[cell]:
        blob(old, p["p"][0], p["p"][2], p["p"][1] + 0.2, *_leafy[p["t"]])
    for i in _river.query(area, predicate="intersects"):      # the river wall
        shore = orient(parts(P.RIVER)[i])
        for ring in [shore.exterior] + list(shore.interiors):
            for l in lines(LineString(ring.coords).simplify(1.0).intersection(area).difference(A.REGION)):      # Westminster's own is always there
                for p, q in zip(l.coords, l.coords[1:]):
                    b.face("Quay", [(*q, WATER - 0.5), (*p, WATER - 0.5), (*p, 1.0), (*q, 1.0)])
                    b.face("Quay", [(*p, 0), (*q, 0), (*q, 1.0), (*p, 1.0)])
    global BASKET
    BASKET = b
    for i in _viaduct.query(area, predicate="intersects"):
        for p in parts(parts(P.VIADUCT)[i].intersection(area).simplify(0.6)):
            C.flat("Gravel", p, P.VIADUCT_Z + 0.5)
            for s, t in C.ring_edges(p):
                C.wall("BrickStock", s, t, 0 if P.ARCHES.distance(Point(s)) < 1 else 5, P.VIADUCT_Z + 1.2)
    for deck, name, walkway in _decks[cell]:
        for p in parts(deck):
            C.flat("Road", p, 0.02)
            for s, t in C.ring_edges(p):
                C.wall(BRIDGES.get(name, ("CastIron",))[0], s, t, -1.5, 1.1)
                C.wall(BRIDGES.get(name, ("CastIron",))[0], t, s, 0, 1.1)
    london_landmarks.build_far(cell, sys.modules[__name__], b)
    size = M.write(os.path.join(OUT, f"f_{cell[0]}_{cell[1]}.bytes"), centre, [("far", b), ("farwestminster", old)])
    return cell, size, b.corners() + old.corners(), b.triangles() + old.triangles(), 0, 0


def cell_middle(c):
    return (c[0] + 0.5) * A.CELL, (c[1] + 0.5) * A.CELL


# ----------------------------------------------------------------------------- the river and the atlas

def river():
    b = M.Basket(0.5, 0.01)
    for p in parts(_wet.buffer(1.5).simplify(0.5)):
        xy, ix = triangulate(p)
        b.patch("Water", [(x, y, WATER) for x, y in xy], ix, uv=M.WORLD, scale=40.0)
    return M.write(os.path.join(ENV, "River.bytes"), (900, 0), [("water", b)])


def ponds():
    b = M.Basket(0.5, 0.01)
    for p in parts(P.PONDS.simplify(0.3)):
        xy, ix = triangulate(p)
        b.patch("PondWater", [(x, y, -0.01) for x, y in xy], ix, uv=M.WORLD, scale=20.0)
    return M.write(os.path.join(ENV, "Ponds.bytes"), (900, 0), [("water", b)])


def atlas(size=2048):
    """One picture with every kind of wall on it, and a palette of plain colours in what is left over."""
    from PIL import Image
    folder = os.path.join(ROOT, "Assets/_BigG/Textures/City")
    tile = size // ATLAS
    pad = int(tile * PAD)
    inner = tile - 2 * pad
    for kind, ext, base in (("BaseColor", "jpg", (90, 90, 90)), ("Emission", "png", (0, 0, 0))):
        sheet = Image.new("RGB", (size, size), base)
        for i, name in enumerate(TILES):
            img = Image.open(os.path.join(folder, f"{name}_{kind}.{ext}")).convert("RGB").resize((inner, inner), Image.LANCZOS)
            if kind == "BaseColor" and "Glass" in name:      # up close it reflects the sky; from here the colour has to do it
                img = Image.blend(img, Image.new("RGB", img.size, (132, 156, 176)), 0.55)
            big = Image.new("RGB", (tile, tile))
            for dx in (-1, 0, 1):                        # carry on round the edges
                for dy in (-1, 0, 1):
                    big.paste(img, (pad + dx * inner, pad + dy * inner))
            sheet.paste(big, (i % ATLAS * tile, size - (i // ATLAS + 1) * tile))
        if kind == "BaseColor":
            tint = {"LeadRoof": (112, 116, 120), "DomeGreen": (120, 158, 145), "Leaves": (58, 76, 36), "Portland": (212, 206, 192), "CastIron": (66, 68, 70), "TrimWhite": (222, 220, 212), "Water": (40, 46, 40), "BrickStock": (150, 124, 92), "BrickRed": (134, 74, 56)}
            files = {"RoofFlat": "RoofFlat", "RoofSlate": "RoofSlate", "Road": "../Road", "Paving": "Paving", "Grass": "Grass", "Gravel": "Gravel", "Concrete": "Concrete"}
            t = len(TILES)
            s = tile // 4
            for name, i in list(SWATCHES.items())[:16]:
                if name in files:
                    one = Image.open(os.path.join(folder, files[name] + "_BaseColor.jpg")).convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))
                else:
                    one = tint[name]
                x, y = t % ATLAS * tile + i % 4 * s, size - (t // ATLAS * tile + (i // 4 + 1) * s)
                sheet.paste(one, (x, y, x + s, y + s))
        sheet.save(os.path.join(ENV, f"FarCity_{kind}.png"), optimize=True)


def screens():
    """The adverts at Piccadilly Circus. The names are the game's own shops."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = 512, 1024
    sheet = Image.new("RGB", (w * 4, h * 2))
    font = lambda size: ImageFont.truetype(os.path.join(ROOT, "Assets/_BigG/UI/Fonts/BarlowCondensed-700.ttf"), size)
    ads = [("BIG", "FRY", "fish & chips", (214, 22, 28), (255, 236, 120)), ("BET", "REGRET", "when it's gone, it's gone", (10, 92, 44), (246, 226, 40)), ("MIND THE", "CRUMBS", "fresh every morning", (54, 178, 170), (255, 255, 255)),
           ("BIG", "G", "the city is yours", (12, 12, 16), (255, 196, 64)), ("PIE", "HARD", "hot pies & mash", (120, 28, 20), (255, 224, 178)), ("SNIP", "HAPPENS", "walk-ins welcome", (238, 236, 230), (34, 34, 40)),
           ("NOPE", "EXPECTATIONS", "the musical", (72, 28, 128), (255, 170, 240)), ("LUNDOWN", "NEWS", "& booze", (18, 40, 150), (255, 255, 255))]
    for i, (a, b, small, back, ink) in enumerate(ads):
        img = Image.new("RGB", (w, h), back)
        d = ImageDraw.Draw(img)
        for k in range(0, h, 4):                      # brighter towards the top, like a screen lit from behind
            t = 1.12 - 0.45 * k / h
            d.rectangle((0, k, w, k + 4), fill=tuple(min(255, int(c * t)) for c in back))
        for r in (430, 330, 230):
            d.ellipse((w / 2 - r, h * 0.42 - r, w / 2 + r, h * 0.42 + r), outline=tuple(int(c * 0.6 + e * 0.4) for c, e in zip(back, ink)), width=6)
        y = h * 0.27
        for word in (a, b):
            size = 300
            while d.textlength(word, font=font(size)) > w * 0.86:
                size -= 4
            d.text((w / 2, y), word, font=font(size), fill=ink, anchor="mt")
            y += size * 0.92
        d.text((w / 2, h * 0.86), small, font=font(52), fill=ink, anchor="mm")
        sheet.paste(img, (i % 4 * w, i // 4 * h))
    sheet.save(os.path.join(ROOT, "Assets/_BigG/Textures/City/PiccadillyScreens.png"), optimize=True)


def main():
    import london_plan_tools as T
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(ENV, exist_ok=True)
    only = [tuple(map(int, a.split(","))) for a in sys.argv[1:] if "," in a]
    if not only:
        atlas()
        screens()
        print("river", river() // 1024, "KB, ponds", ponds() // 1024, "KB")
    step("ready")
    near = T.spread(near_cell, only or CELLS)
    step("near cells")
    far = T.spread(far_cell, only or FAR_CELLS)
    step("far cells")
    for name, rows in (("near", near), ("far", far)):
        rows.sort(key=lambda r: -r[3])
        print(f"{name}: {len(rows)} cells, {sum(r[1] for r in rows) / 1e6:.1f} MB, {sum(r[3] for r in rows) / 1e6:.2f} M triangles; on average {sum(r[2] for r in rows) // len(rows)} corners, {sum(r[3] for r in rows) // len(rows)} triangles; the heaviest", rows[:3])
    if not only:
        keep = {f"n_{i}_{j}.bytes" for i, j in CELLS} | {f"f_{i}_{j}.bytes" for i, j in FAR_CELLS}
        for f in os.listdir(OUT):
            if f.endswith(".bytes") and f not in keep:
                os.remove(os.path.join(OUT, f))


if __name__ == "__main__":
    main()
