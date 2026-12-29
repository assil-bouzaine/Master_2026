"""Checks of the warning sheet (plan v3 §9 item 22): the stored forecast, the choice of the wells, the facts against their sources, the words, and the check of spring.

    PYTHONIOENCODING=utf-8 PFE_DATASET=v5 PFE_DATASET_DIR=data/processed/dataset_v5c_post_2026-12-27 PFE_RESULTS=results/_warning_v5c .venv/bin/python -m tests.test_warning_sheet
"""
import os

os.environ.setdefault("PFE_DATASET_DIR", "data/processed/dataset_v5c_post_2026-12-27")          # the dataset of record; scripts/run_tests.py gives only PFE_DATASET
os.environ.setdefault("PFE_RESULTS", "results/_warning_v5c")

import copy  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from collections import Counter  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.analysis import hydro_errors as HE  # noqa: E402
from src.config import DATASET_DIR, INTERIM, RAW, ROOT  # noqa: E402
from src.explain import warning_forecast as F  # noqa: E402
from src.explain import warning_page as P  # noqa: E402
from src.explain import warning_sheet as S  # noqa: E402

FROZEN = {"forecast": "1013a87c5e1d69a1c56113fe73b4721282a0370c2f72c88f54af34f5468765e4", "benchmark": "9ffcecd8cdebac653ec5"}
SHEETS = {f.stem.removeprefix("facts_"): json.loads(f.read_text(encoding="utf-8")) for f in sorted(S.OUT.glob("facts_2026-12-20_*.json"))}


def test_the_stored_forecast_has_not_changed():
    for name, start in FROZEN.items():
        assert hashlib.sha256((F.OUT / f"{name}_2026-12-20.csv").read_bytes()).hexdigest().startswith(start), name
    tag, fc, bench, _ = F.stored("2026-12-20")
    assert fc["code_bss"].nunique() == 33 and fc.groupby("code_bss").size().eq(12).all() and fc["week"].max() == pd.Timestamp("2027-03-14")
    left_out = set(fc["code_bss"]) - set(bench["code_bss"])
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet").dropna(subset=["head"])
    last = heads[heads["code_bss"].isin(fc["code_bss"])].groupby("code_bss")["week"].max()
    assert left_out == set(last.index[last < pd.Timestamp(tag) - pd.Timedelta(weeks=26)]) == {"10795X0068/S107"}


def test_the_rule_chooses_the_wells():
    b = pd.DataFrame({"group": ["Pliocene multilayer"] * 4 + ["karst"], "class_march": [0, 0, 0, 3, 0], "sgi_march": [-2.0, -1.5, -1.5, 0.1, -2.5], "below_limit_sd": [1.0, 0.2, 0.6, 0, 2], "validation_nse": [-0.1, 0.3, 0.1, 0.9, 0.9]}, index=list("ABCDE"))
    assert S.chosen(b) == "C", "the lowest index among the Pliocene wells the model explains; a tie goes to the well farthest below its limit"
    assert S.chosen(b.assign(group="karst")) == "E" and S.chosen(b.assign(validation_nse=[-1, -1, -1, 1, 0.9])) == "E", "no Pliocene well qualifies: all core wells"
    assert S.chosen(b.assign(class_march=3)) is None, "no low level, no warning"
    assert S.wells_of_the_sheets(S.issue_week()) == ["10906X0038/C2-2", "10915X0255/F2N3"] and {x["code"] for x in SHEETS.values()} == {"10906X0038/C2-2", "10915X0255/F2N3"}


