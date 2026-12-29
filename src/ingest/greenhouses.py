"""Greenhouses mapped by the IGN (BD TOPO V3, buildings of nature "Serre"), in the département's box (plan v3 §9 item 23).

    python -m src.ingest.greenhouses           # first run downloads; later runs reuse the snapshot
    python -m src.ingest.greenhouses --check   # compares its count with the WFS

Source: https://data.geopf.fr/wfs/ows (WFS 2.0.0), layer BDTOPO_V3:batiment, filter nature='Serre' inside DEPT_BBOX, Lambert-93. The service gives
the current edition only, so the snapshot is dated and kept. The layer says where a greenhouse stands and how high it is. It does not say whether it is
cultivated, heated, soilless, covered with solar panels or abandoned; `date_creation` is the day the object entered the database, not a building date.

Output: data/raw/bdtopo_greenhouses/<YYYY-MM-DD>/greenhouses.parquet and release.json
"""
import argparse
import json
from datetime import date

import geopandas as gpd

from src.config import CRS_L93, RAW
from src.ingest.bdtopo_hydro import URL, md5
from src.ingest.safran import DEPT_BBOX
from src.web import TIMEOUT, make_session

OUT = RAW / "bdtopo_greenhouses"
PAGE = 5000


def params(**extra):
    lon0, lat0, lon1, lat1 = DEPT_BBOX
    return {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": "BDTOPO_V3:batiment", "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:2154",
            "CQL_FILTER": f"nature='Serre' AND BBOX(geometrie,{lat0},{lon0},{lat1},{lon1},'urn:ogc:def:crs:EPSG::4326')", **extra}


def matched(session):
    r = session.get(URL, params=params(COUNT=1), timeout=TIMEOUT)
    r.raise_for_status()
    return int(r.json()["numberMatched"])


def snapshot():
    done = sorted(d for d in OUT.glob("????-??-??") if (d / "release.json").exists())
    return done[-1] if done else None


def load():
    """Greenhouses in service, one row each."""
    g = gpd.read_parquet(snapshot() / "greenhouses.parquet")
    return g[g["etat_de_l_objet"] == "En service"].reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    session, have = make_session(), snapshot()
    if have is not None:
        kept = json.loads((have / "release.json").read_text())["features"]
        print(f"snapshot {have.name}: {kept:,} greenhouses" + (f", the service has {matched(session):,} today" if a.check else " (remove the folder to pull again)"))
        return
    n = matched(session)
    assert 0 < n <= PAGE, f"{n} greenhouses: more than one page, add paging"
    r = session.get(URL, params=params(COUNT=PAGE, SORTBY="cleabs"), timeout=TIMEOUT)
    r.raise_for_status()
    g = gpd.GeoDataFrame.from_features(r.json()["features"], crs=CRS_L93)
    assert len(g) == n and g["cleabs"].is_unique, f"{len(g)} rows for {n} matched"
    g["geometry"] = g.geometry.force_2d().make_valid()
    folder = OUT / date.today().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "greenhouses.parquet"
    g.to_parquet(f, index=False)
    (folder / "release.json").write_text(json.dumps({"source": "IGN Géoplateforme WFS, BD TOPO V3 buildings, nature = Serre", "url": URL, "typename": "BDTOPO_V3:batiment", "bbox_wgs84": list(DEPT_BBOX),
                                                     "srs": "EPSG:2154", "retrieved": date.today().isoformat(), "features": n, "file": f.name, "bytes": f.stat().st_size, "md5": md5(f)}, indent=1, ensure_ascii=False))
    print(f"{n:,} greenhouses, {g.area.sum() / 1e4:,.0f} ha -> {f} ({f.stat().st_size:,} bytes); state:", g["etat_de_l_objet"].value_counts().to_dict())


if __name__ == "__main__":
    main()
