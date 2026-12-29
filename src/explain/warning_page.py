"""The page of a warning sheet: stored facts in, one A4 page of HTML out, in French or English (plan v3 §9 item 22).

Pure functions: no data is read here except the font. Every number of the page comes from the facts written by src.explain.warning_sheet, and every
sentence is a template with its condition, so the same facts always give the same page. The two languages carry the same numbers (tests/test_warning_sheet.py).
"""
import base64
import html
import io
import re
from functools import lru_cache

import numpy as np
import pandas as pd

from src.config import ROOT

FONTS = ROOT / "docs" / "warning_sheet" / "fonts"           # Barlow, SIL Open Font License 1.1 (OFL.txt beside it)
GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,;:!?()%+-/'’«»–−àâäçéèêëîïôöùûüÿœæÀÂÇÉÈÊËÎÏÔÖÙÛÜŒ³²°\u00a0"
NB = "\u00a0"
MONTHS = {"en": "January February March April May June July August September October November December".split(),
          "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()}
SHORT = {"en": {1: "Jan", 4: "Apr", 7: "Jul", 10: "Oct"}, "fr": {1: "janv.", 4: "avr.", 7: "juil.", 10: "oct."}}
LEVELS = {"en": ["no restriction", "vigilance", "alert", "reinforced alert", "crisis"], "fr": ["aucune restriction", "vigilance", "alerte", "alerte renforcée", "crise"]}
SMALL_M = 0.05                                               # under 5 cm the project's rules name no cause (src.explain.statements)


# --- numbers and names ---------------------------------------------------------------------------------------------------------------

def num(v, digits, lang):
    out = f"{v:,.{digits}f}"
    return out.replace(",", NB).replace(".", ",") if lang == "fr" else out


def gap(m, lang, step=1):
    """A difference of level: whole centimetres (to `step` cm), metres from one metre on."""
    cm = round(abs(m) * 100 / step) * step
    return f"{num(cm / 100, 2, lang)}{NB}m" if cm >= 100 else f"{num(cm, 0, lang)}{NB}cm"


def effect(m, lang):
    """The effect of a measure on the level."""
    if abs(m) < 0.005:
        return {"en": f"under 1{NB}cm", "fr": f"moins de 1{NB}cm"}[lang]
    return f"{'+' if m > 0 else '−'}{num(abs(m) * 100, 0, lang)}{NB}cm"


def in_millions(m3, lang):
    v = m3 / 1e6
    return num(v, 1 if round(v, 1) >= 1 else 2, lang)


def millions(m3, lang):
    v, text = m3 / 1e6, in_millions(m3, lang)
    return f"{text}{NB}million{NB}m³" if lang == "en" else f"{text}{NB}million{'s' if v >= 2 else ''} de{NB}m³"


def percent(v, lang):
    return f"{num(v * 100, 0, lang)}{NB if lang == 'fr' else ''}%"


def date(d, lang, year=True):
    d = pd.Timestamp(d)
    day = "1er" if lang == "fr" and d.day == 1 else str(d.day)
    return f"{day}{NB}{MONTHS[lang][d.month - 1]}" + (f"{NB}{d.year}" if year else "")


def month_of(d, lang):
    return MONTHS[lang][pd.Timestamp(d).month - 1]


def until(d, lang):
    """'until mid-March' / « jusqu'à la mi-mars »."""
    k, m = min((pd.Timestamp(d).day - 1) // 10, 2), month_of(d, lang)
    return f"until {('early ', 'mid-', 'late ')[k]}{m}" if lang == "en" else ("jusqu’à début ", "jusqu’à la mi-", "jusqu’à fin ")[k] + m


def river(station, lang):
    """'La Têt [partielle] à Perpignan [Pont-Joffre]' -> 'the Têt at Perpignan' / « la Têt à Perpignan »."""
    s = re.sub(r"\s*\[[^\]]*\]", "", station).strip()
    if lang == "fr":
        return s[0].lower() + s[1:]
    return "the " + re.sub(r"^(La |Le |L')", "", s).replace(" à ", " at ")


# --- the chart -----------------------------------------------------------------------------------------------------------------------

def free_spot(width, xs, upper, lower, line, start, stop):
    """Where a label of this width fits inside the band, farthest from the measured line: (x, baseline), or None (the caption names the band)."""
    best, dense = None, np.arange(line[0][0], line[-1][0], 0.5)
    drawn = np.interp(dense, *np.array(line).T)                               # the line between its weekly points too
    for a in np.arange(start, stop - width - 6, 6.0):
        inside = (xs >= a - 2) & (xs <= a + width + 2)
        top, bottom = upper[inside].max(), lower[inside].min()
        near = drawn[(dense >= a - 6) & (dense <= a + width + 6)]
        for y in np.arange(top + 11, bottom - 3, 2.0):                        # the text covers y - 9 to y + 3
            room = np.maximum(near - (y + 3), (y - 9) - near).min() if len(near) else 99.0
            if room > 5 and (best is None or room > best[0] + 1):
                best = (room, float(a), float(y))
    return best and best[1:]


def chart(x, lang):
    """Weekly levels, the usual range of each month and the forecast. The vertical axis is a staff gauge."""
    w, h, left, right, top, bottom = 720, 268, 46, 592, 8, 232
    day = lambda d: pd.Timestamp(d).toordinal()  # noqa: E731
    d0, d1 = day(x["series"][0][0][:4] + "-01-01"), day((pd.Timestamp(x["last_week"]) + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")) + 1
    band = {int(k): v for k, v in x["band"].items()}
    levels = [v for _, v in x["series"]] + [x["low"], x["high"], x["at_4"][1], x["at_4"][2]] + [v for b in band.values() for v in b]
    span = max(levels) - min(levels)
    block = next(b for b in (0.1, 0.2, 0.5, 1.0, 2.0, 5.0) if span / b <= 24)
    lo, hi = (np.floor(min(levels) / block) - 1) * block, (np.ceil(max(levels) / block) + 1) * block
    px, py = (lambda d: left + (day(d) - d0) / (d1 - d0) * (right - left)), (lambda v: bottom - (v - lo) / (hi - lo) * (bottom - top))
    pt = lambda a, b: f"{a:.1f},{b:.1f}"  # noqa: E731
    out = [f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-labelledby="ct cd"><title id="ct">{say(x, lang)["chart_title"]}</title><desc id="cd">{say(x, lang)["chart_desc"]}</desc>']
    # the usual range and the low zone, month by month (straight lines between mid-months)
    days = np.linspace(d0, d1, 160)
    mids = pd.date_range(pd.Timestamp.fromordinal(d0) - pd.DateOffset(months=1), pd.Timestamp.fromordinal(d1) + pd.DateOffset(months=1), freq="MS") + pd.Timedelta(days=14)
    low, mid, high = (np.interp(days, [m.toordinal() for m in mids], [band[m.month][i] for m in mids]) for i in range(3))
    xs = left + (days - d0) / (d1 - d0) * (right - left)
    line = lambda ys: " ".join(pt(a, py(b)) for a, b in zip(xs, ys))  # noqa: E731
    back = lambda ys: " ".join(pt(a, py(b)) for a, b in zip(xs[::-1], ys[::-1]))  # noqa: E731
    out += [f'<polygon class="low" points="{line(low)} {right},{bottom} {left},{bottom}"/>', f'<polygon class="usual" points="{line(high)} {back(low)}"/>', f'<polyline class="median" points="{line(mid)}"/>']
    # the staff gauge
    n = round((hi - lo) / block)
    every = 2 if block in (0.5, 5.0) else 5
    for k in range(n):
        a = left - 14 + (6 if k % 2 else 0)
        out.append(f'<rect class="gauge" x="{a}" y="{py(lo + (k + 1) * block):.1f}" width="6" height="{py(lo) - py(lo + block):.1f}"/>')
    out.append(f'<rect class="frame" x="{left - 14}" y="{top}" width="12" height="{bottom - top}"/>')
    for k in range(n + 1):
        whole = round((lo + k * block) / block)
        if whole % every == 0 and py(lo + k * block) > top + 4:
            v = whole * block
            out.append(f'<text class="tick" x="{left - 20}" y="{py(v) + 3.6:.1f}" text-anchor="end">{num(v, 1 if block * every < 1 else 0, lang)}</text>')
    # time
    for m in pd.date_range(pd.Timestamp.fromordinal(d0), pd.Timestamp.fromordinal(d1), freq="MS"):
        a = px(m)
        named = m.month in SHORT[lang]
        out.append(f'<line class="axis" x1="{a:.1f}" x2="{a:.1f}" y1="{bottom}" y2="{bottom + (7 if named else 4)}"/>')
        if named and m.toordinal() < d1 - 20:
            out.append(f'<text class="tick" x="{a + 3:.1f}" y="{bottom + 15}">{SHORT[lang][m.month]}</text>')
        if m.month == 1:
            out.append(f'<text class="year" x="{a + 3:.1f}" y="{bottom + 30}">{m.year}</text>')
    out.append(f'<line class="axis" x1="{left}" x2="{right}" y1="{bottom}" y2="{bottom}"/>')
    # measured, then forecast
    parts, part = [], []
    for k, (d, v) in enumerate(x["series"]):
        if part and day(d) - day(x["series"][k - 1][0]) > 14:
            parts.append(part)
            part = []
        part.append(pt(px(d), py(v)))
    out += [f'<polyline class="measured" points="{" ".join(p)}"/>' for p in [*parts, part]]
    now = (px(x["issue"]), py(x["level_now"]))
    out.append(f'<line class="now" x1="{now[0]:.1f}" x2="{now[0]:.1f}" y1="{top}" y2="{bottom}"/>')
    out.append(f'<polyline class="forecast" points="{pt(*now)} {" ".join(pt(px(d), py(v)) for d, v in x["path"])}"/>')
    end = x["path"][-1]
    for d, a, b in (x["at_4"], (end[0], x["low"], x["high"])):
        out.append(f'<path class="bar" d="M{px(d) - 4:.1f} {py(a):.1f}h8M{px(d):.1f} {py(a):.1f}V{py(b):.1f}M{px(d) - 4:.1f} {py(b):.1f}h8"/>')
    out += [f'<circle class="dot" cx="{now[0]:.1f}" cy="{now[1]:.1f}" r="4"/>', f'<circle class="ring" cx="{px(end[0]):.1f}" cy="{py(end[1]):.1f}" r="4"/>']
    # words on the chart
    t = say(x, lang)
    out.append(f'<text class="note" x="{now[0] - 5:.1f}" y="{top + 9}" text-anchor="end">{t["chart_now"]}</text>')
    spot = free_spot(5.3 * len(t["chart_usual"]), xs, py(high), py(low), [(px(d), py(v)) for d, v in x["series"]], left + 8, now[0])
    if spot:
        out.append(f'<text class="zone" x="{spot[0]:.1f}" y="{spot[1]:.1f}">{t["chart_usual"]}</text>')
    out.append(f'<text class="zone" x="{left + 8}" y="{bottom - 7}">{t["chart_low"]}</text>')
    marks = [(py(x["usual_then"]), [t["mark_usual"]], ""), (py(x["low_limit"]), [t["mark_low"]], ""), (py(x["forecast"]), [t["mark_forecast"], t["mark_range"]], "strong")]
    y_next = -1e9
    for y0, lines, cls in sorted(marks, key=lambda m: m[0]):
        y1 = max(y0 + 4, y_next)
        out.append(f'<path class="lead-line" d="M{right + 1} {y0:.1f}L{right + 7} {y1 - 4:.1f}"/>')
        for k, words in enumerate(lines):
            out.append(f'<text class="mark {cls if k == 0 else ""}" x="{right + 10}" y="{y1 + 13 * k:.1f}">{words}</text>')
        y_next = y1 + 13 * len(lines) + 2
    return "\n".join([*out, "</svg>"])


# --- the words -----------------------------------------------------------------------------------------------------------------------

def say(x, lang):
    """Every sentence of the sheet. A sentence whose condition does not hold is left out."""
    en, N = lang == "en", lambda v, d=0: num(v, d, lang)
    m_now, m_then, year_then = month_of(x["issue"], lang), month_of(x["last_week"], lang), str(pd.Timestamp(x["last_week"]).year)
    level = lambda v, d=2: f"{N(v, d)}{NB}m"  # noqa: E731
    pick = lambda a, b: a if en else b  # noqa: E731
    town, name, a, z = x["town"], x["name"], x["first_year"], 2019
    short, there = x["usual_now"] - x["level_now"], x["usual_then"] - x["forecast"]
    likely = min(x["odds"]["all"], x["odds"]["recovery"]) >= 0.5
    t = {}
    stay = x["class_now"] <= 1
    t["title"] = pick(f"{town}: the deep aquifer {'is likely to' if likely else 'may'} {'stay' if stay else 'be'} low {until(x['last_week'], lang)}",
                      f"{town}{NB}: la nappe profonde {'devrait' if likely else 'pourrait'} {'rester' if stay else 'être'} basse {until(x['last_week'], lang)}")
    side = lambda v: pick("under", "sous") if v > 0 else pick("over", "au-dessus du")  # noqa: E731
    lead = [pick(f"On {date(x['issue'], lang)} the water in well {name} ({N(x['depth_m'])}{NB}m deep) stood at {level(x['level_now'])} above sea level, {gap(short, lang)} {side(short)} the usual {m_now} level.",
                 f"Le {date(x['issue'], lang)}, l’eau du piézomètre {name} ({N(x['depth_m'])}{NB}m de profondeur) était à {level(x['level_now'])}{NB}NGF, {gap(short, lang)} {side(short)}{' le' if short > 0 else ''} niveau habituel de {m_now}."),
            pick(f"The forecast for {m_then}{NB}{year_then} is {level(x['forecast'], 1)}, about {gap(there, lang, 5)} {side(there)} the usual level.",
                 f"La prévision pour {m_then}{NB}{year_then} est de {level(x['forecast'], 1)}, environ {gap(there, lang, 5)} {side(there)}{' le' if there > 0 else ''} niveau habituel.")]
    if x["years_lower"] == 0:
        lead.append(pick(f"None of the {x['years']} months of {m_then} from {a} to {z} was as low.", f"Aucun des {x['years']} mois de {m_then} de {a} à {z} n’a été aussi bas."))
    if x["highest_month"] == pd.Timestamp(x["last_week"]).month:
        lead.append(pick(f"{m_then.capitalize()} is usually the highest month here, so the summer would start low.", f"{m_then.capitalize()} est d’habitude le mois le plus haut ici{NB}: l’été commencerait donc bas."))
    d_lo, d_hi = x["drought"]
    still = pick("lower still", "encore plus bas") if d_hi < x["forecast"] else pick("higher", "plus haut") if d_lo > x["forecast"] else pick("about the same", "à peu près le même")
    lead.append(pick(f"In {m_then} 2023, 2024 and 2025, during the drought, it was {still}: {N(d_lo, 2)} to {level(d_hi)}.",
                     f"En {m_then} 2023, 2024 et 2025, pendant la sécheresse, le niveau était {still}{NB}: {N(d_lo, 2)} à {level(d_hi)}."))
    t["lead"] = " ".join(lead)

    # why
    rain = pick(f"In 12 weeks, {N(x['rain']['now'])}{NB}mm of rain fell on the land that feeds this aquifer, against {N(x['rain']['usual'])}{NB}mm usually",
                f"En 12 semaines, il est tombé {N(x['rain']['now'])}{NB}mm de pluie sur les terrains qui alimentent cette nappe, contre {N(x['rain']['usual'])}{NB}mm d’habitude")
    lowest = min(x["rivers"], key=lambda r: r["now"] / r["usual"] if "Têt" not in r["river"] else -1) if x["rivers"] else None      # the plain's main river first
    flow = lowest and (river(lowest["station"], lang), f"{N(lowest['now'], 1)}{NB}m³/s", N(lowest["usual"], 1))
    why = []
    if x["explained"]:
        steps = x["history"]
        if all(p["level"] - q["level"] >= 0.10 for p, q in zip(steps, steps[1:])):
            (a1, b1), (a2, b2), (a3, b3) = ((level(p["level"]), f"{p['from']}–{p['to']}") for p in steps)
            why.append((pick("An old decline.", "Une baisse ancienne."),
                        pick(f"The usual {m_now} level fell from {a1} ({b1}) to {a2} ({b2}), then to {a3} ({b3}). The model was trained on the years from 2005 and cannot explain the first drop.",
                             f"Le niveau habituel de {m_now} est passé de {a1} ({b1}) à {a2} ({b2}), puis à {a3} ({b3}). Le modèle a appris sur les années à partir de 2005 et ne peut pas expliquer la première baisse.")))
        body, c = [rain + "."], x["causes"]
        if c["recharge"]["status"] != "withheld" and c["recharge"]["mean_m"] < 0:
            body.append(pick(f"Against an average year, the model puts {gap(c['recharge']['mean_m'], lang)} of the lowering down to it.", f"Par rapport à une année moyenne, le modèle y attribue {gap(c['recharge']['mean_m'], lang)} de baisse."))
        if flow and c["river"]["status"] == "withheld" and abs(c["river"]["mean_m"]) < SMALL_M:
            body.append(pick(f"The rivers are low too, but their effect in the model is under {gap(SMALL_M, lang)}: too little to call a cause.",
                             f"Les rivières sont basses aussi, mais leur effet dans le modèle est sous {gap(SMALL_M, lang)}{NB}: trop peu pour une cause."))
        if "high_imputed_pumping_share" in c["pumping_attributed"]["reasons"]:
            y = pd.Timestamp(x["issue"]).year
            body.append(pick(f"The volumes pumped in {y} are not published yet, so their effect is not given.", f"Les volumes pompés en {y} ne sont pas publiés{NB}: leur effet n’est pas donné."))
        why.append((pick("Little rain.", "Peu de pluie."), " ".join(body)))
    else:
        why.append((pick("The model does not know.", "Le modèle ne le sait pas."),
                    pick(f"For {m_now} it simulates {level(x['model_now'])} where {level(x['observed_month'])} was measured. This sheet therefore gives no cause.",
                         f"Pour {m_now}, il simule {level(x['model_now'])} alors que {level(x['observed_month'])} ont été mesurés. Cette fiche ne donne donc pas de cause.")))
        body = []
        if x["recent_lowest"]:
            r, b = x["recent_years"], x["before_years"]
            body.append(pick(f"Every {m_now} from {r[0]} to {r[1]} was lower than all those from {b[0]} to {b[1]}.", f"Tous les mois de {m_now} de {r[0]} à {r[1]} ont été plus bas que tous ceux de {b[0]} à {b[1]}."))
        body.append(rain + (pick(f", and {flow[0]} carried {flow[1]} instead of {flow[2]}.", f", et {flow[0]} coulait à {flow[1]} au lieu de {flow[2]}.") if flow else "."))
        body.append(pick("These facts do not prove a cause.", "Ces faits ne prouvent pas une cause."))
        why.append((pick("What is measured.", "Ce qui est mesuré."), " ".join(body)))
    t["why"] = why

    # who
    p, same = x["pumps"], x["pumps"]["drinking"]["same"]
    others, farm = p["drinking"]["unknown"]["wells"] + p["farm"]["unknown"]["wells"], p["farm"]["unknown"]["wells"]
    total = p["drinking"]["unknown"]["m3"] + p["farm"]["unknown"]["m3"]
    who = [pick(f"Within 5{NB}km, {same['wells']} drinking-water wells that tap the same aquifer, by record or by a tested rule, took {millions(same['m3'], lang)} in {x['pump_year']}.",
                f"À moins de 5{NB}km, {same['wells']} forages d’eau potable qui captent la même nappe, d’après leur dossier ou une règle vérifiée, ont prélevé {millions(same['m3'], lang)} en {x['pump_year']}.")]
    if others:
        who.append(pick(f"For {others} others ({millions(total, lang)}), {farm} of them farm wells, the aquifer is not recorded.", f"Pour {others} autres ({millions(total, lang)}), dont {farm} forages agricoles, la nappe captée n’est pas connue."))
    if x["town_pumped"] > x["town_rain"][1]:
        lo, hi = (in_millions(v, lang) for v in x["town_rain"])
        who.append(pick(f"All its aquifers together, the commune pumps {millions(x['town_pumped'], lang)} a year, more than its own rain puts back ({lo} to {hi}).",
                        f"Toutes nappes confondues, la commune prélève {millions(x['town_pumped'], lang)} par an, plus que ce que sa propre pluie recharge ({lo} à {hi})."))
    r = x["restrictions"]
    if r.get("SOU", {}).get("level"):
        g = r["SOU"]
        both = r.get("AEP", {}).get("level") == g["level"]
        who.append(pick(f"In force on {date(r['date'], lang)}: {LEVELS[lang][g['level']]} for groundwater{' and drinking water' if both else ''} (prefect’s order valid until {date(g['until'], lang)}).",
                        f"En vigueur le {date(r['date'], lang)}{NB}: {LEVELS[lang][g['level']]} pour les eaux souterraines{' et l’eau potable' if both else ''} (arrêté préfectoral valable jusqu’au {date(g['until'], lang)})."))
    else:
        who.append(pick(f"On {date(r['date'], lang)}, no groundwater restriction is in force.", f"Le {date(r['date'], lang)}, aucune restriction sur les eaux souterraines n’est en vigueur."))
    t["who"] = who

    # what could be done
    if x["explained"]:
        t["table"] = [pick(("Tested in the model", "After 12 weeks", "If it lasts"), ("Mesure testée dans le modèle", "Après 12 semaines", "Si elle dure")),
                      (pick(f"15% less drinking water pumped within 5{NB}km", f"15{NB}% d’eau potable prélevée en moins (rayon de 5{NB}km)"), effect(x["measure_quick"], lang), effect(x["measure_lasting"], lang)),
                      (pick("One tenth of the irrigated land in rain-fed vines", "Un dixième des terres irriguées en vigne non irriguée"), "–", effect(x["land_lasting"], lang))]
        best = max(x["measure_quick"], x["measure_lasting"], x["land_lasting"])
        t["what"] = [pick(f"Neither closes the gap of about {gap(there, lang, 5)}, before {m_then} or later.", f"Aucune ne comble l’écart d’environ {gap(there, lang, 5)}, ni avant {m_then} ni plus tard.")] if best < 0.5 * there else []
    else:
        lo, hi = (N(round(v, -3)) for v in x["crop_m3"])
        t["what"] = [pick("The model misses today’s level here, so its answers are not shown.", "Le modèle manque le niveau actuel ici{0}: ses réponses ne sont donc pas montrées.".format(NB)),
                     pick(f"The water balance of the crops gives another indication: with one tenth of the irrigated land of {town} in rain-fed vines, {lo} to {hi}{NB}m³ more would stay in the deep aquifer each year.",
                          f"Le bilan en eau des cultures donne une autre indication{NB}: avec un dixième des terres irriguées de {town} en vigne non irriguée, {lo} à {hi}{NB}m³ de plus resteraient chaque année dans la nappe profonde.")]
        if town in x["crop_best"]:
            k = len(x["crop_best"])
            t["what"].append(pick(f"{town} is one of the {k} communes of the plain where this change helps that aquifer most.", f"{town} est l’une des {k} communes de la plaine où ce changement aide le plus cette nappe."))

    # trust
    rel, off = x["reliability"], x["model_error"]
    shown = max(abs(x["causes"]["recharge"]["mean_m"]), x["measure_lasting"])
    t["trust"] = [
        (pick("The forecast.", "La prévision."),
         pick(f"Since 2020, over {x['core_wells']} wells, forecasts made 12 weeks ahead caught {percent(rel['all']['caught'], lang)} of the low months. {percent(rel['all']['wrong'], lang)} of the warnings were wrong, and {percent(rel['recovery']['wrong'], lang)} since levels began to recover in December{NB}2025. With the past errors of this well, {m_then} ends up low in {percent(x['odds']['all'], lang)} of cases.",
              f"Depuis 2020, sur {x['core_wells']} piézomètres, les prévisions à 12 semaines ont annoncé {percent(rel['all']['caught'], lang)} des mois bas. {percent(rel['all']['wrong'], lang)} des alertes étaient fausses, et {percent(rel['recovery']['wrong'], lang)} depuis que les niveaux remontent (décembre{NB}2025). Avec les erreurs passées de ce piézomètre, {m_then} finit bas dans {percent(x['odds']['all'], lang)} des cas.")
         + " " + (pick("The measurements of the last 12 weeks are not validated yet.", "Les mesures des 12 dernières semaines ne sont pas encore validées.") if x["validated"] == 0 else "")),
        (pick("The model.", "Le modèle."),
         pick(f"In the drought of 2022–2025 it was typically {gap(off, lang)} off at this well{', more than the effects given above' if x['explained'] and off > shown else ''}. It knows pumping only as yearly totals.",
              f"Pendant la sécheresse de 2022–2025, il se trompait typiquement de {gap(off, lang)} ici{', plus que les effets donnés ci-dessus' if x['explained'] and off > shown else ''}. Il ne connaît les prélèvements que par leurs totaux annuels.")),
        (pick("The check.", "La vérification."),
         pick(f"This forecast was stored on {date(x['stored'], lang)}. It will be compared once with the measured levels, after {date(x['last_week'], lang)}.",
              f"Cette prévision, enregistrée le {date(x['stored'], lang)}, sera comparée une seule fois aux niveaux mesurés, après le {date(x['last_week'], lang)}."))]

    # chart and furniture
    t["chart_title"] = pick(f"Water level in well {name}, {town}, in metres above sea level", f"Niveau de l’eau au piézomètre {name}, {town}, en mètres NGF")
    t["chart_desc"] = pick(f"Measured every week to {date(x['issue'], lang)}, then forecast to {date(x['last_week'], lang)}.", f"Mesuré chaque semaine jusqu’au {date(x['issue'], lang)}, puis prévu jusqu’au {date(x['last_week'], lang)}.")
    t["chart_now"] = pick(f"last measurement, {date(x['issue'], lang)}", f"dernière mesure, {date(x['issue'], lang)}")
    t["chart_usual"], t["chart_low"] = pick("usual levels", "niveaux habituels"), pick("low levels", "niveaux bas")
    t["mark_usual"], t["mark_low"] = pick(f"usual: {level(x['usual_then'])}", f"habituel{NB}: {level(x['usual_then'])}"), pick(f"low under {level(x['low_limit'])}", f"bas sous {level(x['low_limit'])}")
    t["mark_forecast"], t["mark_range"] = pick(f"forecast: {level(x['forecast'], 1)}", f"prévu{NB}: {level(x['forecast'], 1)}"), pick(f"{N(x['low'], 1)} to {level(x['high'], 1)}", f"{N(x['low'], 1)} à {level(x['high'], 1)}")
    t["caption"] = pick(f"Pliocene aquifer, metres above sea level. Blue band: the middle 60% of each month’s levels, {a}–{z}. Bars: where 8 in 10 past forecasts would end, 4 and 12 weeks ahead.",
                        f"Nappe du Pliocène, mètres NGF. Bande bleue{NB}: les 60{NB}% du milieu des niveaux de chaque mois, {a}–{z}. Barres{NB}: où finiraient 8 prévisions passées sur 10, à 4 et 12 semaines.")
    t["heads"] = pick(("Why is it low?", "Who draws on it?", "What would help?", "How far to trust it?"), (f"Pourquoi si bas{NB}?", f"Qui prélève{NB}?", f"Que peut-on faire{NB}?", f"Quelle confiance{NB}?"))
    t["foot"] = [pick("Research prototype (Master’s thesis, SAVE Water project), not an official warning. Rules in force: vigieau.gouv.fr.",
                      f"Prototype de recherche (mémoire de Master, projet SAVE Water), pas un avis officiel. Règles en vigueur{NB}: vigieau.gouv.fr."),
                 pick("Sources: Hub’Eau (levels, river flows, declared volumes), Météo-France (rain), BD LISA (aquifers), RPG and farm census (crops), VigiEau (restrictions). Forecast by Chronos-2; causes and effects by a model built on a knowledge graph of the plain.",
                      "Sources : Hub’Eau (niveaux, débits, volumes déclarés), Météo-France (pluie), BD LISA (nappes), RPG et recensement agricole (cultures), VigiEau (restrictions). Prévision par Chronos-2 ; causes et effets par un modèle construit sur un graphe de connaissances de la plaine.".replace(" :", f"{NB}:").replace(" ;", f"{NB};"))]
    t["other"] = pick("Version française", "English version")
    return t


# --- the page ------------------------------------------------------------------------------------------------------------------------

@lru_cache
def font(weight):
    """The glyphs of the sheet only, as woff2 in base64: the page needs no network and prints the same everywhere."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    f = TTFont(FONTS / f"Barlow-{weight}.ttf", recalcTimestamp=False)
    options = subset.Options()
    options.layout_features = ["kern", "tnum", "lnum"]
    s = subset.Subsetter(options)
    s.populate(text=GLYPHS)
    s.subset(f)
    f.flavor, out = "woff2", io.BytesIO()
    f.save(out)
    return base64.b64encode(out.getvalue()).decode()


CSS = """
:root { --ink: #000; --soft: #454545; --water: #0a4f7a; --usual: #cfe1ec; --low: #f4d6a6; }
* { box-sizing: border-box; }
body { margin: 0; background: #e4eaee; color: var(--ink); font: 400 9.7pt/1.36 Barlow, sans-serif; }
.sheet { width: 210mm; min-height: 297mm; margin: 8mm auto; padding: 11mm 15mm 7mm; background: #fff; display: flex; flex-direction: column; }
h1 { margin: 0 0 2.6mm; max-width: 170mm; font: 600 22pt/1.1 Barlow, sans-serif; letter-spacing: -.01em; text-wrap: balance; }
.lead { margin: 0; font-size: 11pt; line-height: 1.36; }
figure { margin: 3.4mm 0 3.4mm; }
figcaption { margin: .8mm 0 0 11.5mm; max-width: 150mm; color: var(--soft); font-size: 8.4pt; line-height: 1.35; }
.scroll { overflow-x: auto; }
.chart { display: block; width: 100%; font-family: Barlow, sans-serif; }
.usual { fill: var(--usual); } .low { fill: var(--low); }
.median { fill: none; stroke: #fff; stroke-width: 1.6; }
.gauge { fill: var(--ink); } .frame { fill: none; stroke: var(--ink); stroke-width: .8; }
.axis, .lead-line { fill: none; stroke: var(--soft); stroke-width: .8; }
.now { stroke: var(--ink); stroke-width: .8; stroke-dasharray: 1.5 2.5; }
.measured { fill: none; stroke: var(--water); stroke-width: 2.2; stroke-linejoin: round; stroke-linecap: round; }
.forecast { fill: none; stroke: var(--water); stroke-width: 2.2; stroke-dasharray: 5 3.5; }
.bar { fill: none; stroke: var(--water); stroke-width: 1.4; }
.dot { fill: var(--water); stroke: #fff; stroke-width: 1.5; } .ring { fill: #fff; stroke: var(--water); stroke-width: 2; }
.tick, .note, .zone, .mark { font-size: 11px; fill: var(--ink); } .year { font-size: 12.5px; font-weight: 600; }
.strong { font-weight: 600; font-size: 12.5px; }
section { display: grid; grid-template-columns: 34mm 1fr; column-gap: 5mm; margin-bottom: 3.2mm; }
h2 { margin: 0; font: 600 11pt/1.25 Barlow, sans-serif; }
section p { margin: 0 0 1.1mm; } section p:last-child { margin-bottom: 0; }
b { font-weight: 600; }
table { width: 100%; margin: 0 0 1.6mm; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th, td { padding: .7mm 0; text-align: right; vertical-align: top; } th:first-child, td:first-child { width: 66%; text-align: left; padding-right: 4mm; }
th { font-weight: 400; color: var(--soft); } td { border-top: .3mm solid #b9c4cb; } td + td { padding-left: 5mm; font-weight: 600; white-space: nowrap; } th + th { white-space: nowrap; padding-left: 5mm; }
footer { margin-top: auto; padding-top: 3mm; color: var(--soft); font-size: 8.2pt; line-height: 1.35; } footer p { margin: 0 0 .8mm; } footer p:first-child { color: var(--ink); font-weight: 600; }
a { color: var(--water); }
@page { size: A4; margin: 0; }
@media print { body { background: #fff; -webkit-print-color-adjust: exact; print-color-adjust: exact; } .sheet { margin: 0; height: 297mm; } .screen { display: none; } }
@media screen and (max-width: 820px) { .sheet { width: auto; min-height: 0; margin: 0; padding: 22px 18px; } h1 { font-size: 20pt; } section { grid-template-columns: 1fr; row-gap: 4px; margin-bottom: 18px; } .chart { min-width: 640px; } figcaption { margin-left: 0; } }
"""


def page(x, lang, other):
    """One sheet as a self-contained HTML document. `other` is the file name of the same sheet in the other language."""
    t = say(x, lang)
    p = lambda parts: "".join(f"<p>{f'<b>{s[0]}</b> {s[1]}' if isinstance(s, tuple) else s}</p>" for s in parts)  # noqa: E731
    table = ""
    if "table" in t:
        head, *rows = t["table"]
        table = f"<table><tr>{''.join(f'<th scope=col>{c}</th>' for c in head)}</tr>{''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows)}</table>"
    faces = "".join(f"@font-face{{font-family:Barlow;font-weight:{n};src:url(data:font/woff2;base64,{font(w)}) format('woff2')}}" for w, n in (("Regular", 400), ("SemiBold", 600)))
    bodies = (p(t["why"]), p([" ".join(t["who"])]), table + p([" ".join(t["what"])] if t["what"] else []), p(t["trust"]))
    sections = "\n".join(f"<section><h2>{h}</h2><div>{b}</div></section>" for h, b in zip(t["heads"], bodies))
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(t["title"])}</title>
<style>{faces}{CSS}</style>
</head>
<body>
<main class="sheet">
<h1>{t["title"]}</h1>
<p class="lead">{t["lead"]}</p>
<figure><div class="scroll">{chart(x, lang)}</div><figcaption>{t["caption"]}</figcaption></figure>
{sections}
<footer>{p(t["foot"])}<p class="screen"><a href="{html.escape(other)}">{t["other"]}</a></p></footer>
</main>
</body>
</html>
"""


def visible(page_html):
    """The words a reader sees (tests)."""
    body = re.sub(r"<(style|desc)[^>]*>.*?</\1>", " ", page_html, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body.split("<body>")[1]).replace(NB, " ")))