def test_the_facts_come_from_their_sources():
    heads = pd.read_parquet(DATASET_DIR / "heads_weekly.parquet")
    pumps = pd.read_parquet(DATASET_DIR / "pumping_weekly.parquet", columns=["code_ouvrage", "usage", "week", "volume_m3"]).query("week.dt.year == 2024")
    edges = pd.read_parquet(ROOT / "data/processed/kg/export_v5_main/edges_D.parquet")
    for x in SHEETS.values():
        s = heads[heads["code_bss"] == x["code"]].set_index("week")["head"]
        assert abs(s[pd.Timestamp("2026-12-20")] - x["level_now"]) < 1e-9
        march = s[(s.index.month == 3) & (s.index.year <= 2019)].groupby(lambda t: t.year).mean().dropna()
        assert (len(march), march.index.min()) == (x["years"], x["first_year"]) and abs(march.median() - x["usual_then"]) < 1e-9 and (march < x["forecast"]).sum() == x["years_lower"]
        near = edges[(edges["dst"] == x["code"]) & edges["relation"].isin(["pumping", "pumping_unattributed"])]["src"]
        total = pumps[pumps["code_ouvrage"].isin(near) & pumps["usage"].isin(["drinking water", "irrigation"])]["volume_m3"].sum()
        assert abs(total - sum(v["m3"] for use in x["pumps"].values() for v in use.values())) < 1
        zones = json.loads((RAW / "vigieau" / "now" / x["restrictions"]["date"] / f"{x['insee']}.json").read_text(encoding="utf-8"))
        assert {z["niveauGravite"] for z in zones if z["type"] == "SOU"} == {{1: "vigilance", 2: "alerte", 3: "alerte_renforcee", 4: "crise"}[x["restrictions"]["SOU"]["level"]]}
        crops = pd.read_parquet(INTERIM / "crop_change_communes.parquet").query("aquifer == 'Pliocene' and name == @x['town']").iloc[0]
        assert np.allclose(x["crop_m3"], [crops["low"], crops["high"]])
        refs = HE.references(HE.masked_heads(heads))
        assert x["explained"] == (S.class_of(x["model_now"], x["code"], 12, refs) <= 1)


