"""Farm census 2020 (RA 2020) by commune, from the Ministry of Agriculture's map service (Agreste, Géoclip).

    PYTHONIOENCODING=utf-8 .venv/bin/python -m src.ingest.ra2020_communes

The service gives one indicator per request as a bare list of 34,968 values in the order of its commune list. That order is
checked: the MD5 the service gives with the values must equal the MD5 of the codes of the list. A farm is counted in the commune
of its main place of production, so a commune's hectares and irrigated share describe its farms, not its land. Values under
statistical secrecy (-99999) are stored as missing with secret = True; they never mean zero. A figure that does not exist
(-999999: a mean in a commune without farms, a change without a 2010 figure) is missing with undefined = True. Any other value
that low stops the script. Values the service marks as estimated keep that mark.

The site does not send its intermediate certificate. It is fetched from the issuer's address written in the site's own
certificate and checked against a pinned SHA-256, so the connection stays verified.

Output: data/raw/agreste/ra2020_communes_fr.json.gz (codes and values as received) and
data/interim/ra2020_communes_<dept>.parquet (insee, name, indicator, value, secret, undefined, estimated, unit).
"""
import gzip
import hashlib
import json
import ssl
import tempfile
from datetime import date
from pathlib import Path

import certifi
import pandas as pd

from src.config import DEPARTEMENT, INTERIM, RAW
from src.web import TIMEOUT, make_session

BASE = "https://stats.agriculture.gouv.fr/cartostat/"
ISSUER_CERT = "http://crt.harica.gr/HARICA-GEANT-TLS-R1.cer"
ISSUER_SHA256 = "5b678dc44095a52895b63b31f27227f4b36c3e347491bf2bfa691837a5fb8c79"
VIEW, LEVEL, EXTENT = "map11", "com2020", "extent1"
SECRET, UNDEFINED = -99999, -999999
INDICATORS = {                      # our name: (dataset, indicator)
    "farms": ("stru_2020_1", "nbexpl20"),
    "standard_output_keur": ("stru_2020_1", "pbs20"),
    "standard_output_per_farm_keur": ("stru_2020_1", "pbsmoy20"),
    "farm_area_ha": ("stru_2020_1", "sau20"),
    "farm_area_per_farm_ha": ("stru_2020_1", "saumoy20"),
    "farm_area_change_2010_2020_ha": ("stru_2020_1", "sauevabs20"),
    "farm_managers": ("empl_2020_2", "cexcoex20"),
    "managers_55_or_older_pct": ("empl_2020_2", "cexcoexp55an20_"),
    "farms_with_irrigable_land": ("cult_2020_2", "explirrigab20"),
    "irrigated_share_pct": ("cult_2020_2", "partirrig20_"),
}
RAW_FILE = RAW / "agreste" / "ra2020_communes_fr.json.gz"
OUT = INTERIM / f"ra2020_communes_{DEPARTEMENT}.parquet"


def session():
    s = make_session()
    s.headers.update({"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest"})
    der = s.get(ISSUER_CERT, timeout=TIMEOUT).content
    if hashlib.sha256(der).hexdigest() != ISSUER_SHA256:
        raise SystemExit("RA 2020: the issuer's certificate is not the pinned one")
    pem = der.decode() if der.startswith(b"-----BEGIN") else ssl.DER_cert_to_PEM_cert(der)
    bundle = Path(tempfile.mkdtemp()) / "ca.pem"
    bundle.write_text(Path(certifi.where()).read_text() + "\n" + pem)
    s.verify = str(bundle)
    return s


def download():
    s = session()

    def get(page, **q):
        r = s.get(BASE + page, params={"lang": "fr", **q}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()["content"]
    terr = get("GC_refdata.php", nivgeo=LEVEL, extent=EXTENT)["territories"]
    md5 = hashlib.md5("".join(terr["codgeo"]).encode()).hexdigest()
    out = {"source": BASE, "retrieved": date.today().isoformat(), "codes": terr["codgeo"], "names": terr["libgeo"], "indicators": {}}
    for name, (ds, ind) in INDICATORS.items():
        c = get("GC_indic.php", indic=ind, dataset=ds, view=VIEW)
        d, meta = c["distribution"], c["indic"]
        if c["options"]["ctrlCodesMD5"] != md5 or len(d["values"]) != len(terr["codgeo"]):
            raise SystemExit(f"RA 2020, {ind}: the values do not follow the commune list")
        out["indicators"][name] = {
            "dataset": ds, "indicator": ind, "label": meta["c_lib_indicateur"], "unit": meta["c_unite"],
            "description": meta["c_desc_indicateur"], "limits": meta.get("c_limutil_indicateur"), "values": d["values"],
            "estimated": d.get("values_estimated") or [0] * len(d["values"])}
    RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
    RAW_FILE.write_bytes(gzip.compress(json.dumps(out, ensure_ascii=False).encode(), mtime=0))
    print(f"{RAW_FILE.name}: {len(out['codes']):,} communes, {len(out['indicators'])} indicators, {RAW_FILE.stat().st_size:,} bytes, "
          f"sha256 {hashlib.sha256(RAW_FILE.read_bytes()).hexdigest()}")


def fetch():
    if not RAW_FILE.exists():
        download()
    raw = json.loads(gzip.decompress(RAW_FILE.read_bytes()))
    keep = [i for i, c in enumerate(raw["codes"]) if c.startswith(DEPARTEMENT)]
    rows = []
    for name, v in raw["indicators"].items():
        for i in keep:
            x = v["values"][i]
            if x is None or (x <= -9000 and x not in (SECRET, UNDEFINED)):
                raise SystemExit(f"RA 2020, {name}, {raw['codes'][i]}: unknown special value {x}")
            rows.append({"insee": raw["codes"][i], "name": raw["names"][i], "indicator": name,
                         "value": None if x in (SECRET, UNDEFINED) else x, "secret": x == SECRET, "undefined": x == UNDEFINED,
                         "estimated": bool(v["estimated"][i]), "unit": v["unit"]})
    t = pd.DataFrame(rows).astype({"value": float})
    t.to_parquet(OUT, index=False)
    s = t.groupby("indicator", sort=False).agg(communes=("insee", "size"), known=("value", "count"), secret=("secret", "sum"), undefined=("undefined", "sum"),
                                                estimated=("estimated", "sum"), total=("value", "sum"), median=("value", "median"))
    print(s.round(1).to_string())
    return t


if __name__ == "__main__":
    fetch()
