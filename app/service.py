"""Lógica de negocio: orquesta búsqueda, filtros, ranking, IA, explicación e impacto."""
from __future__ import annotations

import os

from .ai import choose_with_ai
from .countries import country_info, matches_country, normalize_country
from .prefs import Prefs
from .quality import validate
from .scoring import assess, confidence, deltas, norm, NS_RANK, profile_for

MARGIN = 0.08   # la IA solo puede elegir entre candidatos a este margen del mejor
LABELS = {"sugar": ("Azúcar", "g"), "kcal": ("Calorías", "kcal"), "sat_fat": ("Grasa saturada", "g"),
          "sodium": ("Sodio", "mg"), "protein": ("Proteína", "g"), "fiber": ("Fibra", "g")}
DISPLAY = ("kcal", "sugar", "sat_fat", "sodium", "fiber", "protein")
LOWER = {"sugar", "kcal", "sat_fat", "sodium"}
CRITERIA = {"balanced": None, "sugar": "sugar", "kcal": "kcal", "sodium": "sodium",
            "sat_fat": "sat_fat", "protein": "protein", "fiber": "fiber"}
SOURCE_NAMES = {"off": "Open Food Facts", "usda": "USDA FoodData Central"}


def _view(p, k):
    """Valor visible: el sodio se muestra en mg (en el modelo va en gramos)."""
    v = getattr(p.per100, k)
    return None if v is None else round(v * 1000, 1) if k == "sodium" else v


def _row(k, o, a):
    ov, av = _view(o, k), _view(a, k)
    pct = round((av - ov) / ov * 100) if ov not in (None, 0) and av is not None else None
    return {"nutriente": LABELS[k][0], "antes": ov, "despues": av, "unidad": LABELS[k][1],
            "cambio_pct": pct, "fuente_antes": SOURCE_NAMES.get(o.source or "", "Fuente no especificada"),
            "fuente_despues": SOURCE_NAMES.get(a.source or "", "Fuente no especificada")}


def _explain(orig, alt) -> list:
    """Los componentes que más explican la mejora, con el valor antes/después y su fuente."""
    out = []
    for k, w in sorted(alt.contribs.items(), key=lambda kv: kv[1], reverse=True):
        if w < 0.03:
            continue
        if k in LABELS:
            out.append({**_row(k, orig, alt), "aporte": w})
        elif k == "nova":
            out.append({"nutriente": "Procesamiento (NOVA)", "antes": orig.nova, "despues": alt.nova, "unidad": "", "aporte": w})
        elif k == "nutriscore":
            out.append({"nutriente": "Nutri-Score", "antes": orig.nutriscore, "despues": alt.nutriscore, "unidad": "", "aporte": w})
    return out[:4]


def _tradeoffs(orig, alt) -> list:
    """Nutrientes visibles que empeoran con el cambio: se cuentan, no se esconden."""
    out = []
    for k in DISPLAY:
        ov, av = _view(orig, k), _view(alt, k)
        if ov is None or av is None:
            continue
        if k in LOWER and av > ov:
            out.append({**_row(k, orig, alt), "clave": k, "tipo": "empeora"})
        elif k in ("fiber", "protein") and av < ov:
            out.append({**_row(k, orig, alt), "clave": k, "tipo": "disminuye"})
    return out


def _missing(p) -> list:
    return [LABELS[k][0] for k in DISPLAY if getattr(p.per100, k) is None]


def _same_product_different_size(orig, cand) -> bool:
    """Detecta si dos productos son probablemente el mismo producto pero con distinto tamaño de paquete.

    Se considera mismo producto si comparten marca y nombre base (ignorando
    modificadores de tamaño como '500ml', '1L', 'familiar', 'individual', etc.)
    pero tienen porciones declaradas diferentes.
    """
    import re as _re

    def _strip_size(s: str) -> str:
        s = norm(s)
        # quita tokens que indican tamaño/presentación
        s = _re.sub(r"\b(\d+\s*(ml|l|g|kg|cl|oz|fl\s*oz|pack|unidad|und|pzs|pcs|botella|lata|botellas|latas|caja|cajas|paquete|paquetes|bolsa|bolsas|botella|individual|familiar|maxi|mini|grande|peque|x\d+))\b", " ", s)
        s = _re.sub(r"\s+", " ", s).strip()
        return s

    o_base = _strip_size(orig.name or "")
    c_base = _strip_size(cand.name or "")
    same_brand = norm(orig.brand or "") == norm(cand.brand or "")
    same_base = o_base == c_base and len(o_base) > 3
    diff_size = (orig.serving_g is not None and cand.serving_g is not None
                 and abs(orig.serving_g - cand.serving_g) > 0)
    return bool(same_brand and same_base and diff_size)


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


