"""
Fetches the map of London and boils it down to london_data.json.gz, which is all the other scripts need.

    python Tools/London/london_data.py [release]          (needs pyarrow, requests, shapely, numpy)

The data is OpenStreetMap's, read from the Overture Maps Foundation's public release, which sorts it by place so that London can be
picked out in seconds rather than downloading the planet. Only buildings, streets, water, parks and street furniture that come from
OpenStreetMap are kept. You only need to run this to bring the map up to date.
"""
import collections
import concurrent.futures as futures
import gzip
import io
import json
import os
import re
import sys
import time

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
import shapely
from shapely.geometry import LineString, MultiLineString, Polygon, box
from shapely.ops import linemerge, substring, unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import london_area as A  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BUCKET = "https://overturemaps-us-west-2.s3.amazonaws.com/"
RELEASE = sys.argv[1] if len(sys.argv) > 1 else "2026-12-16.0"

# ----------------------------------------------------------------------------- reading a corner of a very big table

WEB = requests.Session()
WEB.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=48))


def get(url, **more):
    for attempt in range(5):
        try:
            r = WEB.get(url, timeout=60, **more)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(1 + attempt)


class Remote(io.RawIOBase):
    """A file on the web that is only fetched where it is read."""

    def __init__(self, key, size):
        self.url, self.size, self.at = BUCKET + key, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, to, whence=0):
        self.at = (0, self.at, self.size)[whence] + to
        return self.at

    def read(self, n=-1):
        n = self.size - self.at if n < 0 else n
        if n == 0:
            return b""
        data = get(self.url, headers={"Range": f"bytes={self.at}-{self.at + n - 1}"}).content
        self.at += len(data)
        return data


def table(theme, kind, bounds):
    """The rows of one Overture table that touch the bounds (west, south, east, north), as a list of dictionaries in metres."""
    prefix, files, more = f"release/{RELEASE}/theme={theme}/type={kind}/", [], {}
    while True:
        page = get(BUCKET, params={"list-type": "2", "prefix": prefix, **more}).text
        files += [(k, int(s)) for k, s in re.findall(r"<Key>([^<]+\.parquet)</Key>.*?<Size>(\d+)</Size>", page)]
        token = re.search(r"<NextContinuationToken>([^<]+)", page)
        if not token:
            break
        more = {"continuation-token": token.group(1)}
    if not files:
        sys.exit(f"Overture has no release {RELEASE}: it keeps only the latest. See https://docs.overturemaps.org/release/latest/")
    w, s, e, n = bounds

    def groups(f):
        md = pq.ParquetFile(Remote(*f)).metadata
        col = {md.schema.column(i).path: i for i in range(md.num_columns)}
        out = []
        for g in range(md.num_row_groups):
            st = lambda k: md.row_group(g).column(col["bbox." + k]).statistics
            if st("xmin").min <= e and st("xmax").max >= w and st("ymin").min <= n and st("ymax").max >= s:
                out.append((f, g))
        return out

    def rows(fg):
        t = pq.ParquetFile(Remote(*fg[0])).read_row_group(fg[1])
        b = t["bbox"].combine_chunks()
        f = lambda k: pc.struct_field(b, k)
        return t.filter(pc.and_(pc.and_(pc.less_equal(f("xmin"), e), pc.greater_equal(f("xmax"), w)), pc.and_(pc.less_equal(f("ymin"), n), pc.greater_equal(f("ymax"), s))))

    with futures.ThreadPoolExecutor(32) as pool:
        hits = [h for hs in pool.map(groups, files) for h in hs]
    with futures.ThreadPoolExecutor(8) as pool:
        t = pa.concat_tables(list(pool.map(rows, hits)), promote_options="permissive")
    keep = [c for c in t.column_names if c not in ("bbox", "geometry", "version")]
    geo = shapely.transform(shapely.from_wkb(t["geometry"].to_numpy(zero_copy_only=False)), lambda c: np.c_[(c[:, 0] - A.LON) * A.KX, (c[:, 1] - A.LAT) * A.KY])
    out = t.select(keep).to_pylist()
    for row, g in zip(out, geo):
        row["g"] = g
        row["n"] = (row.pop("names") or {}).get("primary")
    osm = [r for r in out if r["sources"][0]["dataset"] == "OpenStreetMap"]
    print(f"{kind}: {len(osm)} from OpenStreetMap, {len(out) - len(osm)} others left out", flush=True)
    return osm


# ----------------------------------------------------------------------------- boiling it down

