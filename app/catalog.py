"""Encadena catálogos: OFF primero y USDA solo si OFF no encuentra el producto."""
from __future__ import annotations

import os

from .off_client import OFFClient, OFFError
from .usda import USDAClient, USDAError


class Chain:
    def __init__(self, providers):
        self.providers = [p for p in providers if p]
        self.store = self.providers[0].store
        self.country = getattr(self.providers[0], "country", "")
        self.lang = getattr(self.providers[0], "lang", "es")

    def find_product(self, query, code=None, country=None, budget=None):
        error = None
        for p in self.providers:
            try:
                found = p.find_product(query, code, country=country, budget=budget)
            except (OFFError, USDAError) as e:
                error = e
                continue
            if found[0] is not None:
                return found
        if error:
            raise error
        return None, [], False

    def find_candidates(self, *args, **kwargs):
        # shortcut: las alternativas siguen saliendo de OFF, el único con árbol de categorías;
        # sin esa taxonomía solo se puede encontrar el producto original, no sustituirlo.
        return self.providers[0].find_candidates(*args, **kwargs)


def build_chain(store) -> Chain:
    """FOOD_PROVIDERS=off,usda (por defecto) o solo los que tengan clave disponible."""
    names = [n.strip() for n in os.getenv("FOOD_PROVIDERS", "").split(",") if n.strip()]
    if not names:
        names = ["off", "usda"] if os.getenv("USDA_API_KEY") else ["off"]
    clients = []
    for name in names:
        if name == "off":
            clients.append(OFFClient(store))
        elif name == "usda" and os.getenv("USDA_API_KEY"):
            clients.append(USDAClient(store))
    return Chain(clients or [OFFClient(store)])
