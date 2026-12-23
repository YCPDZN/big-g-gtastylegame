"""
The plan of Westminster: ground, traffic lanes, lights, pavements, parking, props and the map.

Everything starts from westminster_data.json: the real streets, building outlines and heights, river, lake and
parks of the square mile round Parliament, in metres east and north of Big Ben (51.500729 N, 0.124625 W).
This file turns them into what the game needs. It is imported by westminster_city.py (geometry), and needs
shapely, numpy and Pillow but not Blender. Seeded, so the same city comes out every time.

Coordinates are (east, north, up). Unity's are (east, up, north), so +x is east and +z is north in the game.
"""
import collections
import json
import math
import os
import random

import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "westminster_data.json"), encoding="utf8") as _f:
    DATA = json.load(_f)

SEED = 1097                                   # the year Westminster Hall was begun
X0, Y0, X1, Y1 = DATA["bounds"]
REGION = box(X0, Y0, X1, Y1)
KERB = 0.15
WATER_Z = -4.2
LAKE_Z = -0.35
LM = {k: tuple(v) for k, v in DATA["landmarks"].items()}


def pairs(flat):
    return list(zip(flat[::2], flat[1::2]))


def polygon(rings):
    p = Polygon(pairs(rings[0]), [pairs(r) for r in rings[1:]])
    return p if p.is_valid else p.buffer(0)


def parts(g):
    if g.is_empty:
        return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 0.02]


def lines(g):
    if g.is_empty:
        return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "LineString" and p.length > 0.05]


RIVER = polygon(DATA["river"])
RIVER_FAR = [polygon(r) for r in DATA["river_far"]]
LAKE = polygon(DATA["lake"])
ROADS = [dict(r, c=[tuple(p) for p in r["c"]], g=LineString(r["c"])) for r in DATA["roads"] if r["n"] != "Waterloo Bridge"]
BUILDINGS = [dict(b, g=polygon([b["p"]] + b.get("i", []))) for b in DATA["buildings"]]
FAR = DATA["far"]
STANDING = [b for b in BUILDINGS if b.get("b", 0) < 3 and not b["g"].is_empty]
_BT = STRtree([b["g"] for b in STANDING])


def near_building(x, y, margin):
    p = Point(x, y)
    return any(STANDING[i]["g"].distance(p) < margin for i in _BT.query(p.buffer(margin)))


# ----------------------------------------------------------------------------- bridges

class Bridge:
    """A road bridge: straight between its abutments, humped in the middle."""

    def __init__(self, name, spans, hump, deck):
        road = [r for r in ROADS if r["n"] == name]
        g = LineString([p for r in road for p in (r["c"] if r["c"][0][0] <= r["c"][-1][0] else r["c"][::-1])]) if len(road) == 1 else max((r["g"] for r in road), key=lambda g: g.length)
        wet = max(lines(g.intersection(RIVER)), key=lambda q: q.length)
        a, b = wet.coords[0], wet.coords[-1]
        if a[0] > b[0]:
            a, b = b, a
        self.name, self.a, self.b, self.spans, self.hump, self.deck = name, a, b, spans, hump, deck
        self.L = math.dist(a, b)
        self.u = ((b[0] - a[0]) / self.L, (b[1] - a[1]) / self.L)
        self.n = (-self.u[1], self.u[0])
        self.width = road[0]["w"]
        self.poly = Polygon([self.at(-4, -deck / 2), self.at(self.L + 4, -deck / 2), self.at(self.L + 4, deck / 2), self.at(-4, deck / 2)])

    def at(self, s, o):
        return (self.a[0] + self.u[0] * s + self.n[0] * o, self.a[1] + self.u[1] * s + self.n[1] * o)

    def along(self, x, y):
        return (x - self.a[0]) * self.u[0] + (y - self.a[1]) * self.u[1]

    def across(self, x, y):
        return (x - self.a[0]) * self.n[0] + (y - self.a[1]) * self.n[1]

    def z(self, s):
        t = min(1.0, max(0.0, s / self.L))
        return self.hump * math.sin(math.pi * t) ** 2 if 0 < t < 1 else 0.0


# Westminster Bridge: 7 arches, 26 m wide, green. Lambeth Bridge: 5 arches, about 20 m wide, red.
BRIDGES = [Bridge("Westminster Bridge", 7, 2.6, 26.0), Bridge("Lambeth Bridge", 5, 2.6, 20.0)]
for _b in BRIDGES:      # the carriageway runs dead straight over the water
    for _r in ROADS:
        if _r["n"] == _b.name and _r["g"].length > 150:
            c = [p for p in _r["c"] if not -2 < _b.along(*p) < _b.L + 2]
            head = [p for p in c if _b.along(*p) <= 0]
            tail = [p for p in c if _b.along(*p) > 0]
            mid = [_b.at(_b.L * k / 12, 0) for k in range(13)]
            if _r["c"][0][0] < _r["c"][-1][0]:
                _r["c"] = head + mid + tail
            else:
                _r["c"] = tail + mid[::-1] + head
            _r["g"] = LineString(_r["c"])


def ground_z(x, y):
    """Height of the road surface: flat, except over the bridges."""
    for b in BRIDGES:
        if abs(b.across(x, y)) < b.deck / 2 + 1 and 0 < b.along(x, y) < b.L:
            return b.z(b.along(x, y))
    return 0.0


def U(x, y, z=None):
    return [round(x, 2), round(ground_z(x, y) if z is None else z, 3), round(y, 2)]


# ----------------------------------------------------------------------------- ground

