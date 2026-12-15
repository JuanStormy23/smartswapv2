"""Catálogo secundario: USDA FoodData Central (datos CC0, clave gratuita por correo).

Misma superficie que `OFFClient` (`find_product`) para poder encadenarse. USDA publica
valores por porción, así que solo se aceptan productos con porción declarada en g/ml.
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import deque

import httpx

from .models import Per100, Product
from .scoring import match_score

BASE = "https://api.nal.usda.gov/fdc/v1"
TTL_SEARCH = int(os.getenv("USDA_TTL_SEARCH", str(7 * 86400)))
SLUG = re.compile(r"[^a-z0-9]+")


class USDAError(Exception):
    """Fallo al consultar USDA FoodData Central."""


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _slug(text: str) -> str:
    return "en:" + SLUG.sub("-", text.lower()).strip("-")


def parse_food(food: dict) -> Product | None:
    """-> Product por 100 g/ml, o None si no hay porción en gramos o falta el nombre/categoría."""
    unit = (food.get("servingSizeUnit") or "").lower()
    size = _num(food.get("servingSize"))
    name = (food.get("description") or "").strip()
    category = (food.get("foodCategory") or "").strip()
    if unit not in ("g", "ml") or not size or size <= 0 or not name or not category:
        return None
    factor = 100.0 / size
    n = food.get("labelNutrients") or {}

    def val(key, scale=1.0):
        v = _num((n.get(key) or {}).get("value"))
        return None if v is None else round(v * factor * scale, 3)

    return Product(
        id=str(food.get("gtinUpc") or food.get("fdcId") or ""),
        name=name[:120], brand=(food.get("brandOwner") or food.get("brandName") or "").strip()[:60],
        categories=[_slug(category)],
        per100=Per100(kcal=val("calories"), sugar=val("sugars"), sat_fat=val("saturatedFat"),
                      sodium=val("sodium", 0.001), protein=val("protein"), fiber=val("fiber"),
                      carbs=val("carbohydrates"), fat=val("fat")),
        serving_g=size if unit == "g" else None,
        source="usda",
    )


class USDAClient:
    def __init__(self, store, api_key=None, client=None, max_calls=None, max_wait=None,
                 sleep=time.sleep):
        self.store = store
        self.key = api_key if api_key is not None else os.getenv("USDA_API_KEY", "")
        self.http = client or httpx.Client(timeout=httpx.Timeout(8.0, connect=4.0))
        self.limit = int(max_calls or os.getenv("USDA_MAX_CALLS", "900"))
        self.max_wait = max_wait if max_wait is not None else float(os.getenv("USDA_MAX_WAIT", "12.0"))
        self.sleep = sleep
        self._calls = deque()
        self._lock = threading.Lock()

    def _throttle(self) -> None:
        wait = 0.0
        with self._lock:
            now = time.monotonic()
            while self._calls and now - self._calls[0] >= 3600:
                self._calls.popleft()
            if len(self._calls) >= self.limit:
                wait = 3600 - (now - self._calls[0])
                if wait > self.max_wait:
                    raise USDAError("Límite de consultas de USDA alcanzado; intenta más tarde.")
            self._calls.append(now + wait)
        if wait > 0:
            self.sleep(wait)

    def _search(self, query: str, budget: list | None = None):
        """-> (datos, stale). Caché SQLite compartida con OFF (claves con prefijo `usda:`)."""
        key = "usda:" + query.lower()
        cached, age = self.store.kv_get("http", key)
        if cached is not None and age < TTL_SEARCH:
            return cached, False
        if not self.key:
            raise USDAError("Falta USDA_API_KEY.")
        if budget is not None:
            if budget[0] <= 0:
                raise USDAError("Se alcanzó el presupuesto de consultas por búsqueda.")
            budget[0] -= 1
        self._throttle()
        try:
            r = self.http.post(f"{BASE}/foods/search", params={"api_key": self.key},
                               json={"query": query, "dataType": ["Branded"], "pageSize": 15})
        except httpx.TransportError as e:
            if cached is not None:
                return cached, True
            raise USDAError(f"Sin conexión con USDA: {e}") from e
        if r.status_code >= 400:
            if cached is not None:
                return cached, True
            raise USDAError(f"USDA respondió {r.status_code}")
        try:
            data = r.json()
        except ValueError as e:
            raise USDAError("Respuesta inválida de USDA") from e
        self.store.kv_set("http", key, data)
        return data, False

    def find_product(self, query: str, code: str | None = None, country: str | None = None,
                     budget: list | None = None):
        """Misma firma que OFFClient: (mejor, otras, degradado)."""
        q = (code or query).strip()
        data, stale = self._search(q, budget)
        prods = [p for p in (parse_food(f) for f in data.get("foods", []))
                 if p and p.id and p.is_usable()]
        prods.sort(key=lambda p: match_score(q, p), reverse=True)
        self.store.upsert_products(prods)
        return (prods[0], prods[1:5], stale) if prods else (None, [], stale)