R1 = lambda v: round(float(v), 1)
flat = lambda c: [R1(v) for p in c for v in p[:2]]


def polygons(g, least=1.0):
    if g is None or g.is_empty:
        return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area >= least]


def rings(p):
    return [flat(p.exterior.coords[:-1])] + [flat(i.coords[:-1]) for i in p.interiors if Polygon(i).area > 2]


def merged(gs, clip, tolerance, least):
    g = unary_union([x if x.is_valid else x.buffer(0) for x in gs]).intersection(clip).simplify(tolerance)
    return [rings(p) for p in polygons(g if g.is_valid else g.buffer(0), least)]


def spans(rules, test):
    """The stretches (0 to 1 along a street) a rule covers."""
    return [tuple(r.get("between") or (0.0, 1.0)) for r in rules or [] if test(r)]


CARS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service", "unknown"}
FEET = {"footway", "pedestrian", "path", "steps"}


def streets(rows):
    """Streets, cut where they meet, without the tunnels. Each has the two connectors it runs between."""
    roads, paths, rails, walks = [], [], [], []
    for r in rows:
        g, kind = r["g"], r["class"]
        if g.geom_type != "LineString" or g.length < 1:
            continue
        flags = r["road_flags"] or r["rail_flags"] or []
        hidden = spans(flags, lambda f: {"is_tunnel", "is_indoor", "is_abandoned", "is_under_construction", "is_disused"} & set(f["values"] or []))
        hidden += spans(r["level_rules"], lambda f: (f["value"] or 0) < 0)
        if r["subtype"] == "rail":
            if kind in ("standard_gauge", "light_rail"):
                high = spans(r["level_rules"], lambda f: (f["value"] or 0) > 0) + spans(flags, lambda f: "is_bridge" in (f["values"] or []))
                for a, b in open_parts(hidden):
                    for c, d, up in split_at(a, b, high):
                        rails.append(dict(c=flat(substring(g, c, d, normalized=True).simplify(0.3).coords), up=int(up)))
            continue
        if kind in FEET:
            if r["subclass"] in ("sidewalk", "cycle_crossing") or hidden:
                continue
            up = any((f["value"] or 0) > 0 for f in r["level_rules"] or [])
            (walks if r["subclass"] == "crosswalk" else paths).append(dict(dict(c=flat(g.simplify(0.4).coords), up=int(up), k=kind), **({"n": r["n"]} if r["n"] and kind in ("pedestrian", "living_street") else {})))
            continue
        if kind not in CARS or r["subclass"] in ("driveway", "parking_aisle"):
            continue
        back = forth = shut = False
        for a in r["access_restrictions"] or []:
            when = a["when"] or {}
            who = when.get("mode")
            if a["access_type"] != "denied" or when.get("vehicle") or when.get("during") or (a.get("between") and a["between"][1] - a["between"][0] < 0.5):
                continue
            if who and not {"motor_vehicle", "vehicle", "car"} & set(who):
                continue
            if when.get("heading") == "backward":
                back = True
            elif when.get("heading") == "forward":
                forth = True
            elif not when.get("using") and not when.get("recognized"):
                shut = True
        cuts = sorted({c["at"]: c["connector_id"] for c in r["connectors"]}.items())
        width = [w["value"] for w in r["width_rules"] or [] if not w.get("between")]
        for (a, na), (b, nb) in zip(cuts, cuts[1:]):
            if any(x < (a + b) / 2 < y for x, y in hidden):
                continue
            c = list(substring(g, a, b, normalized=True).simplify(0.25).coords)
            if len(c) < 2 or LineString(c).length < 0.5:
                continue
            if forth and not back:
                c, na, nb = c[::-1], nb, na
            roads.append(dict(a=na, b=nb, c=c, n=r["n"], k=kind, ow=int(back != forth), shut=int(shut), w=width[0] if width else None))
    return roads, paths, rails, walks


def open_parts(hidden):
    at, out = 0.0, []
    for a, b in sorted(hidden):
        if a > at + 1e-4:
            out.append((at, a))
        at = max(at, b)
    if at < 1 - 1e-4:
        out.append((at, 1.0))
    return out


def split_at(a, b, high):
    cuts = sorted({a, b} | {v for s in high for v in s if a < v < b})
    return [(c, d, any(x <= (c + d) / 2 <= y for x, y in high)) for c, d in zip(cuts, cuts[1:]) if d - c > 1e-5]


