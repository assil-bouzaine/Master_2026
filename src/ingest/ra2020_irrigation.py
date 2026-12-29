"""Irrigated area by commune in the farm census 2020 (Agreste, DRAAF Occitanie).

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.ra2020_irrigation

The file behind the irrigation map of https://draaf.occitanie.agriculture.gouv.fr/irrigation-a7551.html: hectares irrigated in 2020 and their
share of the farmland, by commune of the farm's main site ("SIEGE"), so the hectares follow the farms, not the parcels. "s" is
statistical secrecy, kept as missing with secret = True. Communes without any farm are absent.

Output: data/raw/agreste/irrigation_ra2020_occitanie.xls as published, data/interim/ra2020_irrigation_<dept>.parquet
(insee, name, irrigated_ha, irrigated_share, secret).
"""
import hashlib
from datetime import date

import pandas as pd
import xlrd

from src.config import DEPARTEMENT, INTERIM, RAW
from src.web import TIMEOUT, make_session

URL = "https://draaf.occitanie.agriculture.gouv.fr/IMG/xls/data_irrigation_ra2020_diff_internet.xls"
XLS = RAW / "agreste" / "irrigation_ra2020_occitanie.xls"
OUT = INTERIM / f"ra2020_irrigation_{DEPARTEMENT}.parquet"
HEADER = ["SIEGE_CODE_DEP", "SIEGE_CODE_COM", "", "surface irriguée (ha)", "taux de SAU irriguée"]


def fetch():
    if not XLS.exists():
        s = make_session()
        s.headers["User-Agent"] = "Mozilla/5.0"
        r = s.get(URL, timeout=TIMEOUT)
        r.raise_for_status()
        if r.content[:4] != b"\xd0\xcf\x11\xe0":
            raise SystemExit("irrigation RA 2020: the answer is not an Excel file")
        XLS.write_bytes(r.content)
        print(f"{XLS.name}: {len(r.content):,} bytes, retrieved {date.today()}, sha256 {hashlib.sha256(r.content).hexdigest()}")
    s = xlrd.open_workbook(XLS).sheet_by_index(0)
    start = next(i for i in range(20) if s.row_values(i)[0] == HEADER[0])
    if s.row_values(start) != HEADER:
        raise SystemExit(f"irrigation RA 2020: unexpected columns {s.row_values(start)}")
    t = pd.DataFrame([s.row_values(i) for i in range(start + 1, s.nrows)], columns=["dept", "insee", "name", "ha", "share"])
    t = t[t["dept"].astype(str) == DEPARTEMENT]
    odd = sorted({v for v in t["ha"] if isinstance(v, str) and v.strip() != "s"})
    if odd or not t["insee"].is_unique:
        raise SystemExit(f"irrigation RA 2020: unknown values {odd}, unique codes {t['insee'].is_unique}")
    out = pd.DataFrame({"insee": t["insee"].astype(str), "name": t["name"], "irrigated_ha": pd.to_numeric(t["ha"], errors="coerce"),
                        "irrigated_share": pd.to_numeric(t["share"], errors="coerce"), "secret": [isinstance(v, str) for v in t["ha"]]})
    out.to_parquet(OUT, index=False)
    print(f"{OUT.name}: {len(out)} communes, {out['secret'].sum()} under secrecy, {out['irrigated_ha'].sum():,.0f} ha known")
    return out


if __name__ == "__main__":
    fetch()
