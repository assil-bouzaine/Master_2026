"""CQ9 dated drought-restriction context facts of the knowledge graph, added by src.kg.build_kg (v5 only).

Implements CQ9 (docs/competency_questions.md §4, CQ9; docs/analysis_plan.md §7):
instantiates VigiEau commune-level drought restriction periods and département-level prefectural
restriction orders as explanation context:

  communes              the administrative areas (``lulcw:AdministrativeArea``) of the 65 dataset
                        wells only (from ``data/raw/hubeau/stations_66.parquet``
                        ``code_commune_insee``), linked to each well via
                        ``lulcw:inAdministrativeArea`` and identified by ``lulcw:inseeCommuneCode``
                        (FR profile, sub-property of ``lulcw:registerCode``).
  restriction periods   the daily series of ``data/interim/vigieau_communes_66.parquet`` compressed
                        into maximal contiguous runs of days with the same non-zero level (1–4) per
                        commune and resource type (``SUP`` surface water, ``SOU`` groundwater,
                        ``AEP`` drinking-water supply), each timed by an OWL-Time interval
                        (``sosa:phenomenonTime``, start inclusive, end exclusive, day precision).
                        Only non-zero runs are stored; zero inside the release's absence coverage
                        (``2012-01-01`` to ``2026-11-26``) means "no applicable restriction", while
                        days before ``2012-01-01`` (before the VigiEau order files start) or after
                        the snapshot date are outside coverage and answer ``unknown``, never "none".
  restriction orders    the département-66 orders from ``data/raw/vigieau/arretes*.csv`` as
                        ``lulcw:RestrictionOrder`` individuals carrying their VigiEau ID, official
                        order number, effective dates, signed date, status, resource types and
                        verbatim listed alert-zone names as literals. Authoritative alert-zone
                        geometries are not available, so an order is NEVER linked to a commune:
                        CQ9 queries surface overlapping département orders of the same resource
                        type only as ``candidate_orders``.

NEVER A MODEL INPUT (docs/analysis_plan.md §7): groundwater restriction orders are triggered by the
very piezometers the models predict. These facts exist strictly as explanation and validation
context for CQ9.
"""
import json
import re
from pathlib import Path

import pandas as pd
from rdflib import Literal
from rdflib.namespace import RDFS, XSD

from src.config import DEPARTEMENT, INTERIM, RAW, ROOT
from src.ingest.vigieau_communes import SNAPSHOT as VIGIEAU_COMMUNES_SNAPSHOT
from src.ingest.vigieau_communes import TYPES as RESOURCE_TYPES

COMMUNES_PARQUET = INTERIM / f"vigieau_communes_{DEPARTEMENT}.parquet"
ARRETES_DIR = RAW / "vigieau"
STATIONS_PARQUET = RAW / "hubeau" / "stations_66.parquet"
# VigiEau order CSVs start in 2012; pre-2012 rows in historique-communes are all zero and do not
# evidence absence of restriction.
ABSENCE_COVERAGE_START = "2012-01-01"
ABSENCE_COVERAGE_END = VIGIEAU_COMMUNES_SNAPSHOT

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def _clean_text(value):
    """Strip C0/C1 control characters from raw CSV strings if any."""
    if not isinstance(value, str):
        return ""
    return _CONTROL_RE.sub("", value).strip()


def _parse_zone_list(raw_val):
    """Parse VigiEau zones_alerte.* column: JSON array (multi-zone order), single string (one-zone
    order, as in 2016-2020 CSVs), or NaN/empty (lifting order with no zones)."""
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return []
    s = str(raw_val).strip()
    if not s:
        return []
    if s.startswith("["):
        try:
            vals = json.loads(s)
            if isinstance(vals, list):
                return [_clean_text(str(x)) for x in vals if x is not None and str(x).strip()]
        except ValueError:
            pass
    return [_clean_text(s)]


