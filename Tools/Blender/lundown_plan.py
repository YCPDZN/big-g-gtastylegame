"""
The plan of Lundown: roads, districts, plots, buildings, props, traffic lanes and footpaths.

Pure Python (no Blender), so it can be imported by the geometry builder (lundown_city.py) and by the
map painter alike. Everything is seeded, so the same city comes out every time.

Coordinates are the ones Threadneedless Street was modelled in: x across the street, y towards the
river (+y is north, the Thames starts at y = 3.3), z up. Unity's coordinates are (-x, z, -y); see U().
"""
import math
import random

SEED = 1912
WORLD = (-720.0, -910.0, 720.0, 3.3)          # x0, y0, x1, y1
RIVER_Y = 3.3
WATER_Z = -2.2

# The road grid. Each line runs the whole width or height unless a gap is listed in GAPS.
XS = [-660, -520, -390, -260, -140, -46, 46, 140, 260, 390, 520, 660]
YS = [-14, -150, -290, -430, -570, -710, -850]
MAIN_X = {-520, 260}
MAIN_Y = {-14, -570}
GAPS = {
    ("y", -14): [(-46, 46)],                 # the quay in front of Threadneedless Street
    ("y", -430): [(-390, -140)],             # Hyde Parked
    ("x", -260): [(-570, -290)],
    ("x", 520): [(-290, -150)],              # one big financial block for the tallest tower
}
MAIN_W, MINOR_W = 17.0, 11.0
SIDEWALK_MAIN, SIDEWALK_MINOR = 4.5, 3.5
KERB = 0.15

# Threadneedless Street and the quay, which are modelled by hand. Ground is laid around them.
SET_RECTS = [
    (-16.4, -51.0, 16.4, -14.0), (-16.4, -118.0, 16.4, -45.0),     # terraces, split by the alleys
    (-6.8, -51.0, 6.8, -45.0),                                      # the street between the alleys
    (-10.0, -127.4, 10.0, -117.8),                                  # The Drunken Swan
    (-36.0, -24.0, 36.0, RIVER_Y + 4.0),                            # riverside houses, wharves, quay
]
SET_CELL = (-46, -150, 46, -14)

# Bay width and floor height of each facade texture (see Tools/Textures/city_textures.py).
FACADES = {
    "FacadeStock": (3.0, 3.4), "FacadeRed": (3.0, 3.4), "FacadeStucco": (3.0, 3.6),
    "FacadeGlass": (3.0, 3.8), "FacadeGlassBlue": (3.0, 3.8), "FacadeStone": (3.0, 3.6),
    "FacadeConcrete": (3.0, 2.9), "FacadeWarehouse": (4.0, 4.2),
}
SHOP_H = 4.0

DISTRICTS = [
    # name, rect, kind
    ("Hyde Parked", (-390, -430, -140, -290), "park"),
    ("Hyde Parked", (-390, -570, -260, -430), "park"),
    ("Hyde Parked", (-260, -570, -140, -430), "park"),
    ("Threadneedless", (-140, -290, 140, RIVER_Y), "oldtown"),
    ("The Square Smile", (260, -430, 720, RIVER_Y), "finance"),
    ("Monument Mile", (140, -290, 260, RIVER_Y), "midtown"),
    ("Wapping Mad", (-720, -430, -390, RIVER_Y), "docks"),
    ("Soho-Hum", (-390, -290, -140, RIVER_Y), "soho"),
    ("Soho-Hum", (-140, -570, 260, -290), "soho"),
    ("Elephant & Cabbage", (260, -910, 720, -430), "estate"),
    ("Shepherd's Pie", (-720, -910, -390, -430), "estate"),
    ("Brixtone", (-390, -910, 260, -570), "suburb"),
]


def U(x, y, z=0.0):
    """Modelling coordinates to Unity's."""
    return [round(-x, 3), round(z, 3), round(-y, 3)]


def district_at(x, y):
    for name, (x0, y0, x1, y1), kind in DISTRICTS:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return name, kind
    return "Lundown", "suburb"


# ----------------------------------------------------------------------------- roads

def gapped(axis, at, a, b):
    for g0, g1 in GAPS.get((axis, at), []):
        if a >= g0 - 1e-6 and b <= g1 + 1e-6:
            return True
    return False


class Road:
    def __init__(self, axis, at, a, b):
        self.axis, self.at, self.a, self.b = axis, at, a, b     # x-road: x = at, from y=a to y=b
        main = (at in MAIN_X) if axis == "x" else (at in MAIN_Y)
        self.main = main
        self.width = MAIN_W if main else MINOR_W
        self.lanes = 2 if main else 1
        self.sidewalk = SIDEWALK_MAIN if main else SIDEWALK_MINOR

    def point(self, t):
        return (self.at, t) if self.axis == "x" else (t, self.at)


def build_roads():
    roads = []
    for x in XS:
        for a, b in zip(YS[1:], YS[:-1]):           # YS descend
            if x in (-46, 46) and b > -14:
                continue
            if not gapped("x", x, a, b):
                roads.append(Road("x", x, a, b))
    for y in YS:
        for a, b in zip(XS[:-1], XS[1:]):
            if not gapped("y", y, a, b):
                roads.append(Road("y", y, a, b))
    return roads


ROADS = build_roads()