def numbers(text):
    """The numbers a reader sees, whatever the language: 4,5 and 4.5 are one, 29 000 and 29,000 too, and an aquifer or well name is not a number."""
    text = re.sub(r"F2N3|C2-2|m³|Chronos-2", " ", text).replace("−", "-")
    text = re.sub(r"(?<=\d)[ ,](?=\d{3}(\D|$))(?<![,.]\d )", "", text)
    return Counter(re.sub(r"(?<=\d),(?=\d)", ".", text) and re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", ".", text)))


def test_both_languages_say_the_same_numbers():
    for name, x in SHEETS.items():
        fr, en = (numbers(P.visible(P.page(x, lang, ""))) for lang in ("fr", "en"))
        assert fr == en and sum(fr.values()) > 60, (name, fr - en, en - fr)


def test_the_stored_pages_are_the_facts_rendered():
    for name, x in SHEETS.items():
        for lang, other in (("fr", "en"), ("en", "fr")):
            page = (S.OUT / f"{name}_{lang}.html").read_text(encoding="utf-8")
            assert page == P.page(x, lang, f"{name}_{other}.html"), f"{name}_{lang}.html was edited by hand or not written again"
            assert "http" not in re.sub(r"http://www.w3.org/\S+", "", page) and "<script" not in page, "a page that needs no network"
            assert ("not an official warning" if lang == "en" else "pas un avis officiel") in P.visible(page)


def test_no_cause_without_evidence():
    x = next(v for v in SHEETS.values() if v["explained"])
    say = lambda y: " ".join(f"{a} {b}" for a, b in P.say(y, "en")["why"]).replace("\u00a0", " ")  # noqa: E731
    assert "6 cm of the lowering" in say(x) and "table" in P.say(x, "en")
    held = copy.deepcopy(x)
    held["causes"]["recharge"]["status"] = "withheld"
    assert "of the lowering" not in say(held), "a withheld statement is not printed"
    lost = copy.deepcopy(x) | {"explained": False}
    assert "gives no cause" in say(lost) and "of the lowering" not in say(lost) and "table" not in P.say(lost, "en"), "a model that misses the level gives neither causes nor answers"
    unsure = copy.deepcopy(x)
    unsure["odds"]["recovery"] = 0.4
    assert "may stay low" in P.say(unsure, "en")["title"] and "pourrait rester basse" in P.say(unsure, "fr")["title"], "under one chance in two, the title does not say likely"


def test_the_words_of_dates_and_effects():
    assert [P.until(d, "fr") for d in ("2027-03-07", "2027-03-14", "2027-03-28")] == ["jusqu’à début mars", "jusqu’à la mi-mars", "jusqu’à fin mars"] and P.until("2027-04-11", "en") == "until mid-April"
    assert P.river("La Têt [partielle] à Perpignan [Pont-Joffre]", "en") == "the Têt at Perpignan" and P.river("L'Agly à Estagel [Mas de Jau]", "fr") == "l'Agly à Estagel"
    assert [P.effect(v, "en").replace("\u00a0", " ") for v in (0.0301, 0.0011, -0.021)] == ["+3 cm", "under 1 cm", "−2 cm"]
    assert P.gap(1.338, "fr", 5).replace("\u00a0", " ") == "1,35 m" and P.gap(0.44, "en", 5).replace("\u00a0", " ") == "45 cm"


def test_the_restrictions_of_the_day():
    import tempfile
    from pathlib import Path
    from unittest.mock import patch

    from src.ingest import vigieau_now as V
    order = {"dateDebutValidite": "2026-12-04T00:00:00.000Z", "dateFinValidite": "2027-01-31T00:00:00.000Z"}
    zones = [{"type": "SOU", "nom": "a", "niveauGravite": "vigilance", "arrete": order}, {"type": "SOU", "nom": "b", "niveauGravite": "crise", "arrete": order}, {"type": "AEP", "nom": "c", "niveauGravite": "alerte", "arrete": order}]
    with tempfile.TemporaryDirectory() as d, patch.object(V, "RAW", Path(d)):
        folder = Path(d) / "vigieau" / "now" / "2020-01-01"
        folder.mkdir(parents=True)
        (folder / "x.json").write_text(json.dumps(zones), encoding="utf-8")
        s = V.state("x", "2020-01-01")
        assert s["SOU"] == {"level": 4, "zone": "b", "since": "2026-12-04", "until": "2027-01-31"} and s["AEP"]["level"] == 2 and "SUP" not in s, "the highest level of a resource, as VigiEau does"
        (folder / "y.json").write_text(json.dumps([zones[0] | {"type": "NEW"}]), encoding="utf-8")
        for insee, error in (("y", ValueError), ("z", FileNotFoundError)):          # an unknown resource; a past day that was not fetched then
            try:
                V.state(insee, "2020-01-01")
            except error:
                continue
            raise AssertionError(insee)


def test_the_spring_check_on_made_up_levels():
    weeks = pd.date_range("2026-12-27", periods=12, freq="7D")
    fc = pd.DataFrame({"code_bss": "W", "week": weeks, "horizon": range(1, 13), "level": 10.0, "low": np.nan, "high": np.nan})
    fc.loc[fc["horizon"].isin([4, 12]), ["low", "high"]] = [9.5, 10.5]
    refs = {("W", 3): np.linspace(10.5, 13.4, 30)}
    bench, heads = fc[["code_bss", "week", "horizon"]].assign(level=12.0), fc[["code_bss", "week"]].assign(head=10.1)
    s = F.score(fc, bench, heads, refs)
    assert np.allclose(s.loc["W", ["rmse", "rmse_persistence", "bias"]].astype(float), [0.1, 1.9, -0.1]) and tuple(s.loc["W", ["in_bars", "bars"]]) == (2, 2)
    out = F.summary(s)
    assert out["low_forecast"] == {"caught": 1, "missed": 0, "wrong": 0, "wells": 1} and out["low_persistence"] == {"caught": 0, "missed": 1, "wrong": 0, "wells": 1} and out["wells_better"] == 1
    high = F.summary(F.score(fc, bench, heads.assign(head=13.0), refs))
    assert high["low_forecast"]["wrong"] == 1 and high["in_bars"] == 0
    assert F.score(fc, bench, heads.iloc[:7], refs).empty, "seven weeks of twelve are not enough"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("pass", name)
