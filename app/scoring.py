"""Similitud del antojo + puntuación de salud por tipo de producto."""
from __future__ import annotations

import math
import re
import unicodedata

from .countries import matches_country
from .models import GENERIC_TAGS
from .prefs import allowed

BAD = ("sugar", "kcal", "sat_fat", "sodium")     # reducir = mejor
GOOD = ("fiber", "protein")                       # aumentar = mejor
NS_RANK = {"A": 4, "B": 3, "C": 2, "D": 1, "E": 0}
MIN_SIM, MIN_HEALTH = 0.55, 0.10
# Modificadores que el sustituto PUEDE cambiar sin que cuente como "otro producto".
STOP = {"sin", "azucar", "azucares", "zero", "cero", "light", "lite", "diet", "max", "sugar", "free",
        "sans", "sucre", "original", "classic", "clasica", "the", "con", "and", "with", "bebida"}


def _profile(tags, core, w, nova, ns):
    return {"tags": set(tags), "core": core, "w": w, "nova": nova, "ns": ns}


# w[nutriente] = (peso, escala): la escala es el cambio "significativo" en g/100g (kcal; sodio en g).
# Los pesos de cada perfil suman 1.0.
PROFILES = {
    "beverage": _profile({"en:beverages"}, ("kcal", "sugar"),
                         {"sugar": (.55, 5), "kcal": (.30, 20), "sodium": (.05, .15)}, .05, .05),
    "salty_snack": _profile({"en:salty-snacks", "en:appetizers", "en:chips-and-fries", "en:crisps"},
                            ("kcal", "sugar", "sat_fat", "sodium"),
                            {"sat_fat": (.25, 3), "sodium": (.25, .3), "kcal": (.15, 80), "sugar": (.05, 3),
                             "fiber": (.10, 3), "protein": (.05, 4)}, .10, .05),
    "sweet": _profile({"en:sweet-snacks", "en:spreads", "en:sweet-spreads", "en:chocolates",
                       "en:cocoa-and-its-products", "en:biscuits-and-cakes", "en:confectioneries",
                       "en:desserts"}, ("kcal", "sugar", "sat_fat"),
                      {"sugar": (.35, 10), "sat_fat": (.20, 4), "kcal": (.10, 60), "sodium": (.05, .2),
                       "fiber": (.10, 3), "protein": (.05, 4)}, .10, .05),
    "dairy": _profile({"en:dairies", "en:milks", "en:yogurts", "en:cheeses", "en:fermented-milk-products"},
                      ("kcal", "sugar", "sat_fat"),
                      {"sugar": (.25, 5), "sat_fat": (.25, 3), "kcal": (.10, 40), "sodium": (.10, .2),
                       "protein": (.15, 4)}, .10, .05),
    "cereal": _profile({"en:cereals-and-potatoes", "en:breakfast-cereals", "en:breads",
                        "en:cereals-and-their-products"}, ("kcal", "sugar", "sat_fat"),
                       {"sugar": (.25, 5), "sat_fat": (.10, 2), "sodium": (.15, .3), "kcal": (.05, 60),
                        "fiber": (.20, 3), "protein": (.10, 4)}, .10, .05),
    "general": _profile(set(), ("kcal", "sugar", "sat_fat", "sodium"),
                        {"sugar": (.25, 5), "sat_fat": (.20, 3), "sodium": (.15, .3), "kcal": (.15, 60),
                         "fiber": (.10, 3), "protein": (.05, 4)}, .05, .05),
}


def profile_for(p):
    cats = set(p.categories)
    for name, prof in PROFILES.items():
        if prof["tags"] & cats:
            return name, prof
    return "general", PROFILES["general"]


def norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()


def tokens(*texts, modifiers: bool = False) -> set:
    found = re.findall(r"[a-z]{3,}", norm(" ".join(texts)))
    return {t for t in found if modifiers or t not in STOP}


def match_score(q: str, p) -> float:
    """Qué tan bien `p` responde a la búsqueda `q`: solapamiento + nombre exacto + popularidad."""
    qt = tokens(q, modifiers=True)
    pt = tokens(p.name, p.brand, *p.aliases, modifiers=True)
    overlap = len(qt & pt) / len(qt) if qt else 0.0
    exact = 1.0 if norm(q) in {norm(p.name), *map(norm, p.aliases)} else 0.0
    return 2 * overlap + exact + 0.3 * min(1.0, math.log10(1 + p.popularity) / 4)