def road_width_at(axis, at):
    main = (at in MAIN_X) if axis == "x" else (at in MAIN_Y)
    return MAIN_W if main else MINOR_W


class Junction:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.arms = {}  # 'N','S','E','W' -> Road
        self.id = -1

    @property
    def hx(self):  # half size across x (width of the north-south road)
        r = self.arms.get("N") or self.arms.get("S")
        return (r.width / 2) if r else (road_width_at("x", self.x) / 2)

    @property
    def hy(self):
        r = self.arms.get("E") or self.arms.get("W")
        return (r.width / 2) if r else (road_width_at("y", self.y) / 2)

    @property
    def signal(self):
        return len(self.arms) == 4


def build_junctions():
    js = {}
    for r in ROADS:
        for t, arm in ((r.a, None), (r.b, None)):
            pass
    for r in ROADS:
        if r.axis == "x":
            lo, hi = (r.at, r.a), (r.at, r.b)
            js.setdefault(lo, Junction(*lo)).arms["N"] = r
            js.setdefault(hi, Junction(*hi)).arms["S"] = r
        else:
            lo, hi = (r.a, r.at), (r.b, r.at)
            js.setdefault(lo, Junction(*lo)).arms["E"] = r
            js.setdefault(hi, Junction(*hi)).arms["W"] = r
    out = sorted(js.values(), key=lambda j: (j.y, j.x))
    for i, j in enumerate(out):
        j.id = i
    return out


JUNCTIONS = build_junctions()
JMAP = {(j.x, j.y): j for j in JUNCTIONS}

# ----------------------------------------------------------------------------- blocks

def blocks():
    """Cells of the grid that are bounded by roads (or the river), as rectangles between kerbs."""
    out = []
    cols = list(zip(XS[:-1], XS[1:]))
    rows = list(zip(YS[1:], YS[:-1])) + [(YS[0], RIVER_Y)]
    for (x0, x1) in cols:
        for (y0, y1) in rows:
            if y1 == RIVER_Y:
                continue  # the strip between the riverside road and the river is the promenade
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            wl = road_width_at("x", x0) / 2
            wr = road_width_at("x", x1) / 2
            wb = road_width_at("y", y0) / 2
            wt = road_width_at("y", y1) / 2
            if (x0, x1) == (-46, 46) and y1 == -14:
                wt = 0.0
            out.append(dict(rect=(x0 + wl, y0 + wb, x1 - wr, y1 - wt), cell=(x0, y0, x1, y1)))
    return out


def merge_park(bs):
    """Hyde Parked spans three cells; give it one rectangle."""
    park, rest = [], []
    for b in bs:
        x0, y0, x1, y1 = b["cell"]
        if -390 <= x0 and x1 <= -140 and -570 <= y0 and y1 <= -290:
            park.append(b)
        else:
            rest.append(b)
    r = (min(b["rect"][0] for b in park), min(b["rect"][1] for b in park),
         max(b["rect"][2] for b in park), max(b["rect"][3] for b in park))
    return rest, dict(rect=r, cell=(-390, -570, -140, -290))


def merge_gaps(bs):
    """Cells either side of a gapped road become one block."""
    merged = True
    while merged:
        merged = False
        for i, a in enumerate(bs):
            for j, b in enumerate(bs):
                if i >= j:
                    continue
                ax0, ay0, ax1, ay1 = a["cell"]
                bx0, by0, bx1, by1 = b["cell"]
                if ay0 == by0 and ay1 == by1 and ax1 == bx0 and gapped("x", ax1, ay0, ay1):
                    pass
                elif ay0 == by0 and ay1 == by1 and bx1 == ax0 and gapped("x", bx1, ay0, ay1):
                    a, b = b, a
                elif ax0 == bx0 and ax1 == bx1 and ay1 == by0 and gapped("y", ay1, ax0, ax1):
                    pass
                elif ax0 == bx0 and ax1 == bx1 and by1 == ay0 and gapped("y", by1, ax0, ax1):
                    a, b = b, a
                else:
                    continue
                ra, rb = a["rect"], b["rect"]
                new = dict(rect=(min(ra[0], rb[0]), min(ra[1], rb[1]), max(ra[2], rb[2]), max(ra[3], rb[3])),
                           cell=(min(a["cell"][0], b["cell"][0]), min(a["cell"][1], b["cell"][1]),
                                 max(a["cell"][2], b["cell"][2]), max(a["cell"][3], b["cell"][3])))
                bs = [c for k, c in enumerate(bs) if k not in (i, j)] + [new]
                merged = True
                break
            if merged:
                break
    return bs


ALL_BLOCKS, PARK = merge_park(blocks())
ALL_BLOCKS = merge_gaps(ALL_BLOCKS)


def subtract(rect, holes):
    """Rectangle minus rectangles, as a list of rectangles."""
    out = [rect]
    for hx0, hy0, hx1, hy1 in holes:
        nxt = []
        for x0, y0, x1, y1 in out:
            if hx1 <= x0 or hx0 >= x1 or hy1 <= y0 or hy0 >= y1:
                nxt.append((x0, y0, x1, y1))
                continue
            if hy1 < y1: nxt.append((x0, hy1, x1, y1))
            if hy0 > y0: nxt.append((x0, y0, x1, hy0))
            cy0, cy1 = max(y0, hy0), min(y1, hy1)
            if hx0 > x0: nxt.append((x0, cy0, hx0, cy1))
            if hx1 < x1: nxt.append((hx1, cy0, x1, cy1))
        out = nxt
    return [r for r in out if r[2] - r[0] > 0.05 and r[3] - r[1] > 0.05]


