"""
The things that outlines and heights can't describe: Tower Bridge, the stonework of the Tower of London, and Piccadilly Circus.
london_build.py calls prepare() once, and build() and build_far() for every cell. B is london_build.py itself.
"""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, box

import london_area as A
import westminster_city as C

K = C.K
BRIDGE = (3419.75, 532.6)                       # between the towers of Tower Bridge
AXIS = math.atan2(570.8 - 494.4, 3435.8 - 3403.7)     # north-east along the road
TOWERS = 41.5                                   # from the middle to each tower
EROS = (-684.6, 1020.0)
CASTLE = box(3200, 690, 3480, 922)
SCREENS = []                                    # the lights at Piccadilly Circus: (left end, right end, bottom, top, UVs)


def prepare(P):
    c, s = math.cos(AXIS), math.sin(AXIS)
    ends = [Point(BRIDGE[0] + c * o, BRIDGE[1] + s * o) for o in (-TOWERS, TOWERS)]
    circus = Point(-690, 1016)
    for b in P.BUILDINGS:
        g = b["g"]
        m = g.centroid
        if any(g.distance(e) < 6 for e in ends) or b.get("n") == "Shaftesbury Memorial Fountain":
            b["skip"] = 1                       # built by hand below
        elif CASTLE.contains(m) and b.get("k") != "house" and b.get("m") not in ("brick", "wood") and not any(w in (b.get("n") or "") for w in ("Fusiliers", "Waterloo", "Hospital")):
            b["s"], b["of"] = "Castle", b.get("of", 0)
    # Piccadilly Lights: along whatever looks at the circus from the north
    n = 0
    for b in P.BUILDINGS:
        if b.get("skip") or b["g"].distance(circus) > 60 or b.get("b", 0) > 3 or b["h"] < 12:
            continue
        for g in getattr(b["g"], "geoms", [b["g"]]):
            run, runs = [], []
            for p, q in C.ring_edges(g):
                L = max(0.01, math.dist(p, q))
                mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                dx, dy = circus.x - mx, circus.y - my
                d = math.hypot(dx, dy)
                seen = d < 62 and ((q[1] - p[1]) * dx - (q[0] - p[0]) * dy) / (L * d) > 0.45 and -30 < math.degrees(math.atan2(-dx, -dy)) < 24 and dy < -12
                if seen and run and run[-1] == p:
                    run.append(q)
                elif seen:
                    run = [p, q]
                    runs.append(run)
            for run in runs:
                line = LineString(run)
                if line.length < 8:
                    continue
                line = line.offset_curve(-0.35)
                k, top = max(1, round(line.length / 8)), min(b["h"] - 1, 19.0)
                for i in range(k):
                    u, v = n % 4 / 4, 0.5 if n % 8 < 4 else 0.0
                    m = 4
                    pts = [line.interpolate((i + j / m) / k, normalized=True).coords[0] for j in range(m + 1)]
                    for j in range(m):
                        SCREENS.append((pts[j], pts[j + 1], 5.2, top, (u + j / m / 4, v, u + (j + 1) / m / 4, v + 0.5)))
                    n += 1
    print("Piccadilly Lights:", n, "screens")


def cells(at):
    return A.cell_of(*at)


