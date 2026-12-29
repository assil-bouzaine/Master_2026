"""Read observed heads and graph context for the dashboard (v5 plan R6.1).

Weekly observations stay in parquet. The graph supplies context, never a newly
calculated drought class or an invented monitoring assignment.
"""
import json
from pathlib import Path
import re

import pandas as pd
import pyoxigraph as ox

from src.config import DATASET_DIR, ROOT
from src.kg import cq


# Keep the source's French IPS labels and their low-to-high order.
IPS_COLORS = {
    "très bas": [165, 0, 38],
    "bas": [215, 48, 39],
    "modérément bas": [244, 109, 67],
    "autour de la moyenne": [255, 255, 191],
    "modérément haut": [116, 173, 209],
    "haut": [69, 117, 180],
    "très haut": [49, 54, 149],
}
GREY = [145, 145, 145]
NO_RECENT = "no recent data"
DEFAULT_WELL = "10964X0119/NYLS-1"
DEFAULT_RUN_NAME = "p5_M2_D_r1"
RUN_ROOT = ROOT / "results" / "v5"
WELL_QUERY = "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }"
UNIT_QUERY = "SELECT ?c ?u WHERE { ?u lulcw:bdlisaCode ?c }"


def explanation_runs(root=None):
    """Find saved v5 Hybrid-GNN v2 runs, including nested smoke runs.

    Inspect configurations and checkpoint names only. Broken or unrelated
    configurations cannot be offered to the explanation pipeline.
    """
    from src.explain.contributions import is_hybrid_gnn_config

    root = Path(root) if root is not None else RUN_ROOT
    runs = []
    for config_path in sorted(root.rglob("config.json")):
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(config, dict) or not is_hybrid_gnn_config(config):
            continue
        if config.get("dataset", "v5") != "v5":
            continue
        folder = config_path.parent
        seeds = sorted(int(p.stem.split("_")[1]) for p in folder.glob("seed_*.pt")
                       if p.is_file() and re.fullmatch(r"seed_\d+\.pt", p.name))
        if seeds:
            relative = folder.relative_to(root)
            runs.append({"path": str(folder.resolve()), "name": relative.as_posix(),
                         "arm": config.get("arm"), "n_seeds": len(seeds),
                         "smoke": "_smoke" in relative.parts})
    return runs


def default_run_index(runs):
    """Return the index of the pre-registered main model when present, else 0.

    Plan v3 §9 item 7 names ``p5_M2_D_r1`` as the main v5 model. Preselecting it
    by index keeps ``explanation_runs()`` unchanged and preserves the first-run
    fallback when the main model is absent.
    """
    for index, run in enumerate(runs):
        if run["name"] == DEFAULT_RUN_NAME:
            return index
    return 0


def wells_table():
    """All wells with their last non-null head, and a separate freshness flag.

    Freshness uses the newest week in the full table, not today's date: this is
    a frozen dataset. A missing IPS class stays missing even if a head exists.
    """
    wells = pd.read_parquet(DATASET_DIR / "wells.parquet")
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet")
    latest = (heads.loc[heads["head"].notna()]
              .sort_values("week").drop_duplicates("code_bss", keep="last")
              [["code_bss", "week", "head", "sgi", "ips_class"]]
              .rename(columns={"week": "latest_week"}))
    table = wells.merge(latest, on="code_bss", how="left", validate="one_to_one")
    cutoff = heads["week"].max() - pd.Timedelta(weeks=8)
    table["no_recent_data"] = table["latest_week"].isna() | (table["latest_week"] < cutoff)
    table["map_class"] = table["ips_class"].where(~table["no_recent_data"], NO_RECENT)
    return table.sort_values(["core", "libelle_pe", "code_bss"], ascending=[False, True, True]).reset_index(drop=True)


def well_hydrograph(code_bss, years=5):
    """Observed heads in the last years before the full table's newest week.

    Missing heads are omitted; IPS values are returned exactly as stored.
    """
    if not isinstance(years, int) or years < 1:
        raise ValueError("years must be a positive integer")
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet")
    cutoff = heads["week"].max() - pd.DateOffset(years=years)
    mask = ((heads["code_bss"] == code_bss) & heads["head"].notna()
            & (heads["week"] >= cutoff))
    return heads.loc[mask, ["week", "head", "sgi", "ips_class"]].sort_values("week").reset_index(drop=True)


def well_context(store, code_bss):
    """CQ1 and CQ14 as tables, with the real-data tests' W and train window.

    W is looked up just as in tests/test_cq.py:test_data. CQ14's literal
    window follows its query header and tests/test_cq14.py's window checks.
    """
    well = cq.iris(store, WELL_QUERY)[code_bss]
    return {name: pd.DataFrame(cq.ask(store, name, **params)) for name, params in (
        ("cq01_assignments", {"W": well}),
        ("cq01_stack", {"W": well}),
        ("cq14_setting", {"W": well, "window": ox.Literal("train")}),
        ("cq14_status", {"W": well, "window": ox.Literal("train")}),
    )}


def place_shapes(kind):
    """Outlines for drawing only, simplified to 80 m: rows (key, ring of [longitude, latitude]) for a 'commune' (INSEE code) or a 'square' (kilometre
    code). The graph holds no commune outline, so the live map takes both from the tables the graph's facts were written from."""
    import geopandas as gpd
    path, key = {"commune": (ROOT / "data/raw/communes/communes_66_2020.parquet", "insee"), "square": (ROOT / "data/interim/functional_zones_squares.parquet", "square")}[kind]
    t = gpd.read_parquet(path)[[key, "geometry"]].rename(columns={key: "key"})
    t = t.set_geometry(t.geometry.simplify(80)).to_crs(4326).explode(index_parts=False)
    return pd.DataFrame({"key": t["key"].to_numpy(), "ring": [[[round(x, 5), round(y, 5)] for x, y, *_ in g.exterior.coords] for g in t.geometry]})


def display_table(rows):
    """Shorten IRIs for display, leaving literal strings and numbers intact."""
    table = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)

    def short(value):
        if isinstance(value, str) and value.startswith(("https://", "http://")):
            return " ".join(cq.local(part) if part.startswith(("https://", "http://")) else part
                            for part in value.split())
        return value

    return table.map(short)