# ----------------------------------------------------------------------------- buildings

class Building:
    """An axis-aligned building. front: which side faces the street ('N','S','E','W' or None)."""

    def __init__(self, x0, y0, x1, y1, floors, style, shop=False, roof="flat", front=None, kind="block", setbacks=()):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.floors, self.style, self.shop, self.roof, self.front, self.kind = floors, style, shop, roof, front, kind
        self.setbacks = setbacks   # [(inset metres, extra floors)] stacked above the base, for towers
        bay, fh = FACADES[style]
        self.height = (SHOP_H if shop else 0) + floors * fh
        top = self.height
        for inset, f in setbacks:
            top += f * fh
        self.top = top


def snap(v, step):
    return max(step, round(v / step) * step)


STYLE_BY_KIND = {
    "oldtown": [("FacadeStock", 5), ("FacadeRed", 3), ("FacadeStucco", 3), ("FacadeStone", 1)],
    "midtown": [("FacadeStone", 4), ("FacadeStucco", 2), ("FacadeGlass", 2), ("FacadeRed", 1)],
    "soho": [("FacadeStucco", 4), ("FacadeRed", 3), ("FacadeStock", 3), ("FacadeStone", 1)],
    "docks": [("FacadeWarehouse", 6), ("FacadeRed", 2), ("FacadeGlassBlue", 1)],
    "finance": [("FacadeGlass", 3), ("FacadeGlassBlue", 3), ("FacadeStone", 2)],
    "estate": [("FacadeConcrete", 3), ("FacadeRed", 2), ("FacadeStock", 2)],
    "suburb": [("FacadeStock", 4), ("FacadeRed", 4), ("FacadeStucco", 1)],
}


def pick(r, weighted):
    total = sum(w for _, w in weighted)
    k = r.random() * total
    for v, w in weighted:
        k -= w
        if k <= 0:
            return v
    return weighted[-1][0]


def frontage(r, b, kind, main_sides):
    """Buildings around the edge of a block, terraced, with a courtyard behind."""
    x0, y0, x1, y1 = b
    out = []
    w, h = x1 - x0, y1 - y0
    depth = {"oldtown": 15, "midtown": 18, "soho": 14, "docks": 24, "estate": 12, "suburb": 10}[kind]
    depth = min(depth, w / 2 - 1, h / 2 - 1)
    if depth < 6:
        return [Building(x0, y0, x1, y1, r.randint(3, 6), pick(r, STYLE_BY_KIND[kind]), shop=True)]
    floors_range = {"oldtown": (3, 6), "midtown": (5, 10), "soho": (3, 5), "docks": (3, 6), "estate": (3, 4), "suburb": (2, 3)}[kind]

    def run(side, a, b_, fixed0, fixed1):
        """Lots along one side; a..b_ is the span along the street."""
        t = a
        while t < b_ - 1:
            style = pick(r, STYLE_BY_KIND[kind])
            bay = FACADES[style][0]
            lot = snap(r.choice([2, 3, 3, 4, 5, 6]) * bay if kind != "suburb" else 2 * bay, bay)
            if kind == "docks":
                lot = snap(r.uniform(20, 44), bay)
            if b_ - (t + lot) < 2 * bay:
                lot = b_ - t
            e = min(b_, t + lot)
            floors = r.randint(*floors_range)
            shop = kind in ("oldtown", "soho", "midtown") and (side in main_sides or r.random() < 0.6)
            roof = "pitched" if kind in ("suburb",) or (kind in ("oldtown", "soho") and r.random() < 0.35) else "flat"
            if side in "NS":
                xa, xb = t, e
                ya, yb = (fixed1 - depth, fixed1) if side == "N" else (fixed0, fixed0 + depth)
            else:
                ya, yb = t, e
                xa, xb = (fixed1 - depth, fixed1) if side == "E" else (fixed0, fixed0 + depth)
            out.append(Building(xa, ya, xb, yb, floors, style, shop=shop, roof=roof, front=side, kind=kind))
            t = e

    run("N", x0, x1, y0, y1)
    run("S", x0, x1, y0, y1)
    run("W", y0 + depth, y1 - depth, x0, x1)
    run("E", y0 + depth, y1 - depth, x0, x1)
    return out


