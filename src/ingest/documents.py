"""Documents cited as evidence in the knowledge graph (CQ5 river exchange, CQ6 canal return flow) and in the
final plan's steps 7 and 8 (official volumes and maps of the groundwater plan, irrigation methods), kept as dated local copies so that every curated statement points at the exact file it was read from.

    python -m src.ingest.documents      # downloads the missing ones; later runs only check them
    python -m src.ingest.documents KEY ...   # only these

Each document is stored once under data/raw/documents/<key>.<pdf|html> with its URL, retrieval date,
size and md5 in documents.json. The statements taken from them live in configs/exchange_evidence.csv,
with the printed page and a short quote (tests/test_exchange_evidence.py finds every quote on its page);
the PDFs are read only with pdftotext and the web page as text, never executed.

Interrupted runs (Codex review of 2026-11-06, S2): a file is written under a temporary name and
renamed when complete, and the index is saved after each document, so a failure leaves only complete
files that the index describes. A stored copy without an index entry (an index lost or written by
an older version of this script) gets no guessed date: it is fetched again and compared, and
recorded with the date of that fetch and a note; a copy that differs from the source is refused
(delete it to replace it). Tested by tests/test_documents.py.
"""
import hashlib
import json
import sys
from datetime import date

from src.config import RAW
from src.web import TIMEOUT, make_session

