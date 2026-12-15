"""Cliente resiliente de Open Food Facts: caché SQLite, reintentos, control de tasa y modo degradado."""
from __future__ import annotations

import math
import os
import re
import threading
import time
from urllib.parse import urlencode

import ssl

import httpx

from .countries import DEFAULT_COUNTRY, matches_country, normalize_country
from .models import GENERIC_TAGS, Per100, Product
from .scoring import norm, tokens

BASE = "https://world.openfoodfacts.org"
FIELDS = ("code,product_name,product_name_es,product_name_en,generic_name,brands,categories_tags,"
          "countries_tags,allergens_tags,ingredients_analysis_tags,states_tags,nutriments,nutriscore_grade,"
          "nova_group,image_front_small_url,unique_scans_n,serving_quantity")
BARCODE = re.compile(r"^\d{8,14}$")
# Tiempos de caché aumentados: productos y categorías rara vez cambian.
TTL_PRODUCT = int(os.getenv("OFF_TTL_PRODUCT", str(30 * 86400)))      # 30 días
TTL_SEARCH = int(os.getenv("OFF_TTL_SEARCH", str(7 * 86400)))         # 7 días
TTL_CATEGORY = int(os.getenv("OFF_TTL_CATEGORY", str(30 * 86400)))    # 30 días


class OFFError(Exception):
    """Fallo al consultar Open Food Facts."""