def towers(r, b, landmark=None):
    """The financial district: a stone podium edge, two or three towers, and plaza between."""
    x0, y0, x1, y1 = b
    out = []
    w, h = x1 - x0, y1 - y0
    n = 2 if min(w, h) < 110 else 3
    spots = []
    for i in range(n):
        for _ in range(30):
            fw, fd = r.uniform(26, 42), r.uniform(26, 42)
            cx, cy = r.uniform(x0 + fw / 2 + 6, x1 - fw / 2 - 6), r.uniform(y0 + fd / 2 + 6, y1 - fd / 2 - 6)
            box = (cx - fw / 2, cy - fd / 2, cx + fw / 2, cy + fd / 2)
            if all(box[2] + 10 < s[0] or box[0] - 10 > s[2] or box[3] + 10 < s[1] or box[1] - 10 > s[3] for s in spots):
                spots.append(box)
                break
    for k, box in enumerate(spots):
        style = r.choice(["FacadeGlass", "FacadeGlassBlue", "FacadeGlass", "FacadeStone"])
        floors = r.randint(12, 30) if k else r.randint(24, 44)
        setbacks = []
        if r.random() < 0.7:
            setbacks.append((r.uniform(2.5, 5), r.randint(4, 10)))
        if r.random() < 0.4:
            setbacks.append((r.uniform(3, 6), r.randint(2, 6)))
        out.append(Building(*box, floors, style, shop=False, roof="flat", kind="tower", setbacks=setbacks))
    return out


def estate(r, b):
    """Council estate: a slab or point block standing in grass, with low blocks along the street."""
    x0, y0, x1, y1 = b
    out = frontage(r, (x0, y0, x1, y1), "estate", ())
    out = [o for o in out if o.front in ("N", "S")]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    fw, fd = r.uniform(18, 22), r.uniform(18, 50)
    if r.random() < 0.5:
        fw, fd = fd, fw
    out.append(Building(cx - fw / 2, cy - fd / 2, cx + fw / 2, cy + fd / 2, r.randint(12, 22), "FacadeConcrete", kind="tower"))
    return out


def plan_buildings():
    r = random.Random(SEED)
    bs = []
    plazas = []     # paved open ground inside blocks (finance plazas, estates)
    greens = []     # grass inside blocks
    for blk in ALL_BLOCKS:
        cell = blk["cell"]
        if cell == SET_CELL:
            continue
        x0, y0, x1, y1 = blk["rect"]
        sw = SIDEWALK_MINOR
        inner = (x0 + sw, y0 + sw, x1 - sw, y1 - sw)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        name, kind = district_at(cx, cy)
        main_sides = ""
        if cell[3] in MAIN_Y: main_sides += "N"
        if cell[1] in MAIN_Y: main_sides += "S"
        if cell[0] in MAIN_X: main_sides += "W"
        if cell[2] in MAIN_X: main_sides += "E"
        if kind == "finance":
            if cell == (390, -290, 660, -150):
                bs.extend(landmarks(inner))
            else:
                bs.extend(towers(r, inner))
            plazas.append(inner)
        elif kind == "estate":
            bs.extend(estate(r, inner))
            greens.append(inner)
        else:
            if kind == "midtown" and r.random() < 0.5:
                bs.extend(towers(r, inner)[:1])
            bs.extend(frontage(r, inner, kind, main_sides))
            (greens if kind == "suburb" else plazas).append(inner)
    return bs, plazas, greens


def landmarks(b):
    """The Splinter: a glass shard 250 m tall. The Pickle: an egg-shaped tower. Placed in one big block."""
    x0, y0, x1, y1 = b
    out = []
    out.append(Building(x0 + 30, y0 + 25, x0 + 80, y0 + 75, 66, "FacadeGlass", kind="splinter"))
    out.append(Building(x1 - 80, y1 - 70, x1 - 30, y1 - 20, 42, "FacadeGlassBlue", kind="pickle"))
    out.append(Building(x1 - 70, y0 + 15, x1 - 20, y0 + 55, 14, "FacadeStone", kind="tower", setbacks=[(4, 6)]))
    return out


BUILDINGS, PLAZAS, GREENS = plan_buildings()

# ----------------------------------------------------------------------------- props