CARS = [r for r in ROADS if not r["foot"]]
RESERVED = {"Whitehall", "Parliament Street"}       # memorials stand down the middle of these
RED_ROADS = {"The Mall", "Spur Road", "Queen's Gardens", "Constitution Hill"}
for _b in BUILDINGS:          # two whose material the map doesn't record
    _c = _b["g"].centroid
    if -195 < _c.x < -145 and -565 < _c.y < -505 and _b["g"].area > 400:      # St John's, Smith Square
        _b.update(s="FacadePortland", h=15.0)
    if -262 < _c.x < -222 and -62 < _c.y < -8:                                # the Supreme Court, in Portland stone Gothic
        _b["s"] = "FacadeAbbey"
_deck = unary_union([b.poly for b in BRIDGES])
_solid = unary_union([b["g"].buffer(0.6, join_style=2) for b in STANDING if b["g"].area > 25])
_bodies = [r["g"].buffer(r["w"] / 2) for r in ROADS]
ROAD = unary_union(_bodies)
ROAD = ROAD.buffer(4.5).buffer(-4.5)                       # rounded kerbs at the corners
_core = unary_union([r["g"].buffer(max(2.2, r["w"] / 2 - 1.2)) for r in CARS])
ROAD = ROAD.difference(_solid).union(_core).difference(RIVER.difference(_deck)).intersection(REGION)
ROAD = unary_union([p for p in parts(ROAD.buffer(0)) if p.area > 30]).simplify(0.06)
ROAD_LAND = ROAD.difference(_deck)
RED = unary_union([r["g"].buffer(r["w"] / 2 + 5) for r in ROADS if r["n"] in RED_ROADS]).intersection(ROAD_LAND)
RED = RED.difference(unary_union([r["g"].buffer(r["w"] / 2 + 0.2) for r in ROADS if r["n"] not in RED_ROADS and r["w"] >= 9]))
LAND = REGION.difference(RIVER).union(_deck.intersection(REGION))

PARADE = Polygon([(-318, 540), (-306, 556), (-204, 571), (-187, 505), (-184, 470), (-196, 414), (-292, 398), (-303, 445)])   # Horse Guards
TRAFALGAR = Polygon([(-291, 868), (-203, 889), (-190, 866), (-183, 800), (-192, 768), (-262, 772), (-275, 800)])
PARADE = PARADE.difference(ROAD.buffer(2)).difference(_solid)
_paths = unary_union([LineString(p["c"]).buffer(p["w"] / 2) for p in DATA["paths"]]).difference(LAKE.buffer(0.5))
GREEN = unary_union([polygon(g) for g in DATA["green"]]).buffer(3.5).buffer(-3.5)      # closes the gaps the paths leave
_square = Polygon([(x, y) for x, y in ((-189, 7), (-137, 3), (-136, -37), (-186, -34))])      # Parliament Square's lawn
GREEN = GREEN.difference(_square.buffer(9)).union(_square).difference(ROAD.buffer(3.2)).difference(LAKE).difference(PARADE).difference(TRAFALGAR).difference(_solid).difference(RIVER.buffer(3.5)).intersection(REGION)
GREEN = unary_union([p for p in parts(GREEN.buffer(-1).buffer(1)) if p.area > 60])
PATHS = _paths.intersection(GREEN.buffer(4)).difference(ROAD).difference(_solid)
GRASS = GREEN.difference(PATHS)
_holes = unary_union([ROAD, LAKE, GRASS, PATHS, PARADE])
PAVING = LAND.difference(_deck).difference(_holes)
WOOD = unary_union([polygon(g) for g in DATA["wood"]]).intersection(GRASS)

# Where a street and a building disagree by a metre or two the building gives way; where the street really runs
# through it (Admiralty Arch and the like) the building gets an archway.
_clear = _core.buffer(0.9)
for _b in BUILDINGS:
    if _b.get("b", 0) > 6 or not _b["g"].intersects(_clear) or _b["g"].within(RIVER):
        continue
    left = _b["g"].difference(_clear)
    big = [p for p in parts(left) if p.area > 0.12 * _b["g"].area and p.area > 25]
    if len(big) >= 2 and _b["h"] > 11 and left.area > 0.45 * _b["g"].area:
        _b["arch"] = _clear
    else:
        big = [p.simplify(0.4) for p in parts(left.buffer(-0.8, join_style=2).buffer(0.8, join_style=2)) if p.area > 12]
        _b["g"] = unary_union(big) if big else Polygon()
BUILDINGS = [b for b in BUILDINGS if not b["g"].is_empty]
# Outlines overlap where one volume rises out of another: cut the lower one back, so no two walls share a plane.
BUILDINGS.sort(key=lambda b: -b["h"])
_t = STRtree([b["g"] for b in BUILDINGS])
_eaves = [b["h"] - (b.get("rh", 3) if b.get("rs") else 0) for b in BUILDINGS]
_whole = [b["g"] for b in BUILDINGS]
for _i, _b in enumerate(BUILDINGS):
    if _b.get("rs") or "arch" in _b or (_b.get("pt") and _b["s"] in ("FacadeGothic", "FacadeAbbey")):
        continue
    over = [int(j) for j in _t.query(_whole[_i]) if j < _i and _eaves[j] >= _b["h"] - 0.01 and BUILDINGS[j].get("b", 0) <= _b.get("b", 0) and "arch" not in BUILDINGS[j]]
    over = [_whole[j] for j in over if _whole[j].intersection(_whole[_i]).area > 1.0]
    if over:
        left = _whole[_i].difference(unary_union(over)).buffer(-0.25, join_style=2).buffer(0.25, join_style=2)
        _b["g"] = unary_union([q for q in parts(left) if q.area > 6])
