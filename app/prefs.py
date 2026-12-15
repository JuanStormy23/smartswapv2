"""Preferencias del usuario: alérgenos a evitar y dieta. Seguro por defecto."""
from __future__ import annotations

from dataclasses import dataclass

ALLERGENS = ("gluten", "milk", "eggs", "peanuts", "nuts", "soybeans", "fish", "sesame-seeds",
             "crustaceans", "molluscs", "mustard", "celery", "lupin", "sulphur-dioxide-and-sulphites")


@dataclass(frozen=True)
class Prefs:
    avoid: frozenset = frozenset()
    diet: str = ""  # "", "vegan" o "vegetarian"

    def active(self) -> bool:
        return bool(self.avoid or self.diet)


def allowed(p, prefs: Prefs) -> bool:
    if prefs.avoid:
        # Sin ingredientes verificados no se puede garantizar nada: se excluye.
        if not p.ingredients_known or any(f"en:{a}" in p.allergens for a in prefs.avoid):
            return False
    if prefs.diet:
        ok = {f"en:{prefs.diet}"} | ({"en:vegan"} if prefs.diet == "vegetarian" else set())
        if not ok & set(p.analysis):
            return False
    return True