def plan_props():
    r = random.Random(SEED + 1)
    props = []     # (kind, x, y, z, yaw degrees in modelling space)

    def blocked(x, y, margin=9.0):
        for j in JUNCTIONS:
            if abs(x - j.x) < j.hx + margin and abs(y - j.y) < j.hy + margin:
                return True
        return False

    for road in ROADS:
        span = road.b - road.a
        n = int(span // 26)
        side = 1
        for i in range(1, n):
            t = road.a + span * i / n
            off = road.width / 2 + 0.7
            for s in (-1, 1):
                if s != side and not road.main:
                    continue
                x, y = road.point(t)
                # the head reaches out over the road (+x in the lamp's own frame)
                if road.axis == "x":
                    px, py, yaw = x + s * off, y, (0 if s < 0 else 180)
                else:
                    px, py, yaw = x, y + s * off, (90 if s < 0 else -90)
                if blocked(px, py) or in_set(px, py, 2) or px < WORLD[0] or px > WORLD[2]:
                    continue
                props.append(("StreetLamp", px, py, KERB, yaw))
            side = -side
        # plane trees along main roads
        if road.main or road.at in (-150, -290, 140):
            n = int(span // 15)
            for i in range(1, n):
                t = road.a + span * (i + 0.5) / n
                for s in (-1, 1):
                    off = road.width / 2 + 1.9
                    x, y = road.point(t)
                    px, py = (x + s * off, y) if road.axis == "x" else (x, y + s * off)
                    if blocked(px, py, 12) or in_set(px, py, 3) or py > RIVER_Y - 1:
                        continue
                    if any(abs(px - p[1]) < 4 and abs(py - p[2]) < 4 for p in props[-8:]):
                        continue
                    props.append((r.choice(["TreeA", "TreeB", "TreeC"]), px, py, KERB, r.uniform(0, 360)))
    # traffic signals: one pole on the near-left corner of each arm
    for j in JUNCTIONS:
        if not j.signal:
            continue
        # Unity mirrors x, so traffic that keeps left in the game keeps right in these coordinates: each pole
        # stands on the kerb to the right of the arriving traffic and faces it.
        for arm, (dx, dy, yaw) in {"N": (-1, 1, 90), "S": (1, -1, -90), "E": (1, 1, 0), "W": (-1, -1, 180)}.items():
            props.append(("TrafficSignal", j.x + dx * (j.hx + 0.8), j.y + dy * (j.hy + 0.8), KERB, yaw))
    # riverside: railings, lamps and benches along the promenade
    for x in frange(WORLD[0] + 4, WORLD[2] - 4, 4.0):
        if abs(x) < 40:
            continue
        props.append(("Railing", x, RIVER_Y - 0.3, KERB, 0))
        if int(x) % 24 == 0:
            props.append(("RiverLamp", x, RIVER_Y - 0.9, KERB, 0))
        if int(x) % 36 == 12:
            props.append(("Bench", x, RIVER_Y - 2.6, KERB, 180))
        if int(x) % 20 == 0 and abs(x) > 50:
            props.append((r.choice(["TreeA", "TreeB"]), x + 3, -2.5, KERB, r.uniform(0, 360)))
    # the park: trees in clumps, avenues of lamps and benches along the paths, a lake
    px0, py0, px1, py1 = PARK["rect"]
    for _ in range(260):
        x, y = r.uniform(px0 + 6, px1 - 6), r.uniform(py0 + 6, py1 - 6)
        if in_lake(x, y, 6) or near_path(x, y, 4):
            continue
        props.append((r.choice(["TreeA", "TreeB", "TreeC", "TreeC"]), x, y, 0.0, r.uniform(0, 360)))
    for path in PARK_PATHS:
        (ax, ay), (bx, by) = path
        L = math.hypot(bx - ax, by - ay)
        for t in frange(10, L - 10, 30):
            u = t / L
            x, y = ax + (bx - ax) * u, ay + (by - ay) * u
            nx, ny = -(by - ay) / L, (bx - ax) / L
            yaw = math.degrees(math.atan2(by - ay, bx - ax))
            props.append(("StreetLamp", x + nx * 3.2, y + ny * 3.2, 0.0, math.degrees(math.atan2(-ny, -nx))))
            props.append(("Bench", x - nx * 3.0 + (bx - ax) / L * 6, y - ny * 3.0 + (by - ay) / L * 6, 0.0, yaw + 90))
    # courtyards and estates get a few trees, plazas some benches
    for g in GREENS:
        x0, y0, x1, y1 = g
        for _ in range(int((x1 - x0) * (y1 - y0) / 900)):
            x, y = r.uniform(x0 + 3, x1 - 3), r.uniform(y0 + 3, y1 - 3)
            if not inside_building(x, y, 3):
                props.append((r.choice(["TreeA", "TreeB", "TreeC"]), x, y, KERB, r.uniform(0, 360)))
    for g in PLAZAS:
        x0, y0, x1, y1 = g
        for _ in range(int((x1 - x0) * (y1 - y0) / 2500)):
            x, y = r.uniform(x0 + 3, x1 - 3), r.uniform(y0 + 3, y1 - 3)
            if not inside_building(x, y, 4):
                props.append((r.choice(["TreeA", "TreeB", "Bench"]), x, y, KERB, r.choice([0, 90, 180, 270])))
    # bins and bollards near corners
    for j in JUNCTIONS:
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            x, y = j.x + dx * (j.hx + 2.2), j.y + dy * (j.hy + 2.2)
            if r.random() < 0.5 and not in_set(x, y, 1) and y < RIVER_Y - 1 and not inside_building(x, y, 1):
                props.append(("Bin", x, y, KERB, r.uniform(0, 360)))
    return props


def frange(a, b, step):
    v = a
    while v <= b:
        yield v
        v += step


def in_set(x, y, margin=0.0):
    x0, y0, x1, y1 = SET_CELL
    inner = (x0 + 5.5, y0 + 5.5, x1 - 5.5, y1)
    for rx0, ry0, rx1, ry1 in SET_RECTS:
        if rx0 - margin <= x <= rx1 + margin and ry0 - margin <= y <= ry1 + margin:
            return True
    return False


def inside_building(x, y, margin=0.0):
    for b in BUILDINGS:
        if b.x0 - margin <= x <= b.x1 + margin and b.y0 - margin <= y <= b.y1 + margin:
            return True
    return False


LAKE = (-300.0, -470.0, 46.0, 30.0)   # centre x, centre y, radius x, radius y (an ellipse)


def in_lake(x, y, margin=0.0):
    cx, cy, rx, ry = LAKE
    return ((x - cx) / (rx + margin)) ** 2 + ((y - cy) / (ry + margin)) ** 2 < 1


def park_paths():
    x0, y0, x1, y1 = PARK["rect"]
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    return [((x0, y0), (x1, y1)), ((x0, y1), (x1, y0)), ((x0, c[1] + 40), (x1, c[1] + 40)), ((c[0] - 10, y0), (c[0] - 10, y1))]


PARK_PATHS = park_paths()


def near_path(x, y, margin):
    for (ax, ay), (bx, by) in PARK_PATHS:
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        if math.hypot(x - (ax + dx * t), y - (ay + dy * t)) < margin:
            return True
    return False


def terrain_height(x, y):
    """Ground height outside the streets: wooded hills all round, the river bed, the far bank."""
    def lumps(x, y):
        return (math.sin(x * 0.0061 + 1.3) * math.cos(y * 0.0053 - 0.4) + 0.6 * math.sin(x * 0.013 - y * 0.011 + 2.1)
                + 0.3 * math.cos(x * 0.031 + y * 0.027)) / 1.9 * 0.5 + 0.5

    def rise(d, span):
        t = max(0.0, min(1.0, d / span))
        return t * t * (3 - 2 * t)

    if RIVER_Y < y < 228:
        return -7.0
    if y >= 228:
        if -340 <= x <= 380 and y <= 560:
            return 0.0
        d = max(y - 560 if -340 <= x <= 380 else y - 232, 0.0)
        return rise(d, 600) * (50 + 70 * lumps(x, y))
    d = max(WORLD[0] - x, x - WORLD[2], WORLD[1] - y, 0.0)
    if d <= 0:
        return -0.05
    return rise(d, 380) * (45 + 75 * lumps(x, y)) - 0.05


def hill_trees(r):
    out = []
    tries = 0
    while len(out) < 900 and tries < 20000:
        tries += 1
        x, y = r.uniform(-1300, 1300), r.uniform(-1450, 1100)
        if RIVER_Y - 4 < y < 240:
            continue
        if y < RIVER_Y:
            d = max(WORLD[0] - x, x - WORLD[2], WORLD[1] - y, 0.0)
            if d < 25 or d > 420:
                continue
        elif -340 <= x <= 380 and y < 600:
            continue
        h = terrain_height(x, y)
        if h < 0.5:
            continue
        out.append((r.choice(["TreeA", "TreeB", "TreeC"]), round(x, 1), round(y, 1), round(h - 0.3, 2), r.uniform(0, 360)))
    return out


PROPS = plan_props() + hill_trees(random.Random(SEED + 9))

# ----------------------------------------------------------------------------- traffic and people

def lane_offsets(road):
    return [1.75 + 3.5 * k for k in range(road.lanes)]


def unity_left(dx, dz):
    return (-dz, dx)


def plan_lanes():
    """Directed lanes in Unity space. Traffic keeps left. Returns (lanes, signals)."""
    lanes = []

    def add(points, speed, junction=-1, signal=-1, axis=-1, kind="road"):
        lanes.append(dict(p=points, n=[], s=speed, j=junction, sig=signal, ax=axis, k=kind))
        return len(lanes) - 1

    ends = {}     # (junction id, arm, lane index, 'in'/'out') -> lane id
    for road in ROADS:
        if road.axis == "x":
            ja, jb = JMAP[(road.at, road.a)], JMAP[(road.at, road.b)]
            pa = (road.at, road.a + ja.hy)
            pb = (road.at, road.b - jb.hy)
            arm_a, arm_b = "N", "S"
        else:
            ja, jb = JMAP[(road.a, road.at)], JMAP[(road.b, road.at)]
            pa = (road.a + ja.hx, road.at)
            pb = (road.b - jb.hx, road.at)
            arm_a, arm_b = "E", "W"
        ua, ub = U(*pa), U(*pb)
        dx, dz = ub[0] - ua[0], ub[2] - ua[2]
        L = math.hypot(dx, dz)
        dx, dz = dx / L, dz / L
        speed = 15.0 if road.main else 11.0
        for k, off in enumerate(lane_offsets(road)):
            for direction in (1, -1):
                ddx, ddz = dx * direction, dz * direction
                lx, lz = unity_left(ddx, ddz)
                s, e = (ua, ub) if direction > 0 else (ub, ua)
                pts = []
                steps = max(2, int(L // 20))
                for i in range(steps + 1):
                    t = i / steps
                    pts.append([round(s[0] + (e[0] - s[0]) * t + lx * off, 2), 0.0, round(s[2] + (e[2] - s[2]) * t + lz * off, 2)])
                end_j = jb if direction > 0 else ja
                start_j = ja if direction > 0 else jb
                arm_end = arm_b if direction > 0 else arm_a       # the arm of end_j we arrive by
                arm_start = arm_a if direction > 0 else arm_b
                axis = 0 if road.axis == "x" else 1
                lid = add(pts, speed, junction=end_j.id, signal=end_j.id if end_j.signal else -1, axis=axis)
                ends[(end_j.id, arm_end, k, "in")] = lid
                ends[(start_j.id, arm_start, k, "out")] = lid
    # connectors through each junction
    # Modelling x is mirrored in Unity, which swaps left and right: so turns are told apart with a cross
    # product of the Unity-space directions rather than by compass arm.
    for j in JUNCTIONS:
        for a_in in j.arms:
            for a_out in j.arms:
                if a_out == a_in:
                    continue
                rin, rout = j.arms[a_in], j.arms[a_out]
                for k in range(rin.lanes):
                    lin = ends.get((j.id, a_in, k, "in"))
                    if lin is None:
                        continue
                    p0 = lanes[lin]["p"][-1]
                    d0 = sub(lanes[lin]["p"][-1], lanes[lin]["p"][-2])
                    candidates = [ends.get((j.id, a_out, m, "out")) for m in range(rout.lanes)]
                    candidates = [c for c in candidates if c is not None]
                    if not candidates:
                        continue
                    d1 = sub(lanes[candidates[0]]["p"][1], lanes[candidates[0]]["p"][0])
                    cross = d0[0] * d1[2] - d0[2] * d1[0]
                    straight = abs(cross) < 0.3
                    # Unity: y up, cross < 0 means turning right (clockwise seen from above)
                    if straight:
                        target = candidates[min(k, len(candidates) - 1)]
                    elif cross > 0:      # left turn: from the outer (left) lane into the outer lane
                        if k != rin.lanes - 1:
                            continue
                        target = candidates[-1]
                    else:                # right turn: from the inner lane into the inner lane
                        if k != 0:
                            continue
                        target = candidates[0]
                    p1 = lanes[target]["p"][0]
                    pts = bezier(p0, d0, p1, d1)
                    cid = add(pts, 8.0 if not straight else 12.0, junction=j.id, kind="turn")
                    lanes[lin]["n"].append(cid)
                    lanes[cid]["n"].append(target)
    # dead ends: turn round
    for lane in lanes:
        if not lane["n"] and lane["k"] == "road":
            best = None
            for i, other in enumerate(lanes):
                if other["k"] == "road" and dist(other["p"][0], lane["p"][-1]) < 9 and other is not lane:
                    best = i
            if best is not None:
                lane["n"].append(best)
    return lanes


def sub(a, b):
    l = math.hypot(a[0] - b[0], a[2] - b[2]) or 1
    return [(a[0] - b[0]) / l, 0.0, (a[2] - b[2]) / l]


def dist(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2])


def bezier(p0, d0, p1, d1, n=7):
    L = dist(p0, p1) * 0.5
    c0 = [p0[0] + d0[0] * L, 0, p0[2] + d0[2] * L]
    c1 = [p1[0] - d1[0] * L, 0, p1[2] - d1[2] * L]
    pts = []
    for i in range(n + 1):
        t = i / n
        a = (1 - t) ** 3
        b = 3 * (1 - t) ** 2 * t
        c = 3 * (1 - t) * t * t
        d = t ** 3
        pts.append([round(a * p0[i2] + b * c0[i2] + c * c1[i2] + d * p1[i2], 2) if i2 != 1 else 0.0 for i2 in range(3)])
    return pts


LANES = plan_lanes()


def plan_walks():
    """Pavement loops around every block, joined across the road at each junction corner."""
    nodes, edges = [], set()
    index = {}

    def node(x, y):
        key = (round(x, 1), round(y, 1))
        if key not in index:
            index[key] = len(nodes)
            nodes.append(U(x, y, KERB))
        return index[key]

    corners_at = []
    for blk in ALL_BLOCKS + [PARK]:
        if blk["cell"] == SET_CELL:
            continue
        x0, y0, x1, y1 = blk["rect"]
        m = 1.8
        pts = [(x0 + m, y0 + m), (x1 - m, y0 + m), (x1 - m, y1 - m), (x0 + m, y1 - m)]
        ids = []
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            L = math.hypot(bx - ax, by - ay)
            n = max(1, int(L // 30))
            for i in range(n):
                ids.append(node(ax + (bx - ax) * i / n, ay + (by - ay) * i / n))
        for a, b in zip(ids, ids[1:] + ids[:1]):
            edges.add((min(a, b), max(a, b)))
        corners_at.extend((p, node(*p)) for p in pts)
    # zebra crossings: link corners facing each other across a road
    for (pa, ia) in corners_at:
        for (pb, ib) in corners_at:
            if ia >= ib:
                continue
            dx, dy = abs(pa[0] - pb[0]), abs(pa[1] - pb[1])
            if (dx < 0.5 and dy < MAIN_W + 6) or (dy < 0.5 and dx < MAIN_W + 6):
                edges.add((ia, ib))
    # the street itself and its alleys, so people wander into Threadneedless Street
    street = [node(-5.2, y) for y in (-20, -48, -80, -112)] + [node(5.2, y) for y in (-20, -48, -80, -112)]
    for a, b in ((0, 1), (1, 2), (2, 3), (4, 5), (5, 6), (6, 7), (1, 5)):
        edges.add((min(street[a], street[b]), max(street[a], street[b])))
    for s, side in ((street[1], -1), (street[5], 1)):
        mid = node(side * 20, -48)
        out = node(side * 38.5, -48)
        edges.add((min(s, mid), max(s, mid)))
        edges.add((min(mid, out), max(mid, out)))
        down = node(side * 38.5, -138)
        edges.add((min(out, down), max(out, down)))
    return nodes, sorted(edges)


WALK_NODES, WALK_EDGES = plan_walks()


def plan_parking():
    r = random.Random(SEED + 2)
    spots = []
    for lane in LANES:
        if lane["k"] != "road" or lane["s"] > 12:
            continue
        a, b = lane["p"][0], lane["p"][-1]
        L = dist(a, b)
        if L < 40:
            continue
        d = sub(b, a)
        lx, lz = unity_left(d[0], d[2])
        t = 14.0
        while t < L - 14:
            if r.random() < 0.28:
                x = a[0] + d[0] * t + lx * 2.6
                z = a[2] + d[2] * t + lz * 2.6
                yaw = math.degrees(math.atan2(d[0], d[2]))
                spots.append([round(x, 2), round(KERB * 0, 2), round(z, 2), round(yaw, 1)])
            t += 7.0
    return spots


PARKING = plan_parking()


# ----------------------------------------------------------------------------- output

MAP_BOUNDS = (-760.0, -60.0, 760.0, 950.0)   # Unity x0, z0, x1, z1
MAP_SCALE = 2.0                               # pixels per metre


def write_json(path):
    import json
    data = dict(
        bounds=[-WORLD[2], -WORLD[3], -WORLD[0], -WORLD[1]],   # Unity x0, z0, x1, z1
        map=dict(bounds=list(MAP_BOUNDS), scale=MAP_SCALE),
        districts=[dict(name=n, rect=[-x1, -y1, -x0, -y0]) for n, (x0, y0, x1, y1), k in DISTRICTS],
        lanes=[dict(p=[v for pt in l["p"] for v in pt], n=l["n"], s=l["s"], j=l["j"], sig=l["sig"], ax=l["ax"],
                    turn=l["k"] == "turn") for l in LANES],
        junctions=[dict(p=U(j.x, j.y), sig=j.signal, h=[j.hx, j.hy]) for j in JUNCTIONS],
        walkNodes=[v for n in WALK_NODES for v in n],
        walkEdges=[v for e in WALK_EDGES for v in e],
        parking=[v for p in PARKING for v in p],
        props=[dict(t=k, p=U(x, y, z), r=round(-yaw, 1)) for k, x, y, z, yaw in PROPS],
    )
    with open(path, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print("wrote", path)


def paint_map(path):
    """The radar and pause-map image, drawn top down in Unity space (+x right, +z up)."""
    from PIL import Image, ImageDraw, ImageFilter
    x0, z0, x1, z1 = MAP_BOUNDS
    W, H = int((x1 - x0) * MAP_SCALE), int((z1 - z0) * MAP_SCALE)

    def px(x, y):  # modelling coordinates -> pixel
        u = U(x, y)
        return ((u[0] - x0) * MAP_SCALE, (z1 - u[2]) * MAP_SCALE)

    def rect(d, r, fill):
        (ax, ay), (bx, by) = px(r[0], r[1]), px(r[2], r[3])
        d.rectangle([min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)], fill=fill)

    img = Image.new("RGB", (W, H), (24, 30, 36))
    d = ImageDraw.Draw(img)
    rect(d, (-2000, RIVER_Y, 2000, 2000), (34, 74, 104))                       # river
    rect(d, (WORLD[0] - 40, WORLD[1] - 40, WORLD[2] + 40, RIVER_Y), (52, 60, 58))  # hills edge
    rect(d, WORLD, (44, 50, 58))
    for blk in ALL_BLOCKS:
        rect(d, blk["rect"], (70, 76, 84))
    rect(d, PARK["rect"], (58, 98, 56))
    cx, cy, rx, ry = LAKE
    (ax, ay), (bx, by) = px(cx - rx, cy - ry), px(cx + rx, cy + ry)
    d.ellipse([min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)], fill=(34, 74, 104))
    for g in GREENS:
        rect(d, g, (60, 84, 60))
    for b in BUILDINGS:
        rect(d, (b.x0, b.y0, b.x1, b.y1), (104, 110, 120) if b.top < 60 else (128, 136, 148))
    for r_ in SET_RECTS[:4]:
        rect(d, r_, (104, 110, 120))
    rect(d, (-6.8, -118, 6.8, -14), (150, 150, 150))
    rect(d, (-26, -14, 26, RIVER_Y), (92, 96, 100))
    for road in ROADS:
        w = road.width / 2
        if road.axis == "x":
            rect(d, (road.at - w, road.a, road.at + w, road.b), (210, 210, 214) if road.main else (150, 154, 160))
        else:
            rect(d, (road.a, road.at - w, road.b, road.at + w), (210, 210, 214) if road.main else (150, 154, 160))
    for j in JUNCTIONS:
        r_ = (j.x - j.hx, j.y - j.hy, j.x + j.hx, j.y + j.hy)
        main = any(a.main for a in j.arms.values())
        rect(d, r_, (210, 210, 214) if main else (150, 154, 160))
    rect(d, (-3.6, -118, 3.6, -14), (150, 154, 160))
    for (ax_, ay_), (bx_, by_) in PARK_PATHS:
        d.line([px(ax_, ay_), px(bx_, by_)], fill=(160, 150, 120), width=int(4 * MAP_SCALE))
    img = img.filter(ImageFilter.SMOOTH)
    img.save(path, optimize=True)
    print("wrote", path, img.size)


if __name__ == "__main__":
    import os
    import sys
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    os.makedirs(os.path.join(root, "Assets/_BigG/Environment/City"), exist_ok=True)
    write_json(os.path.join(root, "Assets/_BigG/Environment/City/Lundown.json"))
    paint_map(os.path.join(root, "Assets/_BigG/UI/Map.png"))
