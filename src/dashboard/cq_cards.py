"""The twenty-one query cards and their bindings (v5 plan R6.1, SO5; CQ16 by commune, CQ17 and CQ18 since ontology 0.15.0, CQ19 to CQ21 since 0.16.0).

English questions are verbatim from docs/competency_questions.md §3. French
questions are translations by the worker, to review. Query parameters follow
tests/test_cq.py's real-data checks and the SPARQL headers; see README.md.
No Streamlit dependency is needed to inspect or test this registry.
"""
from dataclasses import dataclass
from time import perf_counter

import pyoxigraph as ox
from rdflib.namespace import XSD

from src.kg import cq
from src.dashboard.data import UNIT_QUERY, WELL_QUERY


FRENCH_REVIEW = "translation by the worker, to review"
LULCW = "https://w3id.org/lulcw#"
AQUIFER_NAMES = {"DG243": "Pliocene, DG243", "DG351": "Quaternary, DG351"}


@dataclass(frozen=True)
class Query:
    name: str
    # (SPARQL variable, context key); zones have different meanings in each CQ.
    bindings: tuple = ()

    def params(self, context):
        return {variable: context[key] for variable, key in self.bindings}


@dataclass(frozen=True)
class Card:
    number: int
    en: str
    fr: str
    queries: tuple
    active: bool = True
    fr_note: str = FRENCH_REVIEW
    # Queries whose facts are not in the release: listed with the card, never run in the console.
    waiting: tuple = ()

    @property
    def files(self):
        return self.queries + self.waiting

    @property
    def parameters(self):
        return tuple(dict.fromkeys(key for query in self.queries for _, key in query.bindings))


def query(name, *keys, **aliases):
    return Query(name, tuple((key, key) for key in keys) + tuple(aliases.items()))


