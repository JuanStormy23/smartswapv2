"""Cliente resiliente de Open Food Facts: caché SQLite, reintentos, control de tasa y modo degradado."""
from __future__ import annotations

import os
import random
import re
import threading
import time
from collections import deque
from urllib.parse import urlencode

import httpx

from .countries import DEFAULT_COUNTRY, matches_country, normalize_country
from .models import GENERIC_TAGS, Per100, Product
from .scoring import match_score

BASE = "https://world.openfoodfacts.org"
# Espejos del mismo API: si un host no responde (red/DNS), se prueba el siguiente.
HOSTS = [h.strip().rstrip("/") for h in os.getenv(
    "OFF_HOSTS", f"{BASE},https://es.openfoodfacts.org,https://us.openfoodfacts.org").split(",") if h.strip()]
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
        ingredients_known="en:ingredients-completed" in states, source="off")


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
        self.http = client or httpx.Client(timeout=httpx.Timeout(8.0, connect=4.0))
        self.ttl_scale = ttl_scale
        # OFF limita por IP: 10 búsquedas/min y 15 lecturas de producto/min. Se usan
        # cubos separados con margen; `max_calls` se mantiene por compatibilidad.
        legacy = max_calls if max_calls is not None else os.getenv("OFF_MAX_CALLS")
        self.search_limit = int(legacy or os.getenv("OFF_MAX_SEARCH_CALLS", "8"))
        self.product_limit = int(legacy or os.getenv("OFF_MAX_PRODUCT_CALLS", "12"))
        self.max_wait = max_wait if max_wait is not None else float(os.getenv("OFF_MAX_WAIT", "12.0"))
        self.sleep = sleep
        self._buckets = {"search": deque(), "product": deque()}
        self._lock = threading.Lock()
        self._key_locks = [threading.Lock() for _ in range(64)]   # evita pedir lo mismo dos veces a la vez
        self._fail_streak, self._breaker_until = 0, 0.0
        self._breaker_seconds = float(os.getenv("OFF_BREAKER_SECONDS", "60"))
        self.hosts = HOSTS

    # ---- red: control de tasa + reintentos ----
    @staticmethod
    def _bucket_for(path: str) -> str:
        return "product" if path.startswith("/api/v2/product/") else "search"

    def _throttle(self, path: str) -> None:
        """Reserva un turno en el cubo del endpoint (sin dormir con el candado tomado)."""
        kind = self._bucket_for(path)
        limit = self.search_limit if kind == "search" else self.product_limit
        with self._lock:
            now = time.monotonic()
            bucket = self._buckets[kind]
            while bucket and now - bucket[0] >= 60:
                bucket.popleft()
            wait = 0.0
            if len(bucket) >= limit:
                wait = 60 - (now - bucket[0])
                if wait > self.max_wait:
                    raise OFFError("Límite de consultas de Open Food Facts alcanzado; intenta en un minuto.")
            bucket.append(now + wait)
        if wait > 0:
            self.sleep(wait)

    def _fetch(self, path: str, params: dict) -> dict:
        if time.monotonic() < self._breaker_until:
            raise OFFError("Open Food Facts está saturado; usando datos guardados.")
        last = OFFError("Open Food Facts no respondió")
        for attempt in range(2):
            self._throttle(path)
            delay = 0.4 * 2 ** attempt + random.uniform(0, 0.25)
            try:
                r = self._request(path, params)
            except httpx.TransportError as e:                    # timeout o sin conexión
                last = OFFError(f"Sin conexión con Open Food Facts: {e}")
            else:
                if r.status_code == 429 or r.status_code >= 500:
                    last = OFFError(f"Open Food Facts respondió {r.status_code}")
                    retry_after = _retry_after(r, delay)
                    if retry_after > self.max_wait:     # no colgar la petición: breaker y a datos locales
                        self._breaker_until = time.monotonic() + retry_after
                        raise last
                    delay = retry_after
                elif r.status_code >= 400:
                    raise OFFError(f"Open Food Facts respondió {r.status_code}")
                else:
                    try:
                        data = r.json()
                    except ValueError as e:
                        raise OFFError("Respuesta inválida de Open Food Facts") from e
                    self._fail_streak = 0
                    return data
            self._fail_streak += 1
            if self._fail_streak >= 3:                           # deja de insistir y responde local
                self._breaker_until = time.monotonic() + self._breaker_seconds
                self._fail_streak = 0
                raise last
            if attempt == 0 and delay > 0:
                self.sleep(delay)
        raise last

    def _request(self, path: str, params: dict):
        """GET contra el primer espejo que acepte la conexión; los errores HTTP no rotan host."""
        error = None
        for host in self.hosts:
            try:
                return self.http.get(host + path, params=params, headers={"User-Agent": self.ua})
            except httpx.TransportError as e:
                error = e
        raise error or httpx.TransportError("sin hosts de Open Food Facts")

    def _get(self, path: str, params: dict, ttl: float, budget: list | None = None):
        """-> (datos, stale). Caché SQLite con TTL y stale-if-error con procedencia explícita."""
        key = path + "?" + urlencode(sorted(params.items()))
        limit = ttl * self.ttl_scale
        cached, age = self.store.kv_get("http", key)
        if cached is not None and age < limit:
            return cached, False
        with self._key_locks[hash(key) % 64]:
            cached, age = self.store.kv_get("http", key)       # otro hilo pudo haberlo llenado
            if cached is not None and age < limit:
                return cached, False
            if budget is not None:
                if budget[0] <= 0:
                    raise OFFError("Se alcanzó el presupuesto de consultas por búsqueda.")
                budget[0] -= 1
            try:
                data = self._fetch(path, params)
            except OFFError:
                if cached is not None:
                    return cached, True
                raise
            self.store.kv_set("http", key, data)
            return data, False

    # ---- producto original ----
    def find_product(self, query: str, code: str | None = None, country: str | None = None,
                     budget: list | None = None):
        """-> (mejor coincidencia | None, otras coincidencias, modo_degradado)."""
        q = (code or query).strip()
        active_country = self.country if country is None else normalize_country(country)
        degraded = False
        try:
            if BARCODE.match(q):
                data, stale = self._get(f"/api/v2/product/{q}.json", {"fields": FIELDS}, TTL_PRODUCT, budget)
                degraded = degraded or stale
                prods = [parse_product(data["product"], self.lang)] if data.get("status") == 1 else []
            else:
                # La API v2 no tiene búsqueda de texto; para eso se usa la v1.
                base_params = {"search_terms": q, "search_simple": 1, "action": "process",
                               "json": 1, "page_size": 15, "fields": FIELDS}
                if active_country:
                    scoped_params = {**base_params, "tagtype_0": "countries",
                                     "tag_contains_0": "contains", "tag_0": active_country}
                    data, stale = self._get("/cgi/search.pl", scoped_params, TTL_SEARCH, budget)
                    degraded = degraded or stale
                    prods = [parse_product(r, self.lang) for r in data.get("products", [])]
                    if not any(p.id and p.is_usable() for p in prods):
                        data, stale = self._get("/cgi/search.pl", base_params, TTL_SEARCH, budget)
                        degraded = degraded or stale
                        prods = [parse_product(r, self.lang) for r in data.get("products", [])]
                else:
                    data, stale = self._get("/cgi/search.pl", base_params, TTL_SEARCH, budget)
                    degraded = degraded or stale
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
        prods.sort(key=lambda p: match_score(q, p), reverse=True)
        return (prods[0], prods[1:5], degraded) if prods else (None, [], degraded)

    # ---- candidatos de la misma subcategoría ----
    def load_category(self, tag: str, page: int = 1, country: str | None = None,
                      budget: list | None = None) -> bool:
        """Descarga una página de la categoría (filtrada por país si está activo). -> stale."""
        active_country = self.country if country is None else normalize_country(country)
        params = {"categories_tags": tag, "page_size": 50, "page": page, "fields": FIELDS}
        if active_country:
            params["countries_tags_en"] = active_country
        data, stale = self._get("/api/v2/search", params, TTL_CATEGORY, budget)
        self.store.upsert_products([p for p in (parse_product(r, self.lang) for r in data.get("products", []))
                                    if p.id])
        return stale

    def find_candidates(self, orig: Product, accept, wanted: int = 5, max_levels: int = 3,
                        country: str | None = None, budget: list | None = None):
        """-> (candidatos que pasan `accept`, modo_degradado). Sube de nivel solo si faltan candidatos."""
        from .quality import validate
        tags = [t for t in reversed(orig.categories) if t not in GENERIC_TAGS][:max_levels]
        found, names, degraded, error = {}, {f"{orig.brand}|{orig.name}".lower()}, False, None
        active_country = self.country if country is None else normalize_country(country)
        for level, tag in enumerate(tags):               # de la subcategoría más específica a la más general
            # Copia local primero: si ya hay suficientes candidatos del país, no se golpea la API.
            local = self.store.products_by_tag(tag)
            if active_country:
                local = [p for p in local if matches_country(p.countries, active_country)]
            if len(local) < wanted:
                try:
                    degraded = self.load_category(tag, country=country, budget=budget) or degraded
                except OFFError as e:                    # se sigue con la copia local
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
