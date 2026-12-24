"""CORINE Land Cover polygons over the weather cells, from IGN's web feature service.

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.corine                 # edition 2018
    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.corine --edition 2012

The service (https://data.geopf.fr/wfs/ows, layers LANDCOVER.CLC*_FR) serves metropolitan France by extent, so only the
polygons that meet the bounding box of the SAFRAN cells are downloaded (about 3,700 per edition) instead of the national
file. Pages of PAGE polygons are sorted by id; the number received must equal the number the service announces. Polygons keep
their whole geometry. CORINE maps units of at least 25 ha and 100 m width: smaller patches are inside their neighbour's class.

Output: data/raw/corine/clc_<edition>.parquet (id, clc, geometry in Lambert-93) and clc_<edition>.json (request, date, counts).
Nothing is downloaded when both exist. Producer: SDES and IGN; Copernicus Land Monitoring Service (EEA).
"""
import argparse
import hashlib
import io
import json
import re
from datetime import date

import geopandas as gpd
import pandas as pd

from src.config import CRS_L93, RAW
from src.web import TIMEOUT, make_session

URL = "https://data.geopf.fr/wfs/ows"
OUT = RAW / "corine"
LAYERS = {2012: ("LANDCOVER.CLC12R_FR:clc12r_fr", "code_12"), 2018: ("LANDCOVER.CLC18_FR:clc18_fr", "code_18")}
PAGE = 1000


def bounds():
    from src.kg.forcing import grid
    return [round(x) for x in grid().total_bounds]


def fetch(edition=2018):
    out, log = OUT / f"clc_{edition}.parquet", OUT / f"clc_{edition}.json"
    if out.exists() and log.exists():
        print(f"{out.name}: cached")
        return gpd.read_parquet(out)
    layer, code = LAYERS[edition]
    box = bounds()
    query = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": layer, "SRSNAME": "EPSG:2154",
             "BBOX": ",".join(map(str, box)) + ",EPSG:2154"}
    session = make_session()
    session.headers["User-Agent"] = "python-requests"
    hits = session.get(URL, params=query | {"RESULTTYPE": "hits"}, timeout=TIMEOUT)
    hits.raise_for_status()
    expected = int(re.search(r'numberMatched="(\d+)"', hits.text).group(1))
    parts, size = [], 0
    for start in range(0, expected, PAGE):
        r = session.get(URL, params=query | {"OUTPUTFORMAT": "application/json", "COUNT": PAGE, "STARTINDEX": start,
                                             "SORTBY": "id"}, timeout=TIMEOUT)
        r.raise_for_status()
        size += len(r.content)
        parts.append(gpd.read_file(io.BytesIO(r.content)))
    g = pd.concat(parts, ignore_index=True)
    if len(g) != expected or not g["id"].is_unique:
        raise SystemExit(f"CORINE {edition}: {len(g)} polygons received, {expected} announced, unique ids {g['id'].is_unique}")
    g = gpd.GeoDataFrame({"id": g["id"], "clc": g[code].astype(str)}, geometry=g.geometry.to_numpy())
    g = g.set_crs(CRS_L93, allow_override=True)
    x0, y0, x1, y1 = g.total_bounds
    if not (0 < x0 < x1 < 1.3e6 and 6.0e6 < y0 < y1 < 7.2e6):
        raise SystemExit(f"CORINE {edition}: the coordinates are not Lambert-93: {g.total_bounds}")
    g["geometry"] = g.geometry.make_valid()
    OUT.mkdir(parents=True, exist_ok=True)
    g.to_parquet(out)
    log.write_text(json.dumps({
        "url": URL, "layer": layer, "bbox_epsg2154": box, "retrieved": date.today().isoformat(), "polygons": len(g),
        "classes": int(g["clc"].nunique()), "bytes_received": size, "parquet_bytes": out.stat().st_size,
        "parquet_sha256": hashlib.sha256(out.read_bytes()).hexdigest()}, indent=1))
    print(log.read_text())
    return g


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--edition", type=int, choices=sorted(LAYERS), default=2018)
    fetch(ap.parse_args().edition)