def run_swap(off, q, prefs=Prefs(), code=None, serving=None, freq=3.0, country_tag="", strict_country: bool = True, criterion="balanced"):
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
        "criterion": criterion if criterion in CRITERIA else "balanced",
        "missing": {"original": _missing(orig)},
        "provenance": {"original": SOURCE_NAMES.get(orig.source or "", "Fuente no especificada")},
    }
    focus = CRITERIA.get(criterion)   # nutriente prioritario; None = equilibrado

    # Sin los datos centrales (o con datos inconsistentes) no hay ganador:
    # mejor decirlo que recomendar a ciegas.
    needed = list(prof["core"]) + ([focus] if focus and focus not in prof["core"] else [])
    lacks = [LABELS[k][0] for k in needed if getattr(orig.per100, k) is None]
    if lacks or not orig.trusted:
        why = ("los datos del producto original parecen inconsistentes" if not orig.trusted
               else "a tu producto le faltan datos de " + ", ".join(lacks))
        return {**base, "alternative": None, "others": [],
                "message": f"No hay información suficiente para decidir: {why}. Sin esos valores, cualquier ganador sería una suposición."}

    pool = [c for c in cands if focus is None or getattr(c.per100, focus) is not None]
    if focus:
        def gain(c):
            o, a = getattr(orig.per100, focus), getattr(c.per100, focus)
            return (o - a) if focus in LOWER else (a - o)
        ranked = sorted(pool, key=lambda c: (gain(c), c.utility or 0), reverse=True)[:5]
    else:
        ranked = sorted(pool, key=lambda c: c.utility, reverse=True)[:5]
    if not ranked:
        empty_msg = (
            f"Ningún candidato parecido tiene dato de {LABELS[focus][0].lower()}: no hay información suficiente para decidir con ese criterio."
            if focus and cands else
            f"No encontré una alternativa suficientemente parecida y claramente mejor disponible en {c_info['name']}."
            if active_country
            else "No encontré una alternativa suficientemente parecida y claramente mejor. Es mejor no cambiarte a algo que no respete tu antojo."
        )
        return {**base, "alternative": None, "others": [], "message": empty_msg}
    shortlist = [c for c in ranked if c.utility >= ranked[0].utility - MARGIN][:5]

    # Protección: nunca declarar un producto "más saludable" por un solo nutriente.
    # Requiere que al menos dos nutrientes relevantes mejoren (o uno mejore claramente y no haya empeoramientos graves).
    def _multi_nutrient_ok(c) -> bool:
        bad_improved = sum(1 for n in ("sugar", "kcal", "sat_fat", "sodium")
                           if getattr(orig.per100, n) is not None and getattr(c.per100, n) is not None
                           and getattr(c.per100, n) < getattr(orig.per100, n))
        good_improved = sum(1 for n in ("fiber", "protein")
                            if getattr(orig.per100, n) is not None and getattr(c.per100, n) is not None
                            and getattr(c.per100, n) > getattr(orig.per100, n))
        # al menos dos mejoras claras, o una mejora clara + NOVA/Nutri-Score a favor
        ns_better = (orig.nutriscore and c.nutriscore and NS_RANK[c.nutriscore] > NS_RANK[orig.nutriscore])
        nova_better = (orig.nova and c.nova and c.nova < orig.nova)
        return (bad_improved + good_improved) >= 2 or ((bad_improved + good_improved) >= 1 and (ns_better or nova_better))

    # Filtra candidatos que son el mismo producto con distinto tamaño de paquete.
    shortlist = [c for c in shortlist if not _same_product_different_size(orig, c)]

    if not shortlist:
        return {**base, "alternative": None, "others": [],
                "message": "Las alternativas encontradas son el mismo producto en distinto formato o no mejoran lo suficiente para justificar un cambio."}

    ai = choose_with_ai(orig, shortlist, off.store) if len(shortlist) > 1 and not focus else None
    best = next((c for c in shortlist if ai and c.id == str(ai["producto_recomendado_id"])), ranked[0])

    # Si el mejor elegido no pasa la protección de multi-nutriente, busca el siguiente que sí lo haga.
    if not _multi_nutrient_ok(best):
        fallback = next((c for c in shortlist if _multi_nutrient_ok(c)), None)
        if fallback:
            best = fallback
            explain = _explain(orig, best)
        else:
            return {**base, "alternative": None, "others": [],
                    "message": "No encontré una alternativa claramente mejor en varios nutrientes: cualquier cambio sería una suposición basada en un solo dato."}
    else:
        explain = _explain(orig, best)
    if best.level > 0:
        warnings.append(f"No hubo suficientes alternativas en la subcategoría exacta; se amplió a «{best.matched_category}».")
    if active_country and not matches_country(best.countries, active_country):
        warnings.append(f"No está confirmado como vendido en {c_info['name']}.")
    auto = "Misma subcategoría con " + ", ".join(
        f'{e["nutriente"].lower()} {e["antes"]}→{e["despues"]} {e["unidad"]}'.strip() for e in explain[:2]) + " por cada 100 g/ml."
    if focus:
        fr = _row(focus, orig, best)
        auto = (f"Priorizando {LABELS[focus][0].lower()}: {fr['antes']}→{fr['despues']} {fr['unidad']}".strip()
                + f" ({fr['cambio_pct']}%) por cada 100 g/ml. " + auto[0].lower() + auto[1:])
    return {**base, "alternative": best.to_dict(), "others": [c.to_dict() for c in ranked if c is not best][:2],
            "deltas": deltas(orig, best), "explain": explain, "tradeoffs": _tradeoffs(orig, best),
            "missing": {**base["missing"], "alternative": _missing(best)},
            "provenance": {**base["provenance"], "alternative": SOURCE_NAMES.get(best.source or "", "Fuente no especificada")},
            "impact": _impact(orig, best, serving, freq),
            "reason": (ai or {}).get("razon_corta") or auto,
            "similarity": "Alto" if best.similarity >= 0.85 else "Medio", "confidence": confidence(best),
            "source": "ia" if ai else "scoring"}