BUILDINGS = [b for b in BUILDINGS if not b["g"].is_empty]
STANDING = [b for b in BUILDINGS if b.get("b", 0) < 3]
_BT = STRtree([b["g"] for b in STANDING])

# ----------------------------------------------------------------------------- junctions and lanes


def cut_line(g, a, b):
    """The part of a line between two distances along it."""
    L = g.length
    a, b = max(0.0, a), min(L, b)
    pts = [g.interpolate(a).coords[0]]
    d = 0.0
    c = list(g.coords)
    for p, q in zip(c, c[1:]):
        d += math.dist(p, q)
        if a + 0.3 < d < b - 0.3:
            pts.append(q)
    pts.append(g.interpolate(b).coords[0])
    return pts


def offset(pts, o):
    """A polyline moved sideways by o metres to its left."""
    out = []
    n = len(pts)
    for i, p in enumerate(pts):
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        d1 = _unit(sub2(p, a)) if i > 0 else None
        d2 = _unit(sub2(b, p)) if i < n - 1 else None
        d1, d2 = d1 or d2, d2 or d1
        nx, ny = -(d1[1] + d2[1]), d1[0] + d2[0]
        l = math.hypot(nx, ny) or 1.0
        k = max(0.5, (nx * -d1[1] + ny * d1[0]) / l)
        out.append((p[0] + nx / l * o / k, p[1] + ny / l * o / k))
    return out


def sub2(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _unit(v):
    l = math.hypot(*v)
    return (v[0] / l, v[1] / l) if l > 1e-9 else None


class Arm:
    def __init__(self, road, node, start):
        self.road, self.node, self.start = road, node, start
        g = road["g"]
        p = g.interpolate(0 if start else g.length)
        q = g.interpolate(min(14, g.length * 0.5) if start else g.length - min(14, g.length * 0.5))
        self.angle = math.atan2(q.y - p.y, q.x - p.x)
        self.hw = road["w"] / 2
        self.trim = 3.0


def meet(cars):
    """Where streets meet: the arms at each junction, how far back each one is cut, and where the junction is."""
    nodes = collections.defaultdict(list)
    for r in cars:
        nodes[r["a"]].append(Arm(r, r["a"], True))
        nodes[r["b"]].append(Arm(r, r["b"], False))
    node_at = {}
    for n, arms in nodes.items():
        a = arms[0]
        node_at[n] = a.road["c"][0] if a.start else a.road["c"][-1]
        for a in arms:
            need = 3.0
            for b in arms:
                if a is b:
                    continue
                t = abs((a.angle - b.angle + math.pi) % (2 * math.pi) - math.pi)
                if t < 2.65:
                    t = max(t, 0.35)
                    need = max(need, (b.hw + a.hw * math.cos(t)) / math.sin(t) + 2.2)
            a.trim = min(need, 26.0, 0.40 * a.road["g"].length)
    return nodes, node_at


NODES, NODE_AT = meet(CARS)
NODE_ID = {n: i for i, n in enumerate(sorted(NODES))}


def has_signal(arms):
    big = [a for a in arms if a.hw >= 5.4]
    return len(arms) >= 3 and len(big) >= 2 and any(a.road["l"] >= 2 for a in arms)


SIGNALS = {n for n, arms in NODES.items() if has_signal(arms)}
for n in list(SIGNALS):        # not two sets of lights within a car's length of each other
    for m in list(SIGNALS):
        if n < m and n in SIGNALS and math.dist(NODE_AT[n], NODE_AT[m]) < 32 and len(NODES[m]) <= len(NODES[n]) and not any(a.road["ow"] for a in NODES[m]):
            SIGNALS.discard(m)


def set_axes(nodes):
    """Which arms of a junction get their green light together."""
    for arms in nodes.values():
        main = max(arms, key=lambda a: a.hw)
        off = lambda a: abs((a.angle - main.angle + math.pi / 2) % math.pi - math.pi / 2)
        for a in arms:
            a.axis = 0 if off(a) < 0.7 else 1
        if all(a.axis == 0 for a in arms):
            max(arms, key=off).axis = 1


set_axes(NODES)


def lane_offsets(r):
    if "o" in r:                # worked out already (Tools/London)
        return r["o"]
    w = r["w"]
    if r["ow"]:
        lw = w / r["l"]
        return [-w / 2 + lw * (k + 0.5) for k in range(r["l"])]
    if r["n"] in RESERVED and r["l"] == 2:
        return [4.0, 7.3]
    if r["l"] == 2:
        return [w / 4 * (k + 0.5) for k in range(2)]
    return [1.5 if w == 9 else w / 4]


def bezier(p0, d0, p1, d1):
    L = math.dist(p0, p1) * 0.42
    c0 = (p0[0] + d0[0] * L, p0[1] + d0[1] * L)
    c1 = (p1[0] - d1[0] * L, p1[1] - d1[1] * L)
    n = max(4, min(9, int(math.dist(p0, p1) / 3)))
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * c0[0] + c * c1[0] + d * p1[0], a * p0[1] + b * c0[1] + c * c1[1] + d * p1[1]))
    return out


