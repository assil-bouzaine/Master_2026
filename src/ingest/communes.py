"""Boundaries of the communes of the département, from IGN's web feature service (ADMIN EXPRESS COG, edition 2020).

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.communes

The edition is that of the farm census (RA 2020), so that farms, declared pumping, restriction days and zones are counted on the
same communes. The commune is also the finest honest place of a declared pumping volume: most groundwater facilities of BNPE sit
at the centre of their commune, not at the borehole (docs/bss_evidence.md).

Output: data/raw/communes/communes_<dept>_2020.parquet (insee, name, population, geometry in Lambert-93) and a .json log.
Nothing is downloaded when both exist. Producer: IGN, licence Etalab 2.0.
"""
import hashlib
import io
import json
from datetime import date

import geopandas as gpd

from src.config import CRS_L93, DEPARTEMENT, RAW
from src.web import TIMEOUT, make_session

URL = "https://data.geopf.fr/wfs/ows"
EDITION = 2020
LAYER = f"ADMINEXPRESS-COG.{EDITION}:commune"
OUT = RAW / "communes" / f"communes_{DEPARTEMENT}_{EDITION}.parquet"


def fetch():
    log = OUT.with_suffix(".json")
    if OUT.exists() and log.exists():
        print(f"{OUT.name}: cached")
        return gpd.read_parquet(OUT)
    query = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": LAYER, "SRSNAME": "EPSG:2154",
             "OUTPUTFORMAT": "application/json", "COUNT": 1000, "CQL_FILTER": f"insee_dep='{DEPARTEMENT}'"}
    s = make_session()
    s.headers["User-Agent"] = "python-requests"
    r = s.get(URL, params=query, timeout=TIMEOUT)
    r.raise_for_status()
    announced = r.json()["numberMatched"]
    g = gpd.read_file(io.BytesIO(r.content))
    if len(g) != announced or not g["insee_com"].is_unique:
        raise SystemExit(f"communes: {len(g)} received, {announced} announced, unique codes {g['insee_com'].is_unique}")
    g = gpd.GeoDataFrame({"insee": g["insee_com"].astype(str), "name": g["nom_com"], "population": g["population"].astype(int)},
                         geometry=g.geometry.make_valid().to_numpy()).set_crs(CRS_L93, allow_override=True)
    x0, y0, x1, y1 = g.total_bounds
    if not (0 < x0 < x1 < 1.3e6 and 6.0e6 < y0 < y1 < 7.2e6):
        raise SystemExit(f"communes: the coordinates are not Lambert-93: {g.total_bounds}")
    g = g.sort_values("insee", ignore_index=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    g.to_parquet(OUT)
    log.write_text(json.dumps({
        "url": URL, "layer": LAYER, "retrieved": date.today().isoformat(), "communes": len(g),
        "km2": round(g.area.sum() / 1e6, 1), "bytes_received": len(r.content),
        "parquet_sha256": hashlib.sha256(OUT.read_bytes()).hexdigest()}, indent=1))
    print(log.read_text())
    return g


if __name__ == "__main__":
    fetch()
