"""Download every groundwater nitrate analysis of one département (Hub'Eau qualite_nappes, ADES).

    python -m src.ingest.hubeau_nitrates            # skip if cached
    python -m src.ingest.hubeau_nitrates --refresh  # download again

Step 10 of docs/final_plan.md: a small, descriptive view of pollution. Parameter 1340 = nitrates (mg NO3/L). The points' aquifer entity
and depth come with src.ingest.hubeau_qualite_stations.

Outputs (data/raw/hubeau_qualite/):
    nitrates_<dept>.parquet   one row per analysis, the fields as received (lists joined with ';')
    nitrates_<dept>.json      the request, the pull time, the number of rows and the file's SHA-256
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone

import pandas as pd

from src.config import DEPARTEMENT, RAW
from src.ingest.hubeau_piezo import fetch_all
from src.web import make_session

BASE = "https://hubeau.eaufrance.fr/api/v1/qualite_nappes/analyses"
OUT = RAW / "hubeau_qualite"
NITRATES = 1340
PAGE_SIZE = 2000
FIELDS = ("bss_id,code_bss,longitude,latitude,altitude,code_insee_actuel,nom_commune_actuel,codes_entite_hg_bdlisa,codes_masse_eau_edl,"
          "codes_reseau,noms_reseau,nom_type_qualito,nom_producteur,date_debut_prelevement,code_param,nom_param,code_fraction,nom_fraction,"
          "resultat,code_remarque_analyse,nom_remarque_analyse,code_unite,symbole_unite,code_statut_analyse,nom_statut_analyse,"
          "code_qualification,nom_qualification,limite_quantification,limite_detection")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dept", default=DEPARTEMENT)
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    table, record = OUT / f"nitrates_{args.dept}.parquet", OUT / f"nitrates_{args.dept}.json"
    if table.exists() and record.exists() and not args.refresh:
        print(f"cached: {table}")
        return
    params = {"num_departement": args.dept, "code_param": NITRATES, "size": PAGE_SIZE, "fields": FIELDS}
    records, count = fetch_all(make_session(), BASE, params)
    if len(records) != count:
        raise SystemExit(f"got {len(records)} analyses, the API announces {count}")
    df = pd.DataFrame(records)
    for col in df.columns:
        if df[col].map(lambda v: isinstance(v, list)).any():
            df[col] = df[col].map(lambda v: ";".join(map(str, v)) if isinstance(v, list) else v)
    tmp = table.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(table)
    record.write_text(json.dumps({"url": BASE, "params": params, "pulled_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                  "rows": len(df), "points": int(df["bss_id"].nunique()),
                                  "sha256": hashlib.sha256(table.read_bytes()).hexdigest()}, indent=1), encoding="utf-8")
    print(f"{len(df)} analyses at {df['bss_id'].nunique()} points -> {table} ({table.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
