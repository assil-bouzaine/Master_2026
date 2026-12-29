"""Official protection zones of strategic groundwater ("zones de sauvegarde"), Rhône-Méditerranée basin.

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.protection_zones

One layer for the whole basin (716 zones in the file of 18 March 2024), delimited study by study with the local water commission.
In the Roussillon: 21 zones of the Quaternary (FRDG351) and Pliocene (FRDG243) water bodies, from the study of 2015-2017 validated
with the groundwater plan (SAGE des nappes du Roussillon, 13 February 2020). They mark where drinking water must be protected now
(ZSEA: already used) or later (ZSNEA: not used yet). The plan calls those on outcropping aquifers privileged recharge zones
(PAGD, disposition E.2.4). They serve as an outside check of our recharge zones, never as an input.

Output: data/raw/protection_zones/zones_de_sauvegarde_<date>.zip as published, and data/interim/protection_zones_roussillon.parquet
(gid, name, kind, water_body, geometry in Lambert-93). Producer: DREAL and Agence de l'eau Rhône-Méditerranée-Corse.
"""
import hashlib
from datetime import date

import geopandas as gpd

from src.config import CRS_L93, INTERIM, RAW
from src.web import TIMEOUT, make_session

URL = ("https://www.rhone-mediterranee.eaufrance.fr/sites/sierm/files/content/2024-03/"
       "20240318-RMAJ-ZonessauvegardedeBassinRMed.zip")
ZIP = RAW / "protection_zones" / "zones_de_sauvegarde_2024-03-18.zip"
OUT = INTERIM / "protection_zones_roussillon.parquet"
STUDY = "Nappes du Roussillon"
WATER_BODIES = {"FRDG351": "Quaternary", "FRDG243": "Pliocene"}


def fetch():
    if not ZIP.exists():
        s = make_session()
        s.headers["User-Agent"] = "Mozilla/5.0"
        r = s.get(URL, timeout=TIMEOUT)
        r.raise_for_status()
        if r.content[:2] != b"PK":
            raise SystemExit("protection zones: the answer is not a zip file")
        ZIP.parent.mkdir(parents=True, exist_ok=True)
        ZIP.write_bytes(r.content)
        print(f"{ZIP.name}: {len(r.content):,} bytes, retrieved {date.today()}, sha256 {hashlib.sha256(r.content).hexdigest()}")
    g = gpd.read_file(f"zip://{ZIP}").to_crs(CRS_L93)
    g = g[g["zone_etude"] == STUDY]
    if set(g["code_eu_md"]) != set(WATER_BODIES):
        raise SystemExit(f"protection zones: unexpected water bodies {sorted(set(g['code_eu_md']))}")
    out = gpd.GeoDataFrame({"gid": g["gid"].astype(int), "name": g["lib_zone"], "kind": g["type_zone"], "water_body": g["code_eu_md"]},
                           geometry=g.geometry.make_valid(), crs=CRS_L93).sort_values("gid", ignore_index=True)
    out.to_parquet(OUT)
    km2 = out.dissolve("water_body").area / 1e6
    print(f"{len(out)} zones; " + ", ".join(f"{WATER_BODIES[k]} {v:.1f} km²" for k, v in km2.items())
          + f"; together {out.union_all().area / 1e6:.1f} km²")
    return out


if __name__ == "__main__":
    fetch()