def plan_lanes(CARS=CARS, NODES=NODES, SIGNALS=SIGNALS, NODE_ID=NODE_ID):
    """Directed lanes. Traffic keeps left. Lane 0 is nearest the middle of the road."""
    lanes = []
    into, outof = collections.defaultdict(list), collections.defaultdict(list)
    arm_of = {(id(a.road), a.start): a for arms in NODES.values() for a in arms}
    for r in CARS:
        A, B = arm_of[(id(r), True)], arm_of[(id(r), False)]
        mid = cut_line(r["g"], A.trim, r["g"].length - B.trim)
        r["mid"] = mid
        for direction in ((1,) if r["ow"] else (1, -1)):
            base = mid if direction > 0 else mid[::-1]
            s_arm, e_arm = (A, B) if direction > 0 else (B, A)
            for k, o in enumerate(lane_offsets(r)):
                pts = offset(base, o)
                sig = NODE_ID[e_arm.node] if e_arm.node in SIGNALS else -1
                lanes.append(dict(p=pts, n=[], s=12.5 if r["l"] >= 2 else 10.5 if r["w"] >= 11 else 8.0, j=NODE_ID[e_arm.node], sig=sig, ax=e_arm.axis,
                                  turn=False, wide=r["w"] >= 11, r=r, k=k))
                into[e_arm.node].append((e_arm, k, len(lanes) - 1))
                outof[s_arm.node].append((s_arm, k, len(lanes) - 1))
    for n in NODES:
        for arm, k, lid in into[n]:
            p = lanes[lid]["p"]
            d0 = _unit(sub2(p[-1], p[-2]))
            options = []
            for out_arm in {id(a): a for a, _, _ in outof[n]}.values():
                if out_arm.road is arm.road:
                    continue
                cands = sorted((kk, i) for a, kk, i in outof[n] if a is out_arm)
                q = lanes[cands[0][1]]["p"]
                d1 = _unit(sub2(q[1], q[0]))
                ang = math.atan2(d0[0] * d1[1] - d0[1] * d1[0], d0[0] * d1[0] + d0[1] * d1[1])
                if abs(ang) > 2.75:
                    continue
                options.append((ang, cands, d1))
            last = arm.road["l"] - 1
            chosen = []
            for ang, cands, d1 in options:
                if abs(ang) < 0.6:
                    chosen.append((ang, cands[min(k, len(cands) - 1)][1], d1))
                elif ang > 0 and k == last:
                    chosen.append((ang, cands[-1][1], d1))
                elif ang < 0 and k == 0:
                    chosen.append((ang, cands[0][1], d1))
            if not chosen and options:
                ang, cands, d1 = min(options, key=lambda t: abs(t[0]))
                chosen = [(ang, cands[min(k, len(cands) - 1)][1], d1)]
            for ang, target, d1 in chosen:
                lanes.append(dict(p=bezier(p[-1], d0, lanes[target]["p"][0], d1), n=[target], s=10.5 if abs(ang) < 0.35 else 6.5, j=NODE_ID[n], sig=-1, ax=-1,
                                  turn=True, wide=lanes[target]["wide"], r=None, k=0))
                lanes[lid]["n"].append(len(lanes) - 1)
    return lanes


LANES = plan_lanes()

# ----------------------------------------------------------------------------- crossings and pavements