CARDS = (
    Card(1, "What hydrogeological and monitoring context is known for well W?",
         "Quel contexte hydrogéologique et quel suivi connaît-on pour le puits W ?",
         tuple(query(f"cq01_{part}", "W") for part in ("assignments", "bodies", "series", "stack", "status"))),
    Card(2, "Which abstraction facilities may draw from W's unit, with what evidence and uncertainty?",
         "Quels ouvrages peuvent prélever dans l’unité de W, avec quelles preuves et incertitudes ?",
         (query("cq02_candidates", "W", "r", "policy"), query("cq02_unresolved", "W", "r"),
          query("cq02_status", "W", "r"))),
    Card(3, "What is the local vertical arrangement of units in S?",
         "Comment les unités se superposent-elles localement dans S ?",
         (query("cq03_relations", "U"), query("cq03_status", "U"))),
    Card(4, "Which mapped outcrop areas of U can support recharge-related inputs, and how are they covered by weather cells?",
         "Quels affleurements cartographiés de U peuvent servir aux entrées liées à la recharge, et quelles mailles météo les couvrent ?",
         tuple(query(f"cq04_{part}", "U", S="outcrop_zone")
               for part in ("outcrop", "coverage", "cells", "status"))),
    Card(5, "Which river reaches are associated with U, and what is known about exchange and gauge relevance?",
         "Quels tronçons de rivière sont associés à U, et que sait-on des échanges et de la pertinence des stations ?",
         (query("cq05_associations", S="reach_zone"), query("cq05_gauges", S="reach_zone"),
          query("cq05_statements", "U", S="reach_zone"), query("cq05_status", "U", S="reach_zone"))),
    Card(6, "Which canal supply areas overlap U, and which intake-to-recharge pathways are supported?",
         "Quelles zones desservies par les canaux recoupent U, et quels chemins de la prise d’eau à la recharge sont étayés ?",
         (query("cq06_chain", "U", S="reach_zone"), query("cq06_status", "U", S="reach_zone"))),
    Card(7, "What crops/land uses occupy S in year y, and what irrigation-demand estimates are justified?",
         "Quelles cultures et occupations du sol sont présentes dans S en année y, et quelles estimations de besoin d’irrigation sont justifiées ?",
         tuple(query(f"cq07_{part}", "W", "year") for part in ("crops", "classes", "demand", "status"))),
    Card(8, "Which driver-to-head pathways are admissible for W, and under what conditions may their signs constrain the model?",
         "Quels chemins des facteurs au niveau d’eau sont admissibles pour W, et sous quelles conditions leurs signes peuvent-ils contraindre le modèle ?",
         (query("cq08_influences", "W", "policy"), query("cq08_status", "W"))),
    Card(9, "Which restriction events applied to the relevant location, resource and use during T?",
         "Quelles restrictions s’appliquaient au lieu, à la ressource et à l’usage concernés pendant T ?",
         (query("cq09_restrictions", "W", "periodStart", "periodEnd"),
          query("cq09_status", "W", "periodStart", "periodEnd"))),
    Card(10, "Which evidence and model results support an explanation of W at time t?",
         "Quelles preuves et quels résultats du modèle étayent une explication de W à l’instant t ?",
         (query("cq10_explanation", "run", "W", "periodStart", "periodEnd"),
          query("cq10_status", "run", "W", "periodStart", "periodEnd")), active=False),
    Card(11, "Which wells are same-unit neighbours of W under a declared distance/depth policy?",
         "Quels puits voisins de W appartiennent à la même unité selon la politique de distance et de profondeur déclarée ?",
         (query("cq11_neighbours", "W", "r", "policy"), query("cq11_status", "W", "r"))),
    Card(12, "What declared abstraction can be attributed to U in year y by use, and what remains unresolved?",
         "Quels prélèvements déclarés peut-on attribuer à U en année y par usage, et quelle part reste non attribuée ?",
         (query("cq12_declared", "year", "extent"), query("cq12_accounting", "year", "extent", "policy"))),
    Card(13, "Which well pairs permit meaningful head comparisons, and what do comparable observations show?",
         "Quelles paires de puits permettent de comparer les niveaux d’eau, et que montrent les observations comparables ?",
         (query("cq13_pairs", "pair", "window"), query("cq13_status", "pair", "window"))),
    Card(14, "What is known separately about cover, confinement and pressure conditions at W?",
         "Que sait-on séparément de la couverture, du confinement et de la pression à W ?",
         (query("cq14_setting", "W", "window"), query("cq14_status", "W", "window"))),
    Card(15, "Which parcel-seasons satisfy a documented probable-irrigation rule, with what validation and water-source evidence?",
         "Quelles parcelles et saisons satisfont une règle documentée d’irrigation probable, avec quelle validation et quelles preuves sur la source d’eau ?",
         (query("cq15_classifications", "year", zone="crop_zone"),
          query("cq15_zone_share", "yearStart", "yearEnd", zone="crop_zone"),
          query("cq15_supply_context", zone="crop_zone"), query("cq15_status", "year", zone="crop_zone"))),
    Card(16, "Under an explicit crop-change scenario, where are modelled effects on U greatest and most robust?",
         "Dans un scénario explicite de changement de culture, où les effets simulés sur U sont-ils les plus grands et les plus robustes ?",
         (query("cq16_where", "aquifer"),), waiting=(query("cq16_scenario", "scenario"), query("cq16_status", "scenario"))),
    Card(17, "Which places have a functional role for water (priority recharge, intensive abstraction, agricultural drainage, competing uses), with what confidence and on what figures?",
         "Quels lieux ont un rôle fonctionnel pour l’eau (recharge prioritaire, abstraction intensive, drainage agricole, usages concurrents), avec quelle confiance et sur quels chiffres ?",
         (query("cq17_zones", "kind"), query("cq17_status", "kind"))),
    Card(18, "Which published signs make the farms of commune C fragile when water is short, and do two uses compete there?",
         "Quels signes publiés rendent les exploitations de la commune C fragiles quand l’eau manque, et deux usages y sont-ils concurrents ?",
         (query("cq18_farms", "commune"), query("cq18_status", "commune"))),
    Card(19, "What does one hectare of traditional olive grove turned into an intensive greenhouse change for groundwater, nitrate and farms?",
         "Que change un hectare d’oliveraie traditionnelle converti en serre intensive pour l’eau souterraine, les nitrates et les exploitations ?",
         (query("cq19_conversion", "conversion"), query("cq19_land_uses"), query("cq19_greenhouses"), query("cq19_status", "conversion"))),
    Card(20, "How is the irrigated land watered, and what does each method give back to the ground?",
         "Comment les terres irriguées sont-elles arrosées, et que rend chaque méthode au sol ?",
         (query("cq20_methods"),)),
    Card(21, "Where was artificial recharge tried, and can its absence be given as a cause of a low level?",
         "Où la recharge artificielle a-t-elle été essayée, et son absence peut-elle être donnée comme cause d’un niveau bas ?",
         (query("cq21_recharge_tests"), query("cq21_status"))),
)