def joined(roads):
    """Runs a street on through the points where only a footpath or a driveway meets it."""
    at = collections.defaultdict(list)
    for i, r in enumerate(roads):
        at[r["a"]].append(i)
        at[r["b"]].append(i)
    same = lambda p, q: all(p[k] == q[k] for k in ("n", "k", "ow", "shut", "w"))
    dead = set()
    for node, ends in list(at.items()):
        ends = [i for i in ends if i not in dead]
        if len(ends) != 2 or ends[0] == ends[1]:
            continue
        p, q = roads[ends[0]], roads[ends[1]]
        if not same(p, q):
            continue
        if p["b"] != node and p["a"] == node and q["b"] == node:
            p, q = q, p
            ends = ends[::-1]
        if p["b"] != node:
            if p["ow"]:
                continue
            p.update(a=p["b"], b=p["a"], c=p["c"][::-1])
        if q["a"] != node:
            if q["ow"]:
                continue
            q.update(a=q["b"], b=q["a"], c=q["c"][::-1])
        if p["b"] != node or q["a"] != node or p["a"] == q["b"]:
            continue
        p["c"] = p["c"] + q["c"][1:]
        p["b"] = q["b"]
        dead.add(ends[1])
        at[q["b"]] = [ends[0] if i == ends[1] else i for i in at[q["b"]]]
    return [r for i, r in enumerate(roads) if i not in dead]


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def buildings(rows, parts):
    """Outlines with what is known of their height, roof and material. A building mapped in 3D is given as its parts."""
    inside, near, far = A.NEW.buffer(5), A.PLAY.buffer(A.SKYLINE), A.PLAY.buffer(A.TOWERS)
    shapely.prepare(inside)
    shapely.prepare(near)
    shapely.prepare(far)
    of = collections.defaultdict(list)
    for p in parts:
        of[p["building_id"]].append(p)
    town, skyline = [], []

    def height(r):
        if number(r["height"]):
            return round(r["height"], 1), 1
        if r["num_floors"]:
            return round(r["num_floors"] * 3.35 + 1.0, 1), 1
        return None, 0

    def entry(r, p, whole=None):
        h, sure = height(r)
        e = dict(p=rings(p))
        if h:
            e["h"] = h
        if r.get("min_height"):
            e["b"] = R1(r["min_height"])
        elif r.get("min_floor"):
            e["b"] = R1(r["min_floor"] * 3.35)
        for key, src in (("n", "n"), ("k", "class"), ("m", "facade_material"), ("c", "facade_color"), ("rs", "roof_shape"), ("rc", "roof_color")):
            if r.get(src):
                e[key] = r[src]
        for key, src in (("rh", "roof_height"), ("rd", "roof_direction")):
            if r.get(src) is not None:
                e[key] = R1(r[src])
        if r.get("roof_orientation") == "across":
            e["ra"] = 1
        if whole is not None:
            e["of"] = whole
        return e

    count = 0
    for r in rows:
        if r["is_underground"] or r["g"].is_empty or r["class"] in ("bridge_structure", "houseboat"):
            continue
        c = r["g"].centroid
        if not far.contains(c):
            continue
        own = [q for q in of[r["id"]] if not q["is_underground"] and q["g"].geom_type.endswith("Polygon")]
        shapes = polygons(r["g"].simplify(0.12), 4.0)
        if inside.intersects(r["g"]) and A.NEW.buffer(1).contains(c):
            covered = unary_union([q["g"].buffer(0.05) for q in own if (q["min_height"] or 0) < 3]).intersection(r["g"]).area / max(r["g"].area, 1) if own else 0
            count += 1
            if covered < 0.75:                                      # the outline still has something to show
                town += [entry(r, p, count if own else None) for p in shapes]
            for q in own:
                q = dict(q, facade_material=q["facade_material"] or r["facade_material"], facade_color=q["facade_color"] or r["facade_color"])
                q["class"] = r["class"]
                q["n"] = r["n"]
                if not number(q["height"]) and not q["num_floors"]:
                    q["height"] = r["height"]
                    q["num_floors"] = r["num_floors"]
                town += [entry(q, p, count) for p in polygons(q["g"].simplify(0.12), 0.3)]
        elif not A.REGION.contains(c):
            h, _ = height(r)
            if near.contains(c) or (h and h > 40):
                for q in own if any((q["height"] or 0) > 45 for q in own) else [r]:
                    skyline += [entry(dict(q, **{"class": r["class"]}), p) for p in polygons(q["g"].simplify(0.8), 25.0)]
    return town, skyline


