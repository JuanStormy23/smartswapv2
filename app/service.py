"""Lógica de negocio: orquesta búsqueda, filtros, ranking, IA, explicación e impacto."""
from __future__ import annotations

import os

from .ai import choose_with_ai
from .countries import country_info, matches_country, normalize_country
from .prefs import Prefs
from .quality import validate
from .scoring import assess, confidence, deltas, has_core, profile_for

MARGIN = 0.08   # la IA solo puede elegir entre candidatos a este margen del mejor
LABELS = {"sugar": ("Azúcar", "g"), "kcal": ("Calorías", "kcal"), "sat_fat": ("Grasa saturada", "g"),
          "sodium": ("Sodio", "mg"), "protein": ("Proteína", "g"), "fiber": ("Fibra", "g")}


def _explain(orig, alt) -> list:
    """Los componentes que más explican la mejora, con el valor antes/después."""
    out = []
    for k, w in sorted(alt.contribs.items(), key=lambda kv: kv[1], reverse=True):
        if w < 0.03:
            continue
        if k in LABELS:
            o, a = getattr(orig.per100, k), getattr(alt.per100, k)
            f = 1000 if k == "sodium" else 1
            out.append({"nutriente": LABELS[k][0], "antes": round(o * f, 1), "despues": round(a * f, 1),
                        "unidad": LABELS[k][1], "aporte": w})
        elif k == "nova":
            out.append({"nutriente": "Procesamiento (NOVA)", "antes": orig.nova, "despues": alt.nova, "unidad": "", "aporte": w})
        elif k == "nutriscore":
            out.append({"nutriente": "Nutri-Score", "antes": orig.nutriscore, "despues": alt.nutriscore, "unidad": "", "aporte": w})
    return out[:4]


def _impact(orig, alt, serving, freq):
    """Ahorro mensual con tu frecuencia de consumo (solo si se conoce el tamaño de la porción)."""
    s = serving or orig.serving_g
    d = deltas(orig, alt)
    if not s or not freq or d["sugar"] is None:
        return None
    servings = freq * 4.33
    sugar = round(d["sugar"] * s / 100 * servings)
    kcal = round(d["kcal"] * s / 100 * servings) if d["kcal"] is not None else None
    return {"porcion": s, "veces_por_semana": freq, "azucar_g_mes": sugar, "cucharaditas_mes": round(sugar / 4), "kcal_mes": kcal}


def run_swap(off, q, prefs=Prefs(), code=None, serving=None, freq=3.0, country_tag="", strict_country: bool = True):
    active_country = normalize_country(country_tag)
    budget = [int(os.getenv("OFF_CALL_BUDGET", "4"))]   # techo de red por búsqueda; evita ráfagas
    orig, matches, degraded = off.find_product(q, code, country=active_country, budget=budget)
    if orig is None:
        raise LookupError(f'No encontré "{q}" en las bases de datos abiertas.')
    validate(orig)
    prof_name, prof = profile_for(orig)
    cands, deg2 = off.find_candidates(
        orig,
        lambda c: assess(orig, c, prof, prefs, active_country, strict_country=strict_country and bool(active_country)),
        country=active_country,
        budget=budget,
    )
    degraded = degraded or deg2
    c_info = country_info(active_country)

    warnings = []
    if active_country and not matches_country(orig.countries, active_country):
        warnings.append(
            f"El producto original no figura confirmado en {c_info['name']}, pero todas las alternativas mostradas sí son de {c_info['name']}."
        )
    if not orig.trusted:
        warnings.append("Los datos del producto original parecen inconsistentes; compara con la etiqueta.")
    elif not has_core(orig, prof):
        warnings.append("Al producto original le faltan datos nutricionales; la comparación es parcial.")
    if degraded:
        warnings.append("Las bases de datos abiertas no respondieron: se usó la copia local, que puede estar desactualizada.")
    if orig.source == "usda":
        warnings.append("Los datos vienen de USDA FoodData Central, que no publica alérgenos: verifica la etiqueta.")
    if prefs.active():
        warnings.append("Alérgenos y dietas vienen de datos colaborativos: verifica siempre la etiqueta.")
    base = {
        "original": orig.to_dict(),
        "profile": prof_name,
        "degraded": degraded,
        "warnings": warnings,
        "country": active_country,
        "country_name": c_info["name"],
        "matches": [{"id": m.id, "name": m.name, "brand": m.brand} for m in matches],
    }

    ranked = sorted(cands, key=lambda c: c.utility, reverse=True)[:5]
    if not ranked:
        empty_msg = (
            f"No encontré una alternativa suficientemente parecida y claramente mejor disponible en {c_info['name']}."
            if active_country
            else "No encontré una alternativa suficientemente parecida y claramente mejor. Es mejor no cambiarte a algo que no respete tu antojo."
        )
        return {**base, "alternative": None, "others": [], "message": empty_msg}
    shortlist = [c for c in ranked if c.utility >= ranked[0].utility - MARGIN][:5]
    ai = choose_with_ai(orig, shortlist, off.store) if len(shortlist) > 1 else None
    best = next((c for c in shortlist if ai and c.id == str(ai["producto_recomendado_id"])), ranked[0])
    explain = _explain(orig, best)
    if best.level > 0:
        warnings.append(f"No hubo suficientes alternativas en la subcategoría exacta; se amplió a «{best.matched_category}».")
    if active_country and not matches_country(best.countries, active_country):
        warnings.append(f"No está confirmado como vendido en {c_info['name']}.")
    auto = "Misma subcategoría con " + ", ".join(
        f'{e["nutriente"].lower()} {e["antes"]}→{e["despues"]} {e["unidad"]}'.strip() for e in explain[:2]) + " por cada 100 g/ml."
    return {**base, "alternative": best.to_dict(), "others": [c.to_dict() for c in ranked if c is not best][:2],
            "deltas": deltas(orig, best), "explain": explain, "impact": _impact(orig, best, serving, freq),
            "reason": (ai or {}).get("razon_corta") or auto,
            "similarity": "Alto" if best.similarity >= 0.85 else "Medio", "confidence": confidence(best),
            "source": "ia" if ai else "scoring"}