OUT = RAW / "documents"
DREAL = "https://www.occitanie.developpement-durable.gouv.fr/IMG/pdf"
DOCS = {
    "brgm-rp-71486-fr": {
        "url": "https://infoterre.brgm.fr/rapports/RP-71486-FR.pdf",
        "title": "Ladouche B., Caballero Y. (2022). Flux d'eau entre canaux d'irrigation, cours d'eau "
                 "et nappes d'eau souterraine du BV de la Têt, amont de Perpignan. Rapport final, "
                 "BRGM/RP-71486-FR, Production #11b du projet Dem'Eaux Roussillon."},
    "sierm-frdg351": {
        "url": "https://www.rhone-mediterranee.eaufrance.fr/sites/sierm/files/underground_waterbody/FRDG351.pdf",
        "title": "Agence de l'eau Rhône Méditerranée Corse, fiche de caractérisation de la masse "
                 "d'eau souterraine FRDG351 'Alluvions quaternaires du Roussillon', état des "
                 "connaissances 2021 (printed 01/12/2021)."},
    "smnpr-fonctionnement-des-nappes": {
        "url": "https://nappes-roussillon.fr/en-pratique/fonctionnement-des-nappes/",
        "kind": "html",
        "title": "Syndicat mixte pour la protection et la gestion des nappes souterraines de la plaine du "
                 "Roussillon (SMNPR), 'Présentation des nappes' (web page; first read 2026-10-27, stored "
                 "2026-11-06)."},
    "sierm-frdg243": {
        "url": "https://www.rhone-mediterranee.eaufrance.fr/sites/sierm/files/underground_waterbody/FRDG243.pdf",
        "title": "Agence de l'eau Rhône Méditerranée Corse, fiche de caractérisation de la masse "
                 "d'eau souterraine FRDG243 'Multicouche pliocène du Roussillon', état des "
                 "connaissances 2021 (printed 01/12/2021)."},
    # final plan steps 7 and 8: farm pumping per management unit, recharge zones, irrigation methods
    "sage-nappes-roussillon-pagd-2020": {
        "url": "https://www.pyrenees-orientales.gouv.fr/index.php/contenu/telechargement/28693/208170/file/"
               "2020_02_13_PAGD_final_sage_nappes.pdf",
        "title": "Commission locale de l'eau des nappes de la plaine du Roussillon, SAGE des nappes de la plaine du "
                 "Roussillon, Plan d'aménagement et de gestion durable, 13 February 2020."},
    "sage-nappes-roussillon-atlas-2020": {
        "url": "https://www.pyrenees-orientales.gouv.fr/index.php/contenu/telechargement/28695/208178/file/"
               "2020_02_13_atlas_cartographique_final_sage_nappes.pdf",
        "title": "Commission locale de l'eau des nappes de la plaine du Roussillon, SAGE des nappes de la plaine du "
                 "Roussillon, Atlas cartographique, 13 February 2020."},
    "pgre-nappes-pliocene-roussillon": {
        "url": "https://www.rhone-mediterranee.eaufrance.fr/sites/sierm/files/content/2020-02/"
               "PGRE_valide_VF_nappesdiffusion_pref_2.pdf",
        "title": "Syndicat mixte pour la protection et la gestion des nappes souterraines de la plaine du Roussillon "
                 "(SMNPR), Plan de gestion de la ressource en eau des nappes Pliocène de la plaine du Roussillon, July 2019."},
    "draaf-occitanie-profil-irrigation-66-2024": {
        "url": "https://draaf.occitanie.agriculture.gouv.fr/IMG/pdf/pam_po.pdf",
        "title": "DRAAF Occitanie (Sriset), Plan Agriculture Climat Méditerranée, Département des Pyrénées-Orientales, "
                 "contexte agricole, working document, August 2024. Its 2020 hectares are about twice the census's; only its "
                 "percentages are used."},
    # plan v3 §9 item 23: greenhouses, nitrogen, artificial recharge (the figures and quotes read from them: configs/greenhouse_figures.csv)
    "occitanie-azote-2025-arboriculture": {
        "url": f"{DREAL}/10_occ_arbo_2025_vf.pdf",
        "title": "Région Occitanie, arrêté du 21 mars 2025 établissant le référentiel régional de mise en œuvre de l'équilibre de la fertilisation azotée, annexe 10, Arboriculture."},
    "occitanie-azote-2025-maraichage": {
        "url": f"{DREAL}/11_occ_maraichage_2025_vf.pdf",
        "title": "Région Occitanie, arrêté du 21 mars 2025 (référentiel régional azote), annexe 11, Maraîchage."},
    "occitanie-azote-2025-rendements": {
        "url": f"{DREAL}/g_rendements_2025_vf.pdf",
        "title": "Région Occitanie, arrêté du 21 mars 2025 (référentiel régional azote), annexe G, Rendements de référence."},
    "brgm-rp-52745-fr": {
        "url": f"{DREAL}/6-5-crao_annexe3_expertise_brgm_origine_nitrates_rp-52745-fr-1-1.pdf",
        "title": "Ladouche B., Duvail C., Marchal J.P., Le Strat P., Chéry L. (2003). Détermination de l'origine des nitrates dans l'aquifère du Roussillon par le traçage isotopique des sources d'azote "
                 "(commune de Pia, Pyrénées-Orientales). BRGM/RP-52745-FR."},
    "sdrea-occitanie-equivalences": {
        "url": "https://tarn-et-garonne.gouv.fr/contenu/telechargement/33854/226224/file/ann_1_coeff_equivalence.pdf",
        "title": "Région Occitanie, schéma directeur régional des exploitations agricoles, annexe 1, Tableau des équivalences par types de production."},
    "cajamar-ual-soilless-leaching": {
        "lang": "en", "url": "https://publicacionescajamar.es/wp-content/uploads/2023/03/nitrate-leaching-losses-from-a-recently.pdf",
        "title": "Thompson R.B., Granados M.R., Gázquez J.C. et al. Nitrate leaching losses from a recently developed intensive horticultural system in a previously disadvantaged region. Poster, Universidad de "
                 "Almería and Cajamar (crops of 2003 to 2005)."},
    "cajamar-ual-pepper-soil": {
        "lang": "en", "url": "https://publicacionescajamar.es/wp-content/uploads/2023/03/reducing-nitrate-leaching-with-a-simple.pdf",
        "title": "Granados M.R., Thompson R.B., Fernández M.D. et al. Reducing nitrate leaching with a simple model for nitrogen and irrigation management of fertigated vegetable crops. Conference paper, Cajamar "
                 "(crop of 2006-2007); journal version doi:10.1016/j.agwat.2012.12.014."},
    "cajamar-ual-tomato-soil": {
        "lang": "es", "url": "https://publicacionescajamar.es/wp-content/uploads/2023/03/perdida-de-nitratos-por-lixiviacion.pdf",
        "title": "Granados García M.R., Thompson R.B., Fernández M.D., Gallardo M., Gázquez J.C. Pérdida de nitratos por lixiviación de un cultivo de tomate en suelo bajo condiciones de invernadero. Conference paper, "
                 "Cajamar (crops of 2004-2005)."},
    "reussir-2024-serres-energies": {
        "url": "https://www.reussir.fr/fruits-legumes/tomate-peut-on-concevoir-des-serres-sans-energies-fossiles", "kind": "html",
        "title": "Réussir Fruits et Légumes, 'Tomate : peut-on concevoir des serres sans énergies fossiles ?', 6 June 2024 (figures of the CTIFL)."},
    "reussir-2016-gestion-eau": {
        "url": "https://www.reussir.fr/fruits-legumes/pour-une-gestion-durable-de-leau", "kind": "html",
        "title": "Réussir Fruits et Légumes, 'Pour une gestion durable de l'eau', 30 November 2016 (figures of a supplier of growing media)."},
    "reussir-2019-structures": {
        "url": "https://www.reussir.fr/fruits-legumes/dossier-serre-les-structures-evoluent", "kind": "html",
        "title": "Réussir Fruits et Légumes, 'Dossier Serre : les structures évoluent', 31 May 2019."},
    "cajamar-orgaz-2005": {
        "lang": "en", "url": "https://publicacionescajamar.es/series-tematicas/centros-experimentales-las-palmerillas/evapotranspiration-of-horticultural-crops-in-an-unheated-plastic-greenhouse/", "kind": "html",
        "title": "Orgaz F., Fernández M.D., Bonachela S., Gallardo M., Fereres E. (2005). Evapotranspiration of horticultural crops in an unheated plastic greenhouse. Agricultural Water Management 72, "
                 "doi:10.1016/j.agwat.2004.09.010 (abstract, publisher's page of the Cajamar station)."},
    "openalex-thompson-2013": {
        "lang": "en", "url": "https://api.openalex.org/works/doi:10.1016/j.scienta.2012.11.018", "kind": "json",
        "title": "Thompson R.B., Gallardo M., Rodríguez J.S., Sánchez J.A., Magán J.J. (2013). Effect of N uptake concentration on nitrate leaching from tomato grown in free-draining soilless culture under "
                 "Mediterranean conditions. Scientia Horticulturae 150, doi:10.1016/j.scienta.2012.11.018 (abstract, OpenAlex record)."},
}