CROSSINGS = []       # (centre, unit direction along the road away from the junction, half width)
for n in sorted(SIGNALS):
    for a in NODES[n]:
        g = a.road["g"]
        if g.length < a.trim + 14:
            continue
        s = a.trim + 2.6
        p = g.interpolate(s if a.start else g.length - s)
        q = g.interpolate(s + 2 if a.start else g.length - s - 2)
        CROSSINGS.append(((p.x, p.y), _unit((q.x - p.x, q.y - p.y)), a.hw, a))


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

    inside = REGION.buffer(-5)
    wet = RIVER.buffer(1.2).difference(_deck.buffer(-0.8))
    loops = []
    for p in parts(ROAD.buffer(1.9, join_style=1)):
        for ring in [p.exterior] + list(p.interiors):
            free = LineString(ring.coords).simplify(0.5).intersection(inside).difference(_solid).difference(wet).difference(LAKE)
            merged = unary_union(free)
            from shapely.ops import linemerge
            merged = linemerge(merged) if merged.geom_type == "MultiLineString" else merged
            loops += [l for l in lines(merged) if l.length > 14]
    tree = STRtree(loops)
    stops = [set() for _ in loops]
    pairs_ = []
    for (cx, cy), d, hw, _ in CROSSINGS:
        ends = []
        for s in (1, -1):
            p = Point(cx - d[1] * s * (hw + 1.9), cy + d[0] * s * (hw + 1.9))
            i = int(tree.nearest(p))
            if loops[i].distance(p) < 3.5:
                t = loops[i].project(p)
                stops[i].add(round(t, 2))
                ends.append((i, round(t, 2)))
        if len(ends) == 2:
            pairs_.append(ends)
    made = {}
    for i, l in enumerate(loops):
        ts = set(stops[i]) | {0.0, round(l.length, 2)}
        d = 0.0
        c = list(l.coords)
        for a, b in zip(c, c[1:]):
            d += math.dist(a, b)
            ts.add(round(min(d, l.length), 2))
        ts = sorted(ts)
        full = []
        for a, b in zip(ts, ts[1:]):
            k = max(1, int((b - a) // 24))
            full += [a + (b - a) * j / k for j in range(k)]
        full.append(ts[-1])
        prev = None
        for t in full:
            p = l.interpolate(t)
            m = node(p.x, p.y)
            made[(i, round(t, 2))] = m
            if prev is not None:
                link(prev, m)
            prev = m
    for (a, b) in pairs_:
        if a in made and b in made:
            link(made[a], made[b])
    pavement = len(nodes)
    # park paths
    net = unary_union([LineString(p["c"]) for p in DATA["paths"]])
    for l in lines(net):
        L = l.length
        k = max(1, int(L // 22))
        prev = None
        for j in range(k + 1):
            p = l.interpolate(L * j / k)
            m = node(p.x, p.y)
            if prev is not None:
                link(prev, m)
            prev = m
    xy = np.array(nodes[:pavement])
    deg = collections.Counter(x for e in edges for x in e)
    for m in range(pavement, len(nodes)):
        if deg[m] == 1:
            d = np.hypot(xy[:, 0] - nodes[m][0], xy[:, 1] - nodes[m][1])
            j = int(np.argmin(d))
            if d[j] < 30:
                link(j, m)
    # the big squares, on foot
    for name, pts in (("trafalgar", [(-262, 800), (-228, 800), (-200, 806), (-206, 850), (-246, 842), (-280, 832)]),
                      ("parliament", [(-187, 9), (-160, 9), (-139, 5), (-138, -36), (-188, -34)]),
                      ("parade", [(-290, 430), (-215, 440), (-205, 520), (-285, 530)]), ("eye", [(372, 262), (366, 300), (360, 350), (352, 215), (340, 150), (330, 60)])):
        ids = [node(*p) for p in pts]
        for a, b in zip(ids, ids[1:] + (ids[:1] if name != "eye" else [])):
            link(a, b)
        for m in ids:
            d = np.hypot(xy[:, 0] - nodes[m][0], xy[:, 1] - nodes[m][1])
            j = int(np.argmin(d))
            if d[j] < 34:
                link(j, m)
    # keep what hangs together
    adj = collections.defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    good, left = set(), set(adj)
    while left:
        stack = [left.pop()]
        comp = set(stack)
        while stack:
            for y in adj[stack.pop()]:
                if y not in comp:
                    comp.add(y)
                    stack.append(y)
        left -= comp
        if len(comp) >= 8:
            good |= comp
    order = sorted(good)
    ren = {o: i for i, o in enumerate(order)}
    return [nodes[o] for o in order], sorted((ren[a], ren[b]) for a, b in edges if a in good)


WALK_NODES, WALK_EDGES = plan_walks()

# ----------------------------------------------------------------------------- parking

def plan_parking():
    r = random.Random(SEED + 2)
    out = []
    for road in CARS:
        if road["w"] != 9:
            continue
        for side in (1, -1):
            base = road["mid"] if side > 0 else road["mid"][::-1]
            l = LineString(offset(base, 3.45))
            t = 9.0
            while t < l.length - 9:
                if r.random() < 0.42:
                    p, q = l.interpolate(t), l.interpolate(t + 1)
                    if not near_building(p.x, p.y, 1.5):
                        out.append([round(p.x, 2), 0.0, round(p.y, 2), round(math.degrees(math.atan2(q.x - p.x, q.y - p.y)), 1)])
                t += 6.4
    return out


PARKING = plan_parking()

# ----------------------------------------------------------------------------- props


def face(dx, dy):
    """Unity yaw that turns a prop's front (its -x side) towards a direction."""
    return round(math.degrees(math.atan2(dy, -dx)), 1)


def plan_props():
    r = random.Random(SEED + 1)
    out = []                                   # dicts: t kind, p (x, y, z), r yaw, j junction, a axis
    taken = collections.defaultdict(list)
    road_p, green_p = prep(ROAD.buffer(0.35)), prep(GREEN)

    def free(x, y, gap):
        gx, gy = int(x // 8), int(y // 8)
        return all(math.hypot(x - a, y - b) >= gap for i in (-1, 0, 1) for j in (-1, 0, 1) for a, b in taken[(gx + i, gy + j)])

    def put(kind, x, y, yaw, z=None, gap=1.2, building=0.6, road=True, **more):
        if not (X0 + 2 < x < X1 - 2 and Y0 + 2 < y < Y1 - 2) or not free(x, y, gap) or near_building(x, y, building):
            return False
        if road and road_p.contains(Point(x, y)):
            return False
        if z is None:
            z = ground_z(x, y) + (0.1 if green_p.contains(Point(x, y)) else KERB)
        taken[(int(x // 8), int(y // 8))].append((x, y))
        out.append(dict(t=kind, p=U(x, y, z), r=yaw, **more))
        return True

    def along(g, step, start=None):
        n = max(1, int(g.length // step))
        for i in range(n):
            t = (i + 0.5) * g.length / n if start is None else start + i * step
            if t > g.length - 1:
                return
            p, q = g.interpolate(t), g.interpolate(min(g.length, t + 0.5))
            d = _unit((q.x - p.x, q.y - p.y))
            if d:
                yield i, p.x, p.y, d

    # traffic lights: on the left-hand kerb at each stop line, facing the traffic they stop
    for n in sorted(SIGNALS):
        for a in NODES[n]:
            road = a.road
            if road["ow"] and a.start:
                continue
            g = road["g"]
            s = a.trim + 0.4
            p = g.interpolate(s if a.start else g.length - s)
            q = g.interpolate(s + 1 if a.start else g.length - s - 1)
            d = _unit((q.x - p.x, q.y - p.y))           # away from the junction
            for side in ((1, -1) if road["l"] >= 2 else (1,)):
                x, y = p.x + d[1] * side * (a.hw + 0.8), p.y - d[0] * side * (a.hw + 0.8)
                put("TrafficSignal", x, y, face(*d), z=ground_z(x, y) + KERB, gap=0.5, building=0.2, j=NODE_ID[n], a=a.axis)
    # bus stops, where they really are
    kerbs = [r_ for r_ in ROADS if r_["foot"] != 1]
    kt = STRtree([r_["g"] for r_ in kerbs])
    for x, y, _ in DATA["bus"]:
        i = int(kt.nearest(Point(x, y)))
        g, hw = kerbs[i]["g"], kerbs[i]["w"] / 2
        t = g.project(Point(x, y))
        p, q = g.interpolate(t), g.interpolate(min(g.length, t + 1))
        if p.distance(Point(x, y)) > 18 or t > g.length - 1.5:
            continue
        d = _unit((q.x - p.x, q.y - p.y))
        side = 1 if d[0] * (y - p.y) - d[1] * (x - p.x) > 0 else -1
        px, py = p.x - d[1] * side * (hw + 0.9), p.y + d[0] * side * (hw + 0.9)
        put("BusStop", px, py, face(d[1] * side, -d[0] * side), gap=3, building=0.5)
        put("BusShelter", px - d[1] * side * 1.5 + d[0] * 3.4, py + d[0] * side * 1.5 + d[1] * 3.4, face(d[1] * side, -d[0] * side), gap=3.4, building=1.4)
    # red telephone boxes at the spots people photograph
    for x, y, dx, dy in ((-179, 44.2, 0, -1), (-176.6, 44.0, 0, -1), (-150, 41.4, 0, -1), (-95, 150, 1, 0), (-96, 262, 1, 0), (-170, 640, 1, 0), (-172, 720, 1, 0), (62, 48, -1, 0), (-262, 842, 1, 0), (-332, 45, 0, -1),
                         (-236, -76, .5, -.8), (-560, -238, -.4, .9), (-690, -268, -.3, .9), (-860, -306, -.2, 1), (330, 22, 0, -1), (-300, 700, .5, -.8), (-870, 700, .5, -.8)):
        d = _unit((dx, dy))
        put("PhoneBox", x, y, face(*d), gap=1.5, building=0.3)
    # The Mall: flags and planes on both sides. The Embankment and Birdcage Walk: planes.
    TREES = {"The Mall": (15, 2), "Victoria Embankment": (12, 1), "Birdcage Walk": (14, 1), "Northumberland Avenue": (15, 1), "Constitution Hill": (13, 1), "Millbank": (16, 1), "Horse Guards Road": (16, 1),
             "Abingdon Street": (17, 1), "Lambeth Palace Road": (18, 1), "Vauxhall Bridge Road": (20, 1), "Marsham Street": (24, 1), "Albert Embankment": (15, 1), "Belvedere Road": (18, 1), "Horseferry Road": (24, 1)}
    for road in ROADS:
        if road["n"] == "The Mall" and road["g"].length > 90:
            for i, x, y, d in along(road["g"], 42):
                for s in (1, -1):
                    put("FlagPole", x - d[1] * s * (road["w"] / 2 + 1.0), y + d[0] * s * (road["w"] / 2 + 1.0), face(d[1] * s, -d[0] * s), gap=1)
        if road["n"] in TREES:
            step, rows = TREES[road["n"]]
            for row in range(rows):
                for i, x, y, d in along(road["g"], step):
                    for s in (1, -1):
                        o = road["w"] / 2 + 2.3 + row * 9
                        px, py = x - d[1] * s * o, y + d[0] * s * o
                        if RIVER.distance(Point(px, py)) > 1.5:
                            put(r.choice(["PlaneA", "PlaneB", "PlaneC"]), px, py, round(r.uniform(0, 360), 1), gap=6.5, building=3.6)
    # street lamps: lanterns in the royal and riverside streets, tall lamps elsewhere
    LANTERNS = {"The Mall", "Birdcage Walk", "Constitution Hill", "Spur Road", "Queen's Gardens", "Parliament Square", "Whitehall", "Parliament Street", "St Margaret Street", "Old Palace Yard", "Horse Guards Road",
                "Downing Street", "King Charles Street", "Great George Street", "Dean's Yard", "Queen Anne's Gate", "Old Queen Street", "Smith Square", "Lord North Street", "Barton Street", "Cowley Street", "Westminster Bridge", "Lambeth Bridge",
                "Carlton House Terrace", "Waterloo Place", "Marlborough Road", "Stable Yard Road", "Canon Row", "Great College Street", "St James's Square"}
    for road in ROADS:
        lantern = road["n"] in LANTERNS
        g = road["g"]
        for i, x, y, d in along(g, 22 if lantern else 27):
            bridge = next((b for b in BRIDGES if b.name == road["n"] and 2 < b.along(x, y) < b.L - 2), None)
            for s in (1, -1):
                if s == (1 if i % 2 else -1) and road["l"] < 2:
                    continue
                o = (bridge.deck / 2 - 0.5) if bridge else road["w"] / 2 + 0.65
                put("RiverLamp" if lantern else "StreetLamp", x - d[1] * s * o, y + d[0] * s * o, face(d[1] * s, -d[0] * s), gap=2.2, building=0.4, road=not bridge)
    # riverside: dolphin lamps on the parapet, benches looking at the water
    for l in lines(LineString(RIVER.exterior.coords).intersection(REGION.buffer(-3)).difference(_deck.buffer(3))):
        for i, x, y, d in along(l, 26):
            nx, ny = d[1], -d[0]
            if RIVER.contains(Point(x + nx, y + ny)):
                nx, ny = -nx, -ny
            if any(b["s"] == "FacadeGothic" for b in STANDING if b["g"].distance(Point(x, y)) < 24):
                continue
            put("DolphinLamp", x + nx * 0.35, y + ny * 0.35, face(-nx, -ny), z=1.2, gap=4, building=0.5, road=False)
            if i % 2:
                put("Bench", x + nx * 3.0 + d[0] * 9, y + ny * 3.0 + d[1] * 9, round(math.degrees(math.atan2(-nx, -ny)), 1), gap=2.5, building=1.2)
    # parks
    clear = unary_union([PATHS.buffer(2.6), LAKE.buffer(3.5), _square.buffer(4), ROAD.buffer(4)])
    clear_p = prep(clear)

    def scatter(area, density, kinds):
        for p in parts(area):
            x0, y0, x1, y1 = p.bounds
            q = prep(p)
            for _ in range(int((x1 - x0) * (y1 - y0) / density)):
                x, y = r.uniform(x0, x1), r.uniform(y0, y1)
                pt = Point(x, y)
                if q.contains(pt) and not clear_p.contains(pt):
                    put(r.choice(kinds), x, y, round(r.uniform(0, 360), 1), z=0.05, gap=6.0, building=4.5, road=False)

    scatter(WOOD, 115, ["PlaneA", "PlaneB", "PlaneC", "PlaneB"])
    scatter(GRASS.difference(WOOD), 420, ["PlaneA", "PlaneB", "PlaneC"])
    for island in LAKE.interiors:
        scatter(Polygon(island).buffer(-2), 60, ["PlaneB", "PlaneC"])
    for path in DATA["paths"]:
        g = LineString(path["c"])
        for i, x, y, d in along(g, 24):
            s = 1 if i % 2 else -1
            o = path["w"] / 2 + 0.6
            put("RiverLamp" if i % 2 else "Bench", x - d[1] * s * o, y + d[0] * s * o, round(math.degrees(math.atan2(d[1] * s, -d[0] * s)), 1) if not i % 2 else 0.0, gap=2, building=1)
    # bins by the crossings
    for (cx, cy), d, hw, _ in CROSSINGS:
        if r.random() < 0.45:
            s = r.choice((1, -1))
            put("Bin", cx - d[1] * s * (hw + 1.6) + d[0] * 3, cy + d[0] * s * (hw + 1.6) + d[1] * 3, 0.0, gap=1.5)
    # streets that are shut at the edge of the map: barriers
    for road in ROADS:
        for end in (0, 1):
            g = road["g"]
            p = g.interpolate(0 if end == 0 else g.length)
            if min(p.x - X0, X1 - p.x, p.y - Y0, Y1 - p.y) > 4:
                continue
            p, q = g.interpolate(7 if end == 0 else g.length - 7), g.interpolate(9 if end == 0 else g.length - 9)
            d = _unit((q.x - p.x, q.y - p.y))
            k = int(road["w"] // 2.1)
            for i in range(k):
                o = (i - (k - 1) / 2) * 2.1
                x, y = p.x - d[1] * o, p.y + d[0] * o
                out.append(dict(t="Barrier", p=U(x, y, 0.0), r=face(*d)))
    # bollards across the gates of Downing Street and King Charles Street
    for (x, y), d, n in ((LM["gate_whitehall"], (1, 0), 7), ((-116, 146), (1, 0), 5), ((-326, 163), (-1, 0), 5)):
        for i in range(n):
            put("Bollard", x + d[0] * 3, y + (i - (n - 1) / 2) * 1.5, 0.0, z=0.0, gap=1, building=0.3, road=False)
    return out


PROPS = plan_props()

# ----------------------------------------------------------------------------- names

DISTRICTS = [      # name, (east, north, east, north); the smallest one you're standing in wins
    ("Westminster", (-700, -470, 80, 60)), ("Victoria", (-1345, -745, -640, -75)), ("Millbank", (-420, -745, 60, -330)), ("Whitehall", (-345, 60, 95, 720)),
    ("Parliament Square", (-215, -110, -80, 60)), ("Westminster Abbey", (-300, -250, -100, -78)), ("Houses of Parliament", (-92, -290, 90, 22)), ("Downing Street", (-330, 255, -112, 340)),
    ("Horse Guards Parade", (-318, 390, -150, 575)), ("St James's Park", (-1040, 0, -330, 420)), ("Trafalgar Square", (-310, 735, -120, 905)), ("Charing Cross", (-120, 640, 260, 905)),
    ("St James's", (-1010, 420, -310, 905)), ("Green Park", (-1345, 150, -990, 800)), ("Mayfair", (-1345, 690, -950, 905)), ("Buckingham Palace", (-1345, -150, -1035, 185)), ("Victoria Embankment", (30, 60, 200, 720)),
    ("The Thames", (60, -745, 330, 905)), ("South Bank", (290, 10, 640, 905)), ("Lambeth", (225, -745, 640, 10)), ("Victoria Tower Gardens", (-45, -660, 70, -290)),
]
PLACES = [         # labels on the big map
    ("Big Ben", (6, -4)), ("Houses of Parliament", (0, -150)), ("Westminster Abbey", (-210, -146)), ("Buckingham Palace", (-1215, 40)), ("St James's Park", (-690, 265)), ("The Mall", (-640, 400)),
    ("10 Downing Street", (-215, 292)), ("Horse Guards", (-245, 485)), ("Whitehall", (-120, 420)), ("Trafalgar Square", (-235, 830)), ("London Eye", (345, 290)), ("County Hall", (395, 140)),
    ("Westminster Bridge", (195, 8)), ("Lambeth Bridge", (110, -690)), ("Westminster Cathedral", (-1035, -560)), ("St Thomas' Hospital", (355, -150)), ("Lambeth Palace", (330, -610)), ("River Thames", (190, -330)),
    ("Victoria Street", (-820, -330)), ("Parliament Square", (-160, 22)), ("Green Park", (-1200, 420)), ("Pall Mall", (-640, 610)), ("Smith Square", (-170, -540)), ("Embankment", (75, 480)),
]


def street_names():
    by = collections.defaultdict(list)
    for r in ROADS:
        if r["n"]:
            by[r["n"]].append([v for p in r["g"].simplify(1.5).coords for v in (round(p[0], 1), round(p[1], 1))])
    return [dict(name=n, p=p) for n, ps in sorted(by.items()) for p in ps]


# ----------------------------------------------------------------------------- output

MAP_BOUNDS = (X0 - 20.0, Y0 - 20.0, X1 + 20.0, Y1 + 20.0)
MAP_SCALE = 2.0


def write_json(path, **more):
    flat = lambda pts: [v for p in pts for v in U(*p)]
    data = dict(
        credit=DATA["credit"], bounds=[X0, Y0, X1, Y1], map=dict(bounds=list(MAP_BOUNDS), scale=MAP_SCALE),
        districts=[dict(name=n, rect=list(q)) for n, q in DISTRICTS], places=[dict(name=n, p=list(q)) for n, q in PLACES], streets=street_names(),
        lanes=[dict(p=flat(l["p"]), n=l["n"], s=l["s"], j=l["j"], sig=l["sig"], ax=l["ax"], turn=l["turn"], wide=l["wide"]) for l in LANES],
        junctions=[dict(p=U(*NODE_AT[n]), sig=n in SIGNALS, h=[max(a.trim for a in NODES[n])] * 2) for n in sorted(NODES)],
        walkNodes=[v for x, y in WALK_NODES for v in U(x, y, ground_z(x, y) + KERB)], walkEdges=[v for e in WALK_EDGES for v in e],
        parking=[v for p in PARKING for v in p], props=PROPS, **more)
    with open(path, "w", encoding="utf8") as f:
        json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
    print("wrote", path, os.path.getsize(path) // 1024, "KB")


def paint_map(path):
    """The radar and pause-map image: north up, 2 pixels to the metre."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = MAP_BOUNDS
    W, H = int((x1 - x0) * MAP_SCALE), int((y1 - y0) * MAP_SCALE)
    img = Image.new("RGB", (W, H), (38, 44, 50))
    d = ImageDraw.Draw(img)
    px = lambda p: ((p[0] - x0) * MAP_SCALE, (y1 - p[1]) * MAP_SCALE)

    def fill(g, colour, hole=None):
        for p in parts(g):
            d.polygon([px(q) for q in p.exterior.coords], fill=colour)
            if hole:
                for h in p.interiors:
                    d.polygon([px(q) for q in h.coords], fill=hole)

    pave, water, grass = (70, 76, 84), (34, 74, 104), (58, 98, 56)
    fill(REGION, pave)
    fill(RIVER, water)
    for g in RIVER_FAR:
        fill(g, water)
    for p in parts(GREEN):
        fill(p, grass)
    fill(WOOD, (50, 86, 50))
    for p in parts(GREEN):
        for h in p.interiors:
            q = Polygon(h)
            if not q.intersects(LAKE):
                fill(q.difference(GREEN), pave)
    fill(LAKE, water)
    for h in LAKE.interiors:
        fill(Polygon(h), grass)
    fill(PARADE, (120, 108, 92))
    fill(PATHS, (150, 142, 116))
    for r in sorted(ROADS, key=lambda r: r["w"]):
        c = (150, 154, 160) if r["w"] < 11 else (210, 210, 214)
        if r["foot"] in (1, 3):
            c = (118, 122, 128)
        if r["n"] in RED_ROADS:
            c = (196, 150, 140)
        w = int(r["w"] * MAP_SCALE)
        pts = [px(p) for p in r["g"].coords]
        d.line(pts, fill=c, width=w, joint="curve")
        for q in (pts[0], pts[-1]):
            d.ellipse([q[0] - w / 2, q[1] - w / 2, q[0] + w / 2, q[1] + w / 2], fill=c)
    for b in sorted(BUILDINGS, key=lambda b: b["h"]):
        gothic = b["s"] in ("FacadeGothic", "FacadeAbbey", "FacadeBanded") or b.get("n") in ("County Hall",)
        c = (176, 156, 112) if gothic else (104, 110, 120) if b["h"] < 45 else (128, 136, 148)
        fill(b["g"], c, hole=pave)
    for name, r in (("eye", 0),):
        x, y = LM[name]
        d.line([px((x - 9, y - 66)), px((x + 9, y + 66))], fill=(225, 228, 232), width=10)
    for k in ("nelson", "memorial", "cenotaph"):
        x, y = px(LM[k])
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(225, 205, 150))
    x, y = px((3.6, -3.2))
    d.rectangle([x - 13, y - 13, x + 13, y + 13], fill=(250, 196, 0))
    img.save(path)
    print("wrote", path, img.size)


if __name__ == "__main__":
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..")
    os.makedirs(os.path.join(root, "Assets/_BigG/Environment/Westminster"), exist_ok=True)
    write_json(os.path.join(root, "Assets/_BigG/Environment/Westminster/Westminster.json"))
    paint_map(os.path.join(root, "Assets/_BigG/UI/Map_Westminster.png"))
    kinds = collections.Counter(p["t"] for p in PROPS)
    print(len(ROADS), "streets,", len(LANES), "lanes,", len(SIGNALS), "sets of lights,", len(WALK_NODES), "pavement points,", len(PARKING), "parking spaces,", dict(kinds))
    print("archways:", [(b.get("n"), b["h"], [round(v) for v in b["g"].bounds]) for b in BUILDINGS if "arch" in b])
