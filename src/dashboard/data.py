"""Read observed heads and graph context for the dashboard (v5 plan R6.1).

Weekly observations stay in parquet. The graph supplies context, never a newly
calculated drought class or an invented monitoring assignment.
"""
import pandas as pd
import pyoxigraph as ox

from src.config import DATASET_DIR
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
WELL_QUERY = "SELECT ?c ?w WHERE { ?w a lulcw:Piezometer ; lulcw:bssCode ?c }"
UNIT_QUERY = "SELECT ?c ?u WHERE { ?u lulcw:bdlisaCode ?c }"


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


def display_table(rows):
    """Shorten IRIs for display, leaving literal strings and numbers intact."""
    table = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)

    def short(value):
        if isinstance(value, str) and value.startswith(("https://", "http://")):
            return " ".join(cq.local(part) if part.startswith(("https://", "http://")) else part
                            for part in value.split())
        return value

    return table.map(short)