def similarity(orig, cand) -> float:
    """0-1: qué tanto respeta el antojo (misma subcategoría + mismas palabras clave de sabor/tipo)."""
    ot = [t for t in orig.categories if t not in GENERIC_TAGS]
    if not ot:
        return 0.0
    weights = {t: i + 1 for i, t in enumerate(ot)}          # más específica = más peso
    cat = sum(w for t, w in weights.items() if t in set(cand.categories)) / sum(weights.values())
    on = tokens(orig.name, orig.brand, *orig.aliases)
    cn = tokens(cand.name, cand.brand, *cand.aliases)
    name = len(on & cn) / len(on) if on else 1.0
    return 0.6 * cat + 0.4 * name


def has_core(p, prof) -> bool:
    return all(getattr(p.per100, k) is not None for k in prof["core"])


def health_delta(orig, cand, prof):
    """Mejora en [-1, 1] y el aporte de cada componente. Dato faltante = sin crédito."""
    contribs = {}
    for n, (w, scale) in prof["w"].items():
        o, c = getattr(orig.per100, n), getattr(cand.per100, n)
        if o is None or c is None:
            continue
        delta = (o - c) if n in BAD else (c - o)
        contribs[n] = w * math.tanh(delta / scale)
    if orig.nova and cand.nova:
        contribs["nova"] = prof["nova"] * math.tanh((orig.nova - cand.nova) / 1.5)
    if orig.nutriscore and cand.nutriscore:
        contribs["nutriscore"] = prof["ns"] * (NS_RANK[cand.nutriscore] - NS_RANK[orig.nutriscore]) / 4
    return sum(contribs.values()), contribs


def regresses(orig, cand, prof) -> bool:
    """Veto: no se acepta algo que empeore claramente un nutriente relevante para este tipo de producto."""
    for n in BAD:
        if n in prof["w"]:
            o, c = getattr(orig.per100, n), getattr(cand.per100, n)
            if o is not None and c is not None and c - o > 0.5 * prof["w"][n][1]:
                return True
    return False


def assess(orig, cand, prof, prefs, country_tag: str = "", strict_country: bool = False) -> bool:
    """Aplica TODOS los filtros y, si pasa, deja similarity/health/utility en el candidato."""
    if strict_country and country_tag and not matches_country(cand.countries, country_tag):
        return False
    if not (cand.is_usable() and cand.trusted and has_core(cand, prof) and allowed(cand, prefs)):
        return False
    sim = similarity(orig, cand)
    if sim < MIN_SIM or regresses(orig, cand, prof):
        return False
    health, contribs = health_delta(orig, cand, prof)
    if health < MIN_HEALTH:
        return False
    bonus = 0.05 if country_tag and matches_country(cand.countries, country_tag) else 0.0
    cand.similarity, cand.health = round(sim, 3), round(health, 3)
    cand.contribs = {k: round(v, 3) for k, v in contribs.items()}
    cand.utility = round(0.7 * health + 0.3 * sim + bonus, 3)
    return True


def confidence(cand) -> str:
    """Alta/Media/Baja según parecido, riqueza de datos y popularidad (más escaneos = datos más revisados)."""
    known = sum(v is not None for v in vars(cand.per100).values()) / 8
    pop = min(1.0, math.log10(1 + cand.popularity) / 3)
    c = 0.4 * min(1.0, (cand.similarity or 0) / 0.85) + 0.4 * known + 0.2 * pop
    return "Alta" if c >= 0.75 else "Media" if c >= 0.5 else "Baja"


def deltas(orig, alt) -> dict:
    def diff(a, b):
        return None if a is None or b is None else round(a - b, 1)
    o, a = orig.per100, alt.per100
    return {"kcal": diff(o.kcal, a.kcal), "sugar": diff(o.sugar, a.sugar), "sat_fat": diff(o.sat_fat, a.sat_fat),
            "sodium": diff(o.sodium, a.sodium), "fiber": diff(o.fiber, a.fiber), "protein": diff(o.protein, a.protein)}
