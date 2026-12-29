"""Checks of the greenhouse question (src/dataset/greenhouse.py, plan v3 §9 item 23).

    PYTHONIOENCODING=utf-8 .venv/bin/python -m tests.test_greenhouse          # about 30 s; needs pdftotext

1. Every quote of configs/greenhouse_figures.csv stands on its page of a stored document, and holds the figure it is given for. Negative controls.
2. The water balance of one hectare, worked out by hand for a made-up soil and greenhouse, in the four cases.
3. The range of a year is built from the published figures as the rule says; nitrogen, dilution and water levels, at their limits.
4. Real data: greenhouses are counted once, roof areas add up, and the stored tables are those the code gives.
5. The report's sentences about the olive parcels: recounted with another method.
"""
import hashlib
import html
import json
import os
import re
import subprocess

os.environ["PFE_DATASET"], os.environ["PFE_DATASET_DIR"] = "v5", "data/processed/dataset_v5c"

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.config import INTERIM, RAW, ROOT  # noqa: E402
from src.dataset import greenhouse as G  # noqa: E402
from src.ingest import greenhouses as GH  # noqa: E402

DOCS = RAW / "documents"


def norm(s):
    return " ".join(s.replace("\u00a0", " ").replace("\u202f", " ").split())


def page_text(document, page, index={}):  # noqa: B006
    """Text of one page of a stored document (web pages and abstracts have one page)."""
    if not index:
        index.update(json.loads((DOCS / "documents.json").read_text()))
    f = DOCS / index[document]["file"]
    assert hashlib.md5(f.read_bytes()).hexdigest() == index[document]["md5"], f"{document}: the stored copy changed"
    if f.suffix == ".pdf":
        return norm(subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(f), "-"], capture_output=True, text=True, check=True).stdout)
    if f.suffix == ".json":
        inverted = json.loads(f.read_text())["abstract_inverted_index"]
        return norm(" ".join(w for _, w in sorted((p, w) for w, places in inverted.items() for p in places)))
    return norm(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", f.read_text(encoding="utf-8"), flags=re.S))))


def numbers(text):
    """The numbers of a quote, written the French or the English way."""
    joined = re.sub(r"(?<=\d) (?=\d{3}\b)", "", text)
    return {float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", joined)}


def test_quotes():
    t = pd.read_csv(G.FIGURES_CSV)
    assert t["key"].is_unique and t["quote"].str.len().ge(15).all()
    for r in t.itertuples():
        assert norm(r.quote) in page_text(r.document, r.page), f"{r.key}: quote not on page {r.page} of {r.document}"
    # the figures stand in their quotes; four are sums or conversions, checked by hand here
    derived = {"olive_yield": (17, 10), "soil_drainage_tomato": (50 + 23 + 43 + 10, 1), "soilless_nitrogen_year_low": (178 + 69, 1), "soilless_heated_applied": (10000, 10), "drainage_reused": (85, 100)}
    for r in t.dropna(subset=["low"]).itertuples():
        if r.key in derived:
            total, scale = derived[r.key]
            assert np.isclose(r.low, total / scale) and r.low == r.high, r.key
        else:
            assert {r.low, r.high} <= numbers(r.quote), (r.key, numbers(r.quote))
    assert "sólo se obtuvieron 10 mm de drenaje" in page_text("cajamar-ual-tomato-soil", 1) and {178.0, 69.0} <= numbers("were 178, 69 and 145")
    assert norm("Eau : 10 001 m³/ha en situation de recyclage") not in page_text("reussir-2024-serres-energies", 1)          # one digit changed
    assert norm("Outre les fortes teneurs en nitrate (1955 mg/l)") not in page_text("brgm-rp-52745-fr", 26)                   # right words, wrong page
    print(f"  1. {len(t)} quotes on their pages, their figures in them; 2 negative controls")


def test_balance_by_hand():
    table = pd.DataFrame([("made-up", "low", 500.0, 100.0), ("made-up", "high", 800.0, 0.0)], columns=["kind", "level", "applied", "drained"])
    e = G.effects({(100, "x"): 150.0}, 600.0, table)                  # 150 mm below the grove, 600 mm of rain; 1 mm on 1 ha = 10 m³
    got = {(r.level, r.leak, r.water, r.roof): (r.rain, r.pumping, r.drainage, r.total) for r in e.itertuples()}
    assert len(e) == 8 + 4                                            # no drainage: no second case for the leak
    assert got["low", 1, "well", "lost"] == (-1500, -5000, 1000, -5500) and got["low", 0, "well", "lost"] == (-1500, -5000, 0, -6500)
    assert got["low", 1, "canal", "kept"] == (4500, 0, 1000, 5500) and got["high", 0, "well", "kept"] == (4500, -8000, 0, -3500)
    s = G.summary(e).set_index(["water", "roof"])
    assert (s.loc[("well", "lost"), ["low", "high"]] == [-9500, -5500]).all() and s.loc[("well", "lost"), "direction"] == "loss"
    assert s.loc[("canal", "lost"), "direction"] == "loss" and s.loc[("canal", "kept"), "direction"] == "gain" and s.loc[("well", "kept"), "direction"] == "depends"
    assert [G.direction(*x) for x in ((-1, 1), (0, 5), (-5, 0), (1, 2), (-2, -1))] == ["depends", "depends", "depends", "gain", "loss"]
    print("  2. the balance of one hectare, by hand, in the four cases")


def test_figures_to_years():
    k = G.kinds().set_index(["kind", "level"])
    assert k.loc[("soil-grown", "low")].tolist() == [2 * (170 + 58), 116] and k.loc[("soil-grown", "high")].tolist() == [170 + 371 + 2 * 126, 252]
    assert k.loc[("soilless", "low")].tolist() == [316 + 526, 76 + 201] and k.loc[("soilless", "high")].tolist() == [1000, 0]
    n = G.nitrogen()
    assert n["high"].round(1).tolist() == [47.0, 406.0, 614.0, 92.1] and n["low"].round(2).tolist() == [0.0, 172.0, 247.0, 37.05]
    # 1 kg of nitrogen is 4.427 kg of nitrate; in how many m³ is that 50 g/m³?
    assert np.isclose(G.DILUTION, 4426.8 / 50, atol=0.01)
    ref = (3800, 6700)
    assert [G.water_level(*x, ref) for x in ((0, 0), (0, 100), (3799, 3799), (3799, 3800), (6700, 9000), (6701, 9000))] == ["none", "low", "low", "high", "high", "very high"]
    print("  3. yearly figures, nitrogen, dilution and water levels as written in the rule")


def test_real_data():
    towns = G.units()
    p = G.mapped(towns)
    every = GH.load()
    assert len(towns) == 78 and len(p) == len(p.drop_duplicates("roof")) <= len(every) and every["etat_de_l_objet"].eq("En service").all()
    inside = every.representative_point().within(towns.union_all()).sum()
    assert len(p) == inside, (len(p), inside)
    parcels = G.olive_parcels(G.OLIVE_YEAR, towns)
    t = G.by_commune(p, towns, parcels)
    assert np.isclose(t["roof_m2"].sum(), p["m2"].sum()) and np.isclose(t["olive_m2"].sum(), parcels.area.sum()) and t["greenhouses"].sum() == len(p) and (t["roof_on_outcrop_m2"] <= t["roof_m2"] + 1e-6).all()
    stored = pd.read_parquet(G.OUT_MAP).set_index("insee").loc[t.index]
    assert np.allclose(stored[["greenhouses", "roof_m2", "olive_m2", "lost_m3_100"]].astype(float), t[["greenhouses", "roof_m2", "olive_m2", "lost_m3_100"]].astype(float))
    perc, rain = G.olive_grove(parcels)
    e = pd.read_parquet(G.OUT)
    assert np.isclose(e["total"], G.effects(perc, rain)["total"]).all()
    assert perc[(100, "fao56")] > perc[(150, "fao56")] > perc[(200, "fao56")] > 0 and max(perc.values()) < rain            # a deeper soil lets less through
    u = pd.read_parquet(G.OUT_PROFILES).set_index("land use")
    assert u["water_level"].to_dict() | {} == {"olive grove": "none", "soil-grown": "high", "soilless": "very high", **{c: "high" for c in u.index[u["crop"]]}}
    assert u["fertiliser"].iloc[:3].tolist() == ["depends", "yes", "yes"]
    print(f"  4. {len(p):,} greenhouses counted once, areas add up; stored tables = the code")


def test_olive_parcels_with_a_greenhouse():
    """The count of 2015 and of 2025 again, with an overlay instead of a tree."""
    towns, roofs = G.units(), gpd.GeoDataFrame(geometry=[GH.load().union_all()], crs=2154)
    h = G.olive_history(towns, GH.load().geometry.to_numpy()).set_index("year")
    for year in (2015, 2025):
        o = G.olive_parcels(year, towns)
        cut = gpd.overlay(o[["geometry"]].assign(i=range(len(o))), roofs, how="intersection", keep_geom_type=True)
        assert int((cut.assign(a=cut.area).groupby("i")["a"].sum() >= G.MIN_GREENHOUSE_M2).sum()) == h.loc[year, "with_greenhouse"], year
    text = (ROOT / "docs" / "results_greenhouse.md").read_text()
    assert f"At most {h['with_greenhouse'].max()} olive parcels" in text and (INTERIM / "greenhouse_communes.parquet").exists()
    print("  5. olive parcels that hold a greenhouse: same count with an overlay")


if __name__ == "__main__":
    test_quotes()
    test_balance_by_hand()
    test_figures_to_years()
    test_real_data()
    test_olive_parcels_with_a_greenhouse()
    print("test_greenhouse: all checks passed")