def build(cell, B, basket, solid, bank):
    B.BASKET = basket
    if cell == cells(BRIDGE):
        tower_bridge(solid, near=True)
    if cell == cells(EROS):
        eros(solid)
    for a, b, z0, z1, (u0, v0, u1, v1) in SCREENS:
        if cells(a) == cell:
            C.face("Screens", [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
            for z, s in ((z1, 1), (z0, -1)):
                C.face("CastIron", [(*a, z), (*b, z), (*b, z + 0.4 * s), (*a, z + 0.4 * s)][::s], [(0, 0)] * 4)


def build_far(cell, B, basket):
    B.BASKET = basket
    if cell == cells(BRIDGE):
        tower_bridge(None, near=False)
    for a, b, z0, z1, _ in SCREENS:
        if cells(a) == cell:
            C.face("PaintWhite", [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], [(0, 0)] * 4)


def tower_bridge(solid, near):
    """Two gothic towers on their piers, the high walkways, and the chains down to either bank."""
    f = C.Frame(*BRIDGE, AXIS)
    stone, gothic = "Portland", "FacadeAbbey"
    long, wide, leg, spring, top = 7.5, 12.6, 3.0, 8.4, 41.0          # half length along the road, half width, thickness of the legs
    for side in (-1, 1):
        t = C.Frame(*f(side * TOWERS, 0)[:2], AXIS)
        # two legs, with the road between them
        for s in (-1, 1):
            y0, y1 = sorted((s * (wide - leg), s * wide))
            t.box(stone, -long, y0, 0, long, y1, spring, 3.0, top=False)
            if solid is not None:
                c = [t(-long, y0), t(long, y0), t(long, y1), t(-long, y1)]
                for p, q in zip(c, c[1:] + c[:1]):
                    solid.face("Solid", [(p[0], p[1], 0), (q[0], q[1], 0), (q[0], q[1], spring), (p[0], p[1], spring)])
        # the arch over the road: a flat ceiling, with corners cut across
        inner = wide - leg
        ends = [t(-long, -inner, spring), t(long, -inner, spring), t(long, inner, spring), t(-long, inner, spring)]
        C.face(stone, ends[::-1], [(0, 0), (5, 0), (5, 4), (0, 4)])
        for x, turn in ((-long - 0.05, -1), (long + 0.05, 1)):
            for s in (-1, 1):
                pts = [t(x, s * inner, spring - 3.4), t(x, s * (inner - 4.2), spring), t(x, s * inner, spring)]
                C.face(stone, pts if turn * s < 0 else pts[::-1], [(0, 0), (1, 1), (0, 1)])
        # the body, in three stages, with a string course between
        c = [t(-long, -wide), t(long, -wide), t(long, wide), t(-long, wide)]
        for z0, z1 in ((spring, 20.0), (20.0, 31.0), (31.0, top)):
            for p, q in zip(c, c[1:] + c[:1]):
                C.facade(gothic, p[:2], q[:2], z0, z1, 0, 3)
            t.box("Limestone", -long - 0.3, -wide - 0.3, z1 - 0.4, long + 0.3, wide + 0.3, z1 + 0.35, bottom=True)
        # the steep roof, and a lantern on it
        apex = [t(-1.4, -4.5, 59.0), t(1.4, -4.5, 59.0), t(1.4, 4.5, 59.0), t(-1.4, 4.5, 59.0)]
        eave = [t(x, y, top + 0.35) for x, y in ((-long + 1, -wide + 1), (long - 1, -wide + 1), (long - 1, wide - 1), (-long + 1, wide - 1))]
        for i in range(4):
            j = (i + 1) % 4
            C.face("RoofSlate", [eave[i], eave[j], apex[j], apex[i]], [(0, 0), (4, 0), (2.5, 5), (1.5, 5)])
        C.face("LeadRoof", apex, [(0, 0), (1, 0), (1, 1), (0, 1)])
        t.prism(stone, 0, 0, [(59.0, 0.9), (61.5, 0.9), (66.0, 0.0)], 8)
        # turrets at the corners, gables between them
        for x in (-long, long):
            for y in (-wide, wide):
                t.prism(stone, x, y, [(spring - 1.5 if near else spring, 2.1), (46.5, 2.1), (47.0, 2.5), (47.6, 2.5), (47.7, 2.0), (56.5, 0.0)], 8 if near else 6)
                if near:
                    t.ball("Gold", x, y, 56.7, 0.35, 0.35, 0.5, 8, 5)
        for s in (-1, 1):
            t.box(stone, -3.2, s * wide - 0.7, top, 3.2, s * wide + 0.7, 45.0)
            t.box(stone, s * long - 0.7, -4.0, top, s * long + 0.7, 4.0, 46.0)
            for a, b, h in (([t(-3.2, s * wide - 0.7), t(3.2, s * wide - 0.7)], [t(-3.2, s * wide + 0.7), t(3.2, s * wide + 0.7)], 50.0), ([t(s * long - 0.7, -4.0), t(s * long - 0.7, 4.0)], [t(s * long + 0.7, -4.0), t(s * long + 0.7, 4.0)], 51.5)):
                z = 45.0 if h == 50.0 else 46.0
                for (p, q), flip in ((a, False), (b, True)):
                    tri = [(p[0], p[1], z), (q[0], q[1], z), ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, h)]
                    for tr in (tri, tri[::-1]):
                        C.face(stone, tr, [(0, 0), (1.5, 0), (0.75, 1)])
                m0, m1 = [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, h) for p, q in (a, b)]
                for i in (0, 1):
                    quad = [(*a[i][:2], z), (*b[i][:2], z), m1, m0]
                    C.face("RoofSlate", quad, [(0, 0), (0.4, 0), (0.4, 1.4), (0, 1.4)])
                    C.face("RoofSlate", quad[::-1], [(0, 0), (0.4, 0), (0.4, 1.4), (0, 1.4)])
        # the chains: down from the tower, then up again to the gate on the bank
        for s in (-1, 1):
            y = s * (wide - 1.6)
            far = side * 95.0
            path = [(side * long, 33.0), (side * 24, 17.0), (side * 44, 7.5), (side * 60, 4.2), (side * 74, 6.0), (far, 15.5)]
            for (x0, z0), (x1, z1) in zip(path, path[1:]):
                for d, r in ((0.0, 0.42), (2.2, 0.3)):
                    t.beam("PaleBlue", (x0, y, z0 + d), (x1, y, z1 + d), r, 5 if near else 3)
                n = max(1, int(abs(x1 - x0) // 4.5))
                for i in range(n):
                    a, b = i / n, (i + 0.5) / n
                    at = lambda k, d: (x0 + (x1 - x0) * k, y, z0 + (z1 - z0) * k + d)
                    if near:
                        t.beam("WhiteSteel", at(a, 0), at(b, 2.2), 0.12, 3)
                        t.beam("WhiteSteel", at(b, 2.2), at((i + 1) / n, 0), 0.12, 3)
                        if at(a, 0)[2] > 2:
                            t.beam("PaleBlue", (at(a, 0)[0], y, 1.0), at(a, 0), 0.1, 3)
    # the walkways
    x = TOWERS - long
    for s in (-1, 1):
        y0, y1 = sorted((s * 5.2, s * 9.0))
        f.box("PaleBlue", -x, y0, 32.6, x, y1, 33.4, bottom=True)
        f.box("PaleBlue", -x, y0, 36.6, x, y1, 37.2, bottom=True)
        f.box("FacadeGlass" if near else "MetalGrey", -x, y0 + 0.25, 33.4, x, y1 - 0.25, 36.6, 24.0, top=False)
        if near:
            for y in (y0, y1):
                n = 16
                for i in range(n):
                    a, b = -x + 2 * x * i / n, -x + 2 * x * (i + 1) / n
                    f.beam("WhiteSteel", (a, y, 33.4), (b, y, 36.6), 0.09, 3)
                    f.beam("WhiteSteel", (b, y, 33.4), (a, y, 36.6), 0.09, 3)


def eros(solid):
    """The fountain in the middle of Piccadilly Circus, and the archer on top."""
    f = C.Frame(*EROS, 0.0)
    for i in range(5):                              # steps to sit on
        f.prism("Ashlar", 0, 0, [(i * 0.17, 5.2 - i * 0.42), (i * 0.17 + 0.17, 5.2 - i * 0.42)], 8, 2.0)
    f.prism("Bronze", 0, 0, [(0.85, 2.5), (1.5, 2.7), (1.9, 2.2), (2.0, 1.5), (3.4, 1.0), (3.9, 1.6), (4.2, 1.7), (4.4, 0.9), (6.0, 0.55), (6.8, 0.9), (7.1, 0.35)], 8)
    m = "WhiteSteel"
    f.beam(m, (0, 0, 7.1), (0.12, 0, 8.0), 0.09, 6)            # one leg, leaning forward
    f.beam(m, (0.12, 0, 8.0), (-0.65, 0.05, 8.35), 0.08, 6)    # the other behind
    f.beam(m, (0.12, 0, 8.0), (0.32, 0, 8.75), 0.17, 6)
    f.ball(m, 0.42, 0, 9.0, 0.15, 0.13, 0.17, 8, 6)
    f.beam(m, (0.32, 0, 8.7), (1.05, 0.1, 8.75), 0.06, 5)      # the bow arm
    f.beam(m, (0.32, 0, 8.7), (0.0, -0.35, 8.85), 0.06, 5)
    for a, b in (((1.05, 0.1, 8.2), (1.18, 0.1, 8.75)), ((1.18, 0.1, 8.75), (1.05, 0.1, 9.3))):
        f.beam(m, a, b, 0.03, 4)
    for s in (-1, 1):                                          # wings, seen from both sides
        w = [f(0.2, s * 0.05, 8.65), f(-0.35, s * 0.7, 9.35), f(-0.75, s * 0.95, 9.0), f(-0.45, s * 0.35, 8.45)]
        C.face(m, w, [(0, 0)] * 4)
        C.face(m, w[::-1], [(0, 0)] * 4)
    ring = [f(4.9 * math.cos(math.pi * (i + 0.5) / 4), 4.9 * math.sin(math.pi * (i + 0.5) / 4)) for i in range(8)]
    drum = [f(2.6 * math.cos(math.pi * (i + 0.5) / 4), 2.6 * math.sin(math.pi * (i + 0.5) / 4)) for i in range(8)]
    for (ps, h) in ((ring, 0.35), (drum, 4.2)):
        for p, q in zip(ps, ps[1:] + ps[:1]):
            solid.face("Solid", [(p[0], p[1], 0), (q[0], q[1], 0), (q[0], q[1], h), (p[0], p[1], h)])
        solid.patch("Solid", [(p[0], p[1], h) for p in ps], [i for k in range(1, 7) for i in (0, k, k + 1)])