def graph_choices(store):
    """Discover IRIs as the real-data tests do; never infer them from labels.

    Policies use the same data namespace and path as test_data_pumps, but are
    also required to exist in this release before they appear in the picker.
    """
    choices = {"W": cq.iris(store, WELL_QUERY), "U": cq.iris(store, UNIT_QUERY)}
    for key, kind in (("outcrop_zone", "OutcropSearchZone"), ("reach_zone", "ReachSearchZone"),
                      ("crop_zone", "CropDemandZone")):
        choices[key] = cq.iris(store, "SELECT ?c ?z WHERE { ?z a lulcw:" + kind
                               + " ; lulcw:zoneOf/lulcw:bssCode ?c }")
    choices["extent"] = cq.iris(store,
        'SELECT ?k ?e WHERE { ?e a <http://www.opengis.net/ont/geosparql#Feature> . '
        'BIND (STRAFTER(STR(?e), "/extent/") AS ?k) }')["plain-box-margin"]
    policies = cq.iris(store, 'SELECT ?k ?p WHERE { ?p a lulcw:ExportPolicy . '
                       'BIND (STRAFTER(STR(?p), "/policy/") AS ?k) }')
    choices["policy"] = {key: policies[key] for key in ("main", "confident-only", "all-links")}
    choices["pair"] = cq.iris(store, 'SELECT ?label ?pair WHERE { ?pair a lulcw:WellPair ; '
        'lulcw:shallowWell/lulcw:bssCode ?s ; lulcw:deepWell/lulcw:bssCode ?d . '
        'BIND (CONCAT(?s, " / ", ?d) AS ?label) }')
    choices["aquifer"] = cq.iris(store, 'SELECT DISTINCT ?k ?b WHERE { ?r lulcw:resultAquifer ?b . BIND (STRAFTER(STR(?b), "/groundwater-body/") AS ?k) }')
    choices["kind"] = {name: ox.NamedNode(LULCW + name) for name in ("IntensiveAbstraction", "PriorityRecharge", "CompetingUses", "AgriculturalDrainage")}
    choices["commune"] = cq.iris(store, 'SELECT DISTINCT ?n ?c WHERE { ?r a lulcw:FarmCensusRecord ; <http://www.w3.org/ns/sosa/hasFeatureOfInterest> ?c . '
                                 '?c <http://www.w3.org/2000/01/rdf-schema#label> ?n }')
    choices["conversion"] = cq.iris(store, 'SELECT DISTINCT ?k ?c WHERE { ?c lulcw:convertsTo ?to . BIND (STRAFTER(STR(?c), "/olive-grove-to-") AS ?k) }')
    choices["well_commune"] = cq.iris(store, "SELECT ?w ?c WHERE { ?p lulcw:bssCode ?w ; lulcw:inAdministrativeArea ?c }")
    return choices


def date_term(day):
    """The same typed xsd:date as tests/test_cq.py:DATE."""
    return ox.Literal(str(day), datatype=ox.NamedNode(str(XSD.date)))


def run_card(store, card, context):
    """Run each query independently so a failure cannot hide the other answers."""
    if not card.active:
        return []
    answers = []
    for spec in card.queries:
        start = perf_counter()
        answer = {"name": spec.name, "rows": [], "error": None}
        try:
            answer["rows"] = cq.ask(store, spec.name, **spec.params(context))
        except Exception as error:
            answer["error"] = f"{type(error).__name__}: {error}"
        answer["milliseconds"] = (perf_counter() - start) * 1000
        answers.append(answer)
    return answers