def compress_runs(communes_df, commune_codes, start_date=ABSENCE_COVERAGE_START, end_date=ABSENCE_COVERAGE_END):
    """Compress daily commune restriction levels into maximal contiguous non-zero runs.

    Returns a DataFrame with columns:
        commune, name, resource, level, start_date, end_date_excl
    where `start_date` is inclusive and `end_date_excl` is exclusive (day after the last day of
    the run), both ISO YYYY-MM-DD strings.
    """
    codes = set(commune_codes)
    sub = communes_df[communes_df["commune"].isin(codes)].copy()
    sub["date"] = pd.to_datetime(sub["date"])
    t0 = pd.Timestamp(start_date)
    t1 = pd.Timestamp(end_date)
    sub = sub[sub["date"].between(t0, t1)].sort_values(["commune", "date"])

    rows = []
    for commune, grp in sub.groupby("commune", sort=True):
        name = _clean_text(str(grp["name"].iloc[0]))
        dates = grp["date"].tolist()
        for rtype in RESOURCE_TYPES:
            levels = grp[rtype].astype(int).tolist()
            run_level = 0
            run_start = None
            prev_day = None
            for day, lv in zip(dates, levels):
                contiguous = prev_day is not None and (day - prev_day).days == 1
                if lv == run_level and (lv == 0 or contiguous):
                    prev_day = day
                    continue
                if run_level > 0:
                    rows.append({
                        "commune": str(commune),
                        "name": name,
                        "resource": rtype,
                        "level": int(run_level),
                        "start_date": run_start.date().isoformat(),
                        "end_date_excl": (prev_day + pd.Timedelta(days=1)).date().isoformat(),
                    })
                run_level = lv
                run_start = day if lv > 0 else None
                prev_day = day
            if run_level > 0:
                rows.append({
                    "commune": str(commune),
                    "name": name,
                    "resource": rtype,
                    "level": int(run_level),
                    "start_date": run_start.date().isoformat(),
                    "end_date_excl": (prev_day + pd.Timedelta(days=1)).date().isoformat(),
                })
    return pd.DataFrame(
        rows,
        columns=["commune", "name", "resource", "level", "start_date", "end_date_excl"],
    )


def load_orders(arretes_dir=ARRETES_DIR, dept=DEPARTEMENT):
    """Load unique département restriction orders from raw VigiEau CSVs.

    Returns `(orders_list, skipped_invalid_dates)` where each item in `orders_list` is a dict
    with keys: id, numero, date_debut, date_fin, date_signature, statut, departement, resources,
    zone_names. Orders abrogated before taking effect (`date_debut > date_fin`, e.g. id=34658)
    are excluded and counted in `skipped_invalid_dates`.
    """
    files = sorted(Path(arretes_dir).glob("arretes*.csv"))
    parts = []
    for f in files:
        df = pd.read_csv(f, dtype=str)
        sub = df[df["departement"] == str(dept)].copy()
        if not sub.empty:
            parts.append(sub)
    if not parts:
        return [], 0

    all_df = pd.concat(parts, ignore_index=True).drop_duplicates("id", keep="last")
    all_df = all_df.sort_values(["date_debut", "id"])

    orders = []
    skipped = 0
    for _, r in all_df.iterrows():
        oid = _clean_text(r.get("id"))
        d0 = _clean_text(r.get("date_debut"))
        d1 = _clean_text(r.get("date_fin"))
        if not oid or not d0 or not d1:
            skipped += 1
            continue
        if d0 > d1:
            # Order abrogated before its effective start date (never in force, e.g. id=34658).
            skipped += 1
            continue
        rtypes = [t for t in _parse_zone_list(r.get("zones_alerte.type")) if t in RESOURCE_TYPES]
        # Since April 2024 VigiEau orders apply the max SUP/SOU gravity to drinking water (AEP)
        # when ressource_aep_communique is populated (e.g. 'max'), without separate AEP zone rows.
        aep_comm = _clean_text(r.get("ressource_aep_communique"))
        if aep_comm and "AEP" not in rtypes and rtypes:
            rtypes.append("AEP")
        resources = sorted(set(rtypes))
        zone_names = sorted(set(_parse_zone_list(r.get("zones_alerte.nom"))))
        orders.append({
            "id": oid,
            "numero": _clean_text(r.get("numero")),
            "date_debut": d0,
            "date_fin": d1,
            "date_signature": _clean_text(r.get("date_signature")),
            "statut": _clean_text(r.get("statut")),
            "departement": str(dept),
            "resources": resources,
            "zone_names": zone_names,
        })
    return orders, skipped