def fetch(session, key, d, kind):
    r = session.get(d["url"], timeout=TIMEOUT)
    r.raise_for_status()
    if kind == "pdf":
        assert r.content[:5] == b"%PDF-", f"{key}: not a PDF"
    elif kind == "json":
        assert r.json().get("abstract_inverted_index"), f"{key}: a record without an abstract"
    else:
        assert b"<html" in r.content[:2000].lower(), f"{key}: not an HTML page"
    return r.content


def save(path, content):
    """Write under a temporary name, then rename: an interrupted write leaves no partial file."""
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


def main(out=OUT, docs=DOCS, session=None):
    out.mkdir(parents=True, exist_ok=True)
    index = out / "documents.json"
    log = json.loads(index.read_text()) if index.exists() else {}
    session = session or make_session()
    today = date.today().isoformat()

    def save_index():
        save(index, json.dumps(log, indent=1, ensure_ascii=False).encode("utf-8"))

    for key, d in docs.items():
        kind = d.get("kind", "pdf")
        f = out / f"{key}.{kind}"
        if not f.exists():
            save(f, fetch(session, key, d, kind))
            log[key] = {**d, "file": f.name, "retrieved": today}
            save_index()
        elif key not in log:
            # a stored copy the index does not describe: its first retrieval date is unknown, so it
            # is fetched again and compared instead of being dated by guess
            new = fetch(session, key, d, kind)
            if hashlib.md5(new).hexdigest() != hashlib.md5(f.read_bytes()).hexdigest():
                raise RuntimeError(f"{key}: {f} has no entry in {index.name} and differs from the source; "
                                   "delete it to download the current version")
            log[key] = {**d, "file": f.name, "retrieved": today,
                        "note": f"stored copy found without an index entry; fetched again on {today} and "
                                "identical, so dated by that fetch (its first retrieval date is unknown)"}
            save_index()
        md5 = hashlib.md5(f.read_bytes()).hexdigest()
        if "md5" in log[key]:
            assert log[key]["md5"] == md5, f"{key}: the stored copy changed"
        log[key].update(**d, bytes=f.stat().st_size, md5=md5)
        save_index()                                   # at once: a later failure must not leave an entry without its checksum
        print(f"{key}: {f.stat().st_size:,} bytes, md5 {md5}")
    return log


if __name__ == "__main__":
    main(docs={k: DOCS[k] for k in sys.argv[1:]} or DOCS)