def _num(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def parse_product(raw: dict, lang: str = "es") -> Product:
    n = raw.get("nutriments") or {}
    states = raw.get("states_tags") or []
    names = []
    for key in (f"product_name_{lang}", "product_name", "product_name_en", "generic_name"):
        v = raw.get(key)
        if isinstance(v, str) and v.strip() and v.strip() not in names:
            names.append(v.strip())
    kcal = _num(n.get("energy-kcal_100g"))
    if kcal is None and _num(n.get("energy_100g")) is not None:      # solo kJ
        kcal = round(_num(n["energy_100g"]) / 4.184, 1)
    sodium, salt = _num(n.get("sodium_100g")), _num(n.get("salt_100g"))
    if sodium is None and salt is not None:                           # solo sal
        sodium = round(salt / 2.5, 3)
    grade, nova = (raw.get("nutriscore_grade") or "").upper(), _num(raw.get("nova_group"))
    image = raw.get("image_front_small_url") or ""
    return Product(
        id=str(raw.get("code", "")), name=names[0] if names else "",
        brand=(raw.get("brands") or "").split(",")[0].strip(), aliases=names[1:],
        categories=raw.get("categories_tags") or [], countries=raw.get("countries_tags") or [],
        allergens=raw.get("allergens_tags") or [], analysis=raw.get("ingredients_analysis_tags") or [],
        image=image if image.startswith("https://images.openfoodfacts.") else None,   # evita URLs arbitrarias
        nutriscore=grade if grade in tuple("ABCDE") else None, nova=int(nova) if nova else None,
        per100=Per100(kcal=kcal, sugar=_num(n.get("sugars_100g")), sat_fat=_num(n.get("saturated-fat_100g")),
                      sodium=sodium, protein=_num(n.get("proteins_100g")), fiber=_num(n.get("fiber_100g")),
                      carbs=_num(n.get("carbohydrates_100g")), fat=_num(n.get("fat_100g"))),
        popularity=int(_num(raw.get("unique_scans_n")) or 0), serving_g=_num(raw.get("serving_quantity")),
        ingredients_known="en:ingredients-completed" in states)


def _retry_after(r, default: float) -> float:
    try:
        return float(r.headers.get("Retry-After", default))
    except ValueError:
        return default


class OFFClient:
    def __init__(self, store, user_agent=None, country=None, lang=None, client=None,
                 ttl_scale=1.0, max_calls=None, max_wait=None, sleep=time.sleep):
        self.store = store
        self.ua = user_agent or os.getenv("OFF_USER_AGENT", "SmartSwap/0.2 (smartswap-app@proton.me)")
        raw_country = country if country is not None else os.getenv("OFF_COUNTRY", DEFAULT_COUNTRY)
        self.country = normalize_country(raw_country)
        self.lang = lang or os.getenv("OFF_LANG", "es")
        self.http = client or httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0), verify=False)
        self.ttl_scale = ttl_scale
        # Límites más relajados por defecto (20 req/min) y espera de hasta 30s
        self.max_calls = max_calls if max_calls is not None else int(os.getenv("OFF_MAX_CALLS", "20"))
        self.max_wait = max_wait if max_wait is not None else float(os.getenv("OFF_MAX_WAIT", "30.0"))
        self.sleep = sleep
        self._calls, self._lock = [], threading.Lock()
        self._key_locks = [threading.Lock() for _ in range(64)]   # evita pedir lo mismo dos veces a la vez

    # ---- red: control de tasa + reintentos ----
    def _throttle(self):
        """Reserva un turno sin dormir con el candado tomado (OFF: ~10 búsquedas/min por IP)."""
        with self._lock:
            now = time.monotonic()
            self._calls = [t for t in self._calls if now - t < 60]
            wait = 0.0
            if len(self._calls) >= self.max_calls:
                wait = 60 - (now - self._calls[len(self._calls) - self.max_calls])
                if wait > self.max_wait:
                    raise OFFError("Límite de consultas de Open Food Facts alcanzado; intenta en un minuto.")
            self._calls.append(now + wait)
        if wait > 0:
            self.sleep(wait)

    def _fetch(self, path: str, params: dict) -> dict:
        last = OFFError("Open Food Facts no respondió")
        for attempt in range(3):
            self._throttle()
            delay = 0.5 * 3 ** attempt
            try:
                r = self.http.get(BASE + path, params=params, headers={"User-Agent": self.ua})
            except httpx.TransportError as e:                    # timeout o sin conexión
                last = OFFError(f"Sin conexión con Open Food Facts: {e}")
            else:
                if r.status_code == 429 or r.status_code >= 500:
                    last, delay = OFFError(f"Open Food Facts respondió {r.status_code}"), _retry_after(r, delay)
                elif r.status_code >= 400:
                    raise OFFError(f"Open Food Facts respondió {r.status_code}")
                else:
                    try:
                        return r.json()
                    except ValueError as e:
                        raise OFFError("Respuesta inválida de Open Food Facts") from e
            if attempt < 2:
                self.sleep(min(delay, 10))
        raise last

    def _get(self, path: str, params: dict, ttl: float) -> dict:
        """Caché SQLite con TTL; si la API falla se sirve el dato viejo (stale-if-error)."""
        key = path + "?" + urlencode(sorted(params.items()))
        limit = ttl * self.ttl_scale
        cached, age = self.store.kv_get("http", key)
        if cached is not None and age < limit:
            return cached
        with self._key_locks[hash(key) % 64]:
            cached, age = self.store.kv_get("http", key)       # otro hilo pudo haberlo llenado
            if cached is not None and age < limit:
                return cached
            try:
                data = self._fetch(path, params)
            except OFFError:
                if cached is not None:
                    return cached
                raise
            self.store.kv_set("http", key, data)
            return data

    # ---- producto original ----
    @staticmethod
    def _match_score(q: str, p: Product) -> float:
        qt = tokens(q, modifiers=True)
        pt = tokens(p.name, p.brand, *p.aliases, modifiers=True)
        overlap = len(qt & pt) / len(qt) if qt else 0.0
        exact = 1.0 if norm(q) in {norm(p.name), *map(norm, p.aliases)} else 0.0
        return 2 * overlap + exact + 0.3 * min(1.0, math.log10(1 + p.popularity) / 4)

    def find_product(self, query: str, code: str | None = None, country: str | None = None):
        """-> (mejor coincidencia | None, otras coincidencias, modo_degradado)."""
        q = (code or query).strip()
        active_country = self.country if country is None else normalize_country(country)
        degraded = False
        try:
            if BARCODE.match(q):
                data = self._get(f"/api/v2/product/{q}.json", {"fields": FIELDS}, TTL_PRODUCT)
                prods = [parse_product(data["product"], self.lang)] if data.get("status") == 1 else []
            else:
                # La API v2 no tiene búsqueda de texto; para eso se usa la v1.
                base_params = {"search_terms": q, "search_simple": 1, "action": "process",
                               "json": 1, "page_size": 15, "fields": FIELDS}
                if active_country:
                    scoped_params = {**base_params, "tagtype_0": "countries",
                                     "tag_contains_0": "contains", "tag_0": active_country}
                    data = self._get("/cgi/search.pl", scoped_params, TTL_SEARCH)
                    prods = [parse_product(r, self.lang) for r in data.get("products", [])]
                    if not any(p.id and p.is_usable() for p in prods):
                        data = self._get("/cgi/search.pl", base_params, TTL_SEARCH)
                        prods = [parse_product(r, self.lang) for r in data.get("products", [])]
                else:
                    data = self._get("/cgi/search.pl", base_params, TTL_SEARCH)
                    prods = [parse_product(r, self.lang) for r in data.get("products", [])]
        except OFFError:
            local = self.store.search_local(q, limit=40)
            if active_country:
                scoped = [p for p in local if matches_country(p.countries, active_country)]
                prods = scoped or local
            else:
                prods = local
            degraded = True
            if not prods:
                raise
        prods = [p for p in prods if p.id and p.is_usable()]
        self.store.upsert_products(prods)
        prods.sort(key=lambda p: self._match_score(q, p), reverse=True)
        return (prods[0], prods[1:5], degraded) if prods else (None, [], degraded)

    # ---- candidatos de la misma subcategoría ----
    def load_category(self, tag: str, page: int = 1, country: str | None = None) -> None:
        """Descarga una página de la categoría (filtrada por país si está activo) y la guarda en SQLite."""
        active_country = self.country if country is None else normalize_country(country)
        params = {"categories_tags": tag, "page_size": 100, "page": page, "fields": FIELDS}
        if active_country:
            params["countries_tags_en"] = active_country
        data = self._get("/api/v2/search", params, TTL_CATEGORY)
        self.store.upsert_products([p for p in (parse_product(r, self.lang) for r in data.get("products", []))
                                    if p.id])

    def find_candidates(self, orig: Product, accept, wanted: int = 5, max_levels: int = 3, country: str | None = None):
        """-> (candidatos que pasan `accept`, modo_degradado). Sube de nivel solo si faltan candidatos."""
        from .quality import validate
        tags = [t for t in reversed(orig.categories) if t not in GENERIC_TAGS][:max_levels]
        found, names, degraded, error = {}, {f"{orig.brand}|{orig.name}".lower()}, False, None
        for level, tag in enumerate(tags):               # de la subcategoría más específica a la más general
            try:
                self.load_category(tag, country=country)
            except OFFError as e:                        # se sigue con la copia local
                degraded, error = True, e
            for p in self.store.products_by_tag(tag):
                key = f"{p.brand}|{p.name}".lower()
                if p.id == orig.id or p.id in found or key in names:
                    continue
                if accept(validate(p)):
                    p.matched_category, p.level = tag, level
                    names.add(key)
                    found[p.id] = p
            if len(found) >= wanted:
                break
        if not found and error:
            raise error
        return list(found.values()), degraded