def add(
    kg,
    rel,
    wells,
    versions,
    communes_df=None,
    stations_df=None,
    orders=None,
    skipped_orders=0,
    coverage_start=ABSENCE_COVERAGE_START,
    coverage_end=ABSENCE_COVERAGE_END,
):
    """Add CQ9 communes, restriction periods and département candidate orders to the KG
    (called once from src.kg.build_kg for v5 only); returns summary counts.
    """
    from src.kg.build_kg import L, PROV, SOSA, TIME, file_date, iri

    before = len(kg.g)
    if communes_df is None:
        communes_df = pd.read_parquet(COMMUNES_PARQUET)
    if stations_df is None:
        stations_df = pd.read_parquet(
            STATIONS_PARQUET, columns=["code_bss", "code_commune_insee", "nom_commune"]
        )
    if orders is None:
        orders, skipped_orders = load_orders(ARRETES_DIR, DEPARTEMENT)

    resource_iri = {
        "SUP": L.SurfaceWaterResource,
        "SOU": L.GroundwaterResource,
        "AEP": L.DrinkingWaterSupplyResource,
    }
    level_iri = {
        1: L.VigilanceLevel,
        2: L.AlertLevel,
        3: L.ReinforcedAlertLevel,
        4: L.CrisisLevel,
    }

    # Data releases with explicit absence-coverage statements
    r_communes = kg.node(
        iri("release", f"vigieau-communes-{DEPARTEMENT}"),
        L.DataRelease,
        f"VigiEau daily commune drought-restriction history, département {DEPARTEMENT} ({coverage_end})",
        "en",
    )
    kg.add(r_communes, L.retrievalDate, Literal(coverage_end, datatype=XSD.date))
    kg.add(r_communes, L.absenceCoverageStart, Literal(coverage_start, datatype=XSD.date))
    kg.add(r_communes, L.absenceCoverageEnd, Literal(coverage_end, datatype=XSD.date))
    kg.add(r_communes, RDFS.comment, Literal(
        f"Source: data.gouv.fr VigiEau Historique Communes ({coverage_end}), tidied in "
        f"{COMMUNES_PARQUET.relative_to(ROOT)}. Absence of a restriction period evidences 'no "
        f"applicable restriction' ONLY inside [{coverage_start}, {coverage_end}] (the order files "
        f"start in 2012, so pre-2012 days are outside coverage). Never a model input "
        f"(docs/analysis_plan.md §7).",
        lang="en",
    ))
    rel["vigieau-communes"] = r_communes

    arretes_files = sorted(ARRETES_DIR.glob("arretes*.csv"))
    arretes_date = file_date(arretes_files[-1]) if arretes_files else coverage_end
    r_orders = kg.node(
        iri("release", f"vigieau-arretes-{DEPARTEMENT}"),
        L.DataRelease,
        f"VigiEau prefectural drought-restriction orders, département {DEPARTEMENT}",
        "en",
    )
    kg.add(r_orders, L.retrievalDate, Literal(arretes_date, datatype=XSD.date))
    kg.add(r_orders, L.absenceCoverageStart, Literal(coverage_start, datatype=XSD.date))
    kg.add(r_orders, L.absenceCoverageEnd, Literal(arretes_date, datatype=XSD.date))
    kg.add(r_orders, RDFS.comment, Literal(
        f"Source: data.gouv.fr VigiEau Arrêtés CSVs in {ARRETES_DIR.relative_to(ROOT)}. "
        f"Orders list alert-zone names as literals only (zone geometries are unavailable) and are "
        f"never linked to communes; candidate order context only, never a model input.",
        lang="en",
    ))
    rel["vigieau-arretes"] = r_orders

    # Map the 65 dataset wells to their communes (and emit ONLY those communes)
    st_map = stations_df.set_index("code_bss")
    key_of = {
        w.code_bss: (w.bss_id if isinstance(w.bss_id, str) and w.bss_id else w.code_bss)
        for w in wells.itertuples(index=False)
    }
    vc_names = communes_df.groupby("commune")["name"].first().to_dict() if not communes_df.empty else {}

    well_communes = {}
    wells_without_commune = 0
    for code_bss, key in key_of.items():
        if code_bss in st_map.index:
            insee = st_map.loc[code_bss, "code_commune_insee"]
            nom = st_map.loc[code_bss, "nom_commune"]
        else:
            insee, nom = None, None
        if isinstance(insee, str) and insee.strip():
            insee = insee.strip()
            label_fr = _clean_text(vc_names.get(insee) or (nom if isinstance(nom, str) else insee))
            area = iri("commune", insee)
            if insee not in well_communes:
                kg.node(area, L.AdministrativeArea, label_fr, "fr")
                kg.add(area, L.inseeCommuneCode, Literal(insee))
                kg.add(area, L.inRelease, r_communes)
                well_communes[insee] = area
            kg.add(iri("piezometer", key), L.inAdministrativeArea, area)
        else:
            wells_without_commune += 1

    # Compress daily commune levels into maximal non-zero runs inside coverage
    runs = compress_runs(communes_df, well_communes.keys(), start_date=coverage_start, end_date=coverage_end)
    periods_by_resource = {t: 0 for t in RESOURCE_TYPES}
    for r in runs.itertuples(index=False):
        p_node = kg.node(
            iri("restriction-period", r.commune, r.resource.lower(), r.start_date, r.end_date_excl),
            L.RestrictionPeriod,
        )
        kg.add(p_node, L.restrictedArea, well_communes[r.commune])
        kg.add(p_node, L.restrictedResource, resource_iri[r.resource])
        kg.add(p_node, L.restrictionLevel, level_iri[int(r.level)])
        iv = kg.node(iri("interval", "day-span", r.start_date, r.end_date_excl), TIME.ProperInterval)
        for pred, day in ((TIME.hasBeginning, r.start_date), (TIME.hasEnd, r.end_date_excl)):
            inst = kg.node(iri("instant", day), TIME.Instant)
            kg.add(inst, TIME.inXSDDate, Literal(day, datatype=XSD.date))
            kg.add(iv, pred, inst)
        kg.add(p_node, SOSA.phenomenonTime, iv)
        kg.add(p_node, L.inRelease, r_communes)
        periods_by_resource[r.resource] += 1

    # Département restriction orders (context only, NEVER linked to any commune)
    for o in orders:
        o_node = kg.node(
            iri("restriction-order", o["id"]),
            L.RestrictionOrder,
            f"Arrêté {o['numero']} ({o['date_debut']} – {o['date_fin']})",
            "fr",
        )
        kg.add(o_node, L.vigieauOrderId, Literal(o["id"]))
        kg.add(o_node, L.sourceIdentifier, Literal(o["id"]))
        if o["numero"]:
            kg.add(o_node, L.orderNumber, Literal(o["numero"]))
        kg.add(o_node, L.periodStart, Literal(o["date_debut"], datatype=XSD.date))
        kg.add(o_node, L.periodEnd, Literal(o["date_fin"], datatype=XSD.date))
        if o["date_signature"]:
            kg.add(o_node, L.signedDate, Literal(o["date_signature"], datatype=XSD.date))
        if o["statut"]:
            kg.add(o_node, L.orderStatus, Literal(o["statut"]))
        kg.add(o_node, L.administrativeJurisdiction, Literal(o["departement"]))
        for rtype in o["resources"]:
            kg.add(o_node, L.restrictedResource, resource_iri[rtype])
        for zname in o["zone_names"]:
            kg.add(o_node, L.listedAlertZoneName, Literal(zname))
        kg.add(o_node, L.inRelease, r_orders)

    triples_added = len(kg.g) - before
    total_periods = sum(periods_by_resource.values())
    print(
        f"restrictions (CQ9): added {triples_added} triples "
        f"({len(well_communes)} communes for {len(key_of) - wells_without_commune}/{len(key_of)} wells, "
        f"{total_periods} periods {periods_by_resource}, {len(orders)} orders, "
        f"{skipped_orders} skipped invalid-date orders; coverage {coverage_start}..{coverage_end})"
    )
    return {
        "communes": len(well_communes),
        "wells_with_commune": len(key_of) - wells_without_commune,
        "wells_without_commune": wells_without_commune,
        "restriction_periods": total_periods,
        "restriction_periods_by_resource": periods_by_resource,
        "restriction_orders": len(orders),
        "skipped_orders": skipped_orders,
        "absence_coverage_start": coverage_start,
        "absence_coverage_end": coverage_end,
        "triples_added": triples_added,
    }
