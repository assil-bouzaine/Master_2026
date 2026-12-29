"""The drought-restriction zones in force today for a few communes, from VigiEau's public API (warning sheet, plan v3 §9 item 22).

    python -m src.ingest.vigieau_now 66021 66108              # today's state; a day already fetched is read from disk

Source: https://api.vigieau.gouv.fr/api/zones?commune=<insee>. One JSON per commune and day in data/raw/vigieau/now/<date>/. The history by
commune (src.ingest.vigieau_communes) is a yearly archive that stops at its snapshot date; a sheet needs the state of its own day.
Not a model input (docs/analysis_plan.md §7).
"""
import json
import sys

import pandas as pd

from src.config import RAW
from src.web import make_session

URL = "https://api.vigieau.gouv.fr/api/zones"
KINDS = ("SOU", "SUP", "AEP")                       # groundwater, surface water, drinking water
LEVELS = {None: 0, "vigilance": 1, "alerte": 2, "alerte_renforcee": 3, "crise": 4}


def state(insee, day=None):
    """{kind: {level, zone, since, until}} for one commune on `day` (today; an earlier day only if it was fetched then)."""
    today = f"{pd.Timestamp.now():%Y-%m-%d}"
    day = day or today
    path = RAW / "vigieau" / "now" / day / f"{insee}.json"
    if not path.exists():
        if day != today:
            raise FileNotFoundError(f"{path}: the state of a past day cannot be fetched any more")
        r = make_session().get(URL, params={"commune": insee}, timeout=60)
        r.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(r.json(), ensure_ascii=False), encoding="utf-8")
    out = {"date": day}
    for z in json.loads(path.read_text(encoding="utf-8")):
        kind, level = z["type"], LEVELS[z["niveauGravite"]]
        if kind not in KINDS:
            raise ValueError(f"unknown resource type {kind!r}")
        if kind not in out or level > out[kind]["level"]:           # several zones: the highest level, as VigiEau does
            out[kind] = {"level": level, "zone": z["nom"], "since": z["arrete"]["dateDebutValidite"][:10], "until": z["arrete"]["dateFinValidite"][:10]}
    return out


if __name__ == "__main__":
    for c in sys.argv[1:]:
        print(c, state(c))
