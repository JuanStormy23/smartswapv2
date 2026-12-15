"""SmartSwap v2: API JSON (/api/swap) y página HTML (Jinja2 + static)."""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

load_dotenv()

from .catalog import build_chain  # noqa: E402
from .countries import COUNTRIES, country_info, normalize_country  # noqa: E402
from .off_client import OFFError  # noqa: E402
from .prefs import ALLERGENS, Prefs  # noqa: E402
from .service import run_swap  # noqa: E402
from .store import Store  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

app = FastAPI(title="SmartSwap")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

j2_env = Environment(
    loader=FileSystemLoader(str(BASE_DIR / "templates")),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _fmt_num(value):
    """Números legibles en español: 1 decimal y coma decimal (10,6)."""
    if value is None:
        return "—"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{round(float(value), 1):g}".replace(".", ",")
    return value


j2_env.filters["num"] = _fmt_num
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

store = Store()
off = build_chain(store)
RATE_LIMIT = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
_hits = defaultdict(deque)

AL_ES = {
    "gluten": "Gluten",
    "milk": "Leche",
    "eggs": "Huevo",
    "peanuts": "Maní",
    "nuts": "Frutos secos",
    "soybeans": "Soya",
    "fish": "Pescado",
    "sesame-seeds": "Sésamo",
    "crustaceans": "Crustáceos",
    "molluscs": "Moluscos",
    "mustard": "Mostaza",
    "celery": "Apio",
    "lupin": "Altramuces",
    "sulphur-dioxide-and-sulphites": "Sulfitos",
}

PROFILE_ES = {
    "beverage": "Bebidas",
    "salty_snack": "Snacks salados",
    "sweet": "Dulces y postres",
    "dairy": "Lácteos",
    "cereal": "Cereales y pan",
    "general": "General",
}


def _client_ip(request: Request) -> str:
    for header in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
        val = request.headers.get(header)
        if val:
            ip = val.split(",")[0].strip()
            if ip:
                return ip
    return request.client.host if request.client else "?"


def _check_rate(request: Request) -> None:
    ip = _client_ip(request)
    now = time.monotonic()
    if len(_hits) > 4096:
        stale = [k for k, dq in _hits.items() if not dq or now - dq[-1] > 60]
        for k in stale:
            del _hits[k]
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        raise HTTPException(
            429,
            "Demasiadas consultas; intenta en un minuto.",
            headers={"Retry-After": "60"},
        )
    q.append(now)


def _prefs(avoid: List[str], diet: str) -> Prefs:
    items = {a.strip() for chunk in avoid for a in chunk.split(",")}
    return Prefs(
        frozenset(a for a in items if a in ALLERGENS),
        diet if diet in ("vegan", "vegetarian") else "",
    )


def _resolve_country(country: Optional[str]) -> str:
    if country is None:
        return off.country
    return normalize_country(country)


def _swap(q, code, avoid, diet, serving, freq, country: Optional[str] = None, criterion: str = "balanced"):
    active_country = _resolve_country(country)
    return run_swap(off, q, _prefs(avoid, diet), code or None, serving, freq, active_country, criterion=criterion)


def _num(s, default=None):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def render_page(
    q: str = "",
    result=None,
    error: Optional[str] = None,
    code: str = "",
    avoid: List[str] | tuple = (),
    diet: str = "",
    serving: str = "",
    freq: str = "3",
    country: Optional[str] = None,
    criterion: str = "balanced",
) -> str:
    active_country = _resolve_country(country)
    c_info = country_info(active_country)
    template = j2_env.get_template("home.html")
    return template.render(
        q=q,
        code=code,
        result=result,
        error=error,
        avoid_checked=set(_prefs(list(avoid), diet).avoid),
        allergens=list(AL_ES.items()),
        diet=diet if diet in ("vegan", "vegetarian") else "",
        serving=serving or "",
        freq=freq or "3",
        criterion=criterion if criterion in ("balanced", "sugar", "kcal", "sodium", "sat_fat", "protein", "fiber") else "balanced",
        country=active_country or "all",
        country_info=c_info,
        countries=COUNTRIES,
        profile_es=PROFILE_ES,
    )


@app.get("/health")
def health():
    ok = store.ping()
    return {"status": "ok" if ok else "degraded"}


@app.get("/manifest.json")
def manifest():
    return FileResponse(str(ROOT_DIR / "manifest.json"), media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse(str(BASE_DIR / "static" / "sw.js"), media_type="application/javascript")


@app.get("/favicon.ico")
def favicon():
    return FileResponse(str(BASE_DIR / "static" / "icon.svg"), media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    q: str = "",
    code: str = "",
    avoid: List[str] = Query(default=[]),
    diet: str = "",
    serving: str = "",
    freq: str = "3",
    country: Optional[str] = Query(default=None, max_length=60),
    criterion: str = Query("balanced", pattern="^(balanced|sugar|kcal|sodium|sat_fat|protein|fiber)$"),
):
    result = None
    error = None
    q = (q or "").strip()[:100]
    code = code.strip() if code and code.strip().isdigit() and len(code.strip()) <= 14 else ""

    if len(q) >= 2 or len(code) >= 8:
        _check_rate(request)
        sv = _num(serving)
        sv = sv if sv and 1 <= sv <= 5000 else None
        fr = _num(freq, 3.0)
        fr = min(max(fr, 0.0), 50.0)
        try:
            result = _swap(q or code, code, avoid, diet, sv, fr, country, criterion)
        except (LookupError, OFFError) as e:
            error = str(e)

    return HTMLResponse(
        content=render_page(
            q=q,
            result=result,
            error=error,
            code=code,
            avoid=avoid,
            diet=diet,
            serving=serving,
            freq=freq,
            country=country,
            criterion=criterion,
        )
    )


@app.get("/api/swap")
def api_swap(
    request: Request,
    q: str = Query("", max_length=100),
    code: str = Query("", pattern=r"^\d{0,14}$"),
    avoid: List[str] = Query(default=[]),
    diet: str = Query("", pattern="^(|vegan|vegetarian)$"),
    serving: Optional[float] = Query(None, ge=1, le=5000),
    freq: float = Query(3.0, ge=0, le=50),
    country: Optional[str] = Query(default=None, max_length=60),
    criterion: str = Query("balanced", pattern="^(balanced|sugar|kcal|sodium|sat_fat|protein|fiber)$"),
):
    q = q.strip()
    if len(q) < 2 and len(code) < 8:
        raise HTTPException(422, "Ingresa al menos 2 caracteres o un código de barras válido.")
    _check_rate(request)
    try:
        return _swap(q or code, code, avoid, diet, serving, freq, country, criterion)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except OFFError as e:
        raise HTTPException(503, str(e), headers={"Retry-After": "30"})


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)