def main():
    w, s = A.degrees(A.PLAY.bounds[0] - A.TOWERS, A.PLAY.bounds[1] - A.TOWERS)
    e, n = A.degrees(A.PLAY.bounds[2] + A.TOWERS, A.PLAY.bounds[3] + A.TOWERS)
    ask = {k: (t, k, (w, s, e, n)) for t, k in (("buildings", "building"), ("buildings", "building_part"), ("transportation", "segment"), ("base", "water"), ("base", "land"),
                                                ("base", "land_use"), ("base", "infrastructure"))}
    got = {k: table(*q) for k, q in ask.items()}

    wide = A.PLAY.buffer(A.SKYLINE + 200)
    here = A.PLAY.buffer(30)
    shapely.prepare(here)
    near = lambda r: here.intersects(r["g"])

    roads, paths, rails, walks = streets([r for r in got["segment"] if near(r)])
    roads = [r for r in joined(roads) if here.intersects(LineString(r["c"]))]
    names = {}
    for r in roads:
        r["a"], r["b"] = (names.setdefault(k, len(names)) for k in (r["a"], r["b"]))
        r["c"] = flat(r["c"])
        for k in [k for k, v in r.items() if v in (None, 0) and k not in "ab"]:
            del r[k]

    water = got["water"]
    deep, still = [], []
    for r in water:
        if not r["g"].geom_type.endswith("Polygon") or r["class"] in ("sea", "ocean", "swimming_pool", "fountain") or r["is_intermittent"]:
            continue
        dock = r["class"] in ("dock", "river") or re.search(r"Dock|Basin|Pool of London|Queenhithe|Thames", r["n"] or "")
        (deep if dock else still).append(r["g"])
    use = got["land_use"]
    grass = {"grass", "park", "garden", "pitch", "recreation_ground", "cemetery", "grave_yard", "meadow", "village_green", "green", "playground", "dog_park", "flowerbed", "orchard", "allotments", "nature_reserve"}
    area = lambda rows, kinds: [r["g"] for r in rows if r["class"] in kinds and r["g"].geom_type.endswith("Polygon") and (r.get("level") or 0) == 0]
    things = got["infrastructure"]
    spots = lambda kind: [[R1(r["g"].x), R1(r["g"].y)] for r in things if r["class"] == kind and r["g"].geom_type == "Point" and near(r)]
    tag = lambda r: dict(r["source_tags"] or [])
    zebra = [[R1(r["g"].x), R1(r["g"].y)] for r in things if r["class"] == "crossing" and r["g"].geom_type == "Point" and near(r)
             and (tag(r).get("crossing") in ("zebra", "marked") or tag(r).get("crossing_ref") == "zebra" or tag(r).get("crossing:markings") == "zebra")]
    lights = [[R1(r["g"].x), R1(r["g"].y)] for r in things if r["class"] == "crossing" and r["g"].geom_type == "Point" and near(r) and tag(r).get("crossing") == "traffic_signals"]

    town, skyline = buildings(got["building"], got["building_part"])
    data = dict(
        credit="Map data (c) OpenStreetMap contributors, ODbL, from the Overture Maps Foundation's release " + RELEASE + ".", origin=[A.LAT, A.LON],
        roads=roads, paths=[p for p in paths if near(dict(g=LineString(np.reshape(p["c"], (-1, 2)))))], rails=rails, crossings=[w["c"] for w in walks],
        river=merged(deep, wide, 0.3, 300), ponds=merged(still, here, 0.3, 15),
        green=merged(area(use, grass) + area(got["land"], {"grass", "grassland"}), here, 0.4, 20), wood=merged(area(got["land"], {"wood", "forest", "scrub"}), here, 0.6, 40),
        square=merged(area(use, {"pedestrian", "plaza"}), here, 0.4, 60), trackbed=merged(area(use, {"railway"}), here, 1.0, 100),
        trees=[[R1(r["g"].x), R1(r["g"].y)] for r in got["land"] if r["class"] == "tree" and near(r)],
        signals=spots("traffic_signals"), zebras=zebra, crossing_lights=lights, bus=spots("bus_stop"), benches=spots("bench"), postboxes=spots("post_box"),
        stations=[[r["n"], r["class"][0], R1(r["g"].centroid.x), R1(r["g"].centroid.y)] for r in things if r["class"] in ("subway_station", "railway_station") and r["n"] and near(r)],
        buildings=town, skyline=skyline)
    path = os.path.join(HERE, "london_data.json.gz")
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as f:
        f.write(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf8"))
    print({k: len(v) for k, v in data.items() if isinstance(v, list)})
    print("wrote", path, os.path.getsize(path) // 1024, "KB")


if __name__ == "__main__":
    main()
