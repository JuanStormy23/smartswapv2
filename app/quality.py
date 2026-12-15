"""Validación de plausibilidad: Open Food Facts es colaborativo y trae errores."""
from __future__ import annotations

from .models import Product

FATAL = {"macros>100", "kcal_incoherente"}  # el producto completo deja de ser confiable


def validate(p: Product) -> Product:
    """Anula valores imposibles y marca la ficha como no confiable si es incoherente. Idempotente."""
    n, issues = p.per100, []

    def out_of_range(v, hi):
        return v is not None and not (0 <= v <= hi)

    for k in ("sugar", "sat_fat", "protein", "fiber", "carbs", "fat"):
        if out_of_range(getattr(n, k), 100):
            setattr(n, k, None)
            issues.append(f"{k}_fuera_de_rango")
    if out_of_range(n.sodium, 40):       # gramos; la sal pura tiene ~39 g de sodio
        n.sodium = None
        issues.append("sodio_fuera_de_rango")
    if out_of_range(n.kcal, 900):
        n.kcal = None
        issues.append("kcal_fuera_de_rango")
    if n.sugar is not None and n.carbs is not None and n.sugar > n.carbs + 0.5:
        n.sugar = None
        issues.append("azucar>carbohidratos")
    if n.sat_fat is not None and n.fat is not None and n.sat_fat > n.fat + 0.5:
        n.sat_fat = None
        issues.append("saturada>grasa")
    macros = [v for v in (n.carbs, n.fat, n.protein, n.fiber) if v is not None]
    if macros and sum(macros) > 105:
        issues.append("macros>100")
    if None not in (n.kcal, n.carbs, n.fat, n.protein):
        est = 4 * n.carbs + 9 * n.fat + 4 * n.protein + 2 * (n.fiber or 0)
        if abs(n.kcal - est) > max(30, 0.4 * est):
            issues.append("kcal_incoherente")
    p.issues = issues
    p.trusted = not (FATAL & set(issues))
    return p
