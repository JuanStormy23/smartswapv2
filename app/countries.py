"""Catálogo de países en español y normalización de etiquetas Open Food Facts."""
from __future__ import annotations

import unicodedata

DEFAULT_COUNTRY = "colombia"

# (slug_en_off, nombre_es, bandera, aliases_adicionales)
COUNTRIES = [
    ("colombia", "Colombia", "🇨🇴", ("colombia",)),
    ("mexico", "México", "🇲🇽", ("mexico", "mejico")),
    ("spain", "España", "🇪🇸", ("spain", "espana")),
    ("argentina", "Argentina", "🇦🇷", ("argentina",)),
    ("chile", "Chile", "🇨🇱", ("chile",)),
    ("peru", "Perú", "🇵🇪", ("peru",)),
    ("ecuador", "Ecuador", "🇪🇨", ("ecuador",)),
    ("venezuela", "Venezuela", "🇻🇪", ("venezuela",)),
    ("panama", "Panamá", "🇵🇦", ("panama",)),
    ("costa-rica", "Costa Rica", "🇨🇷", ("costa rica",)),
    ("uruguay", "Uruguay", "🇺🇾", ("uruguay",)),
    ("paraguay", "Paraguay", "🇵🇾", ("paraguay",)),
    ("bolivia", "Bolivia", "🇧🇴", ("bolivia",)),
    ("guatemala", "Guatemala", "🇬🇹", ("guatemala",)),
    ("honduras", "Honduras", "🇭🇳", ("honduras",)),
    ("el-salvador", "El Salvador", "🇸🇻", ("el salvador",)),
    ("nicaragua", "Nicaragua", "🇳🇮", ("nicaragua",)),
    ("dominican-republic", "República Dominicana", "🇩🇴", ("republica dominicana", "dominican republic")),
    ("puerto-rico", "Puerto Rico", "🇵🇷", ("puerto rico",)),
    ("cuba", "Cuba", "🇨🇺", ("cuba",)),
    ("united-states", "Estados Unidos", "🇺🇸", ("united states", "estados unidos", "usa", "eeuu")),
    ("canada", "Canadá", "🇨🇦", ("canada",)),
    ("brazil", "Brasil", "🇧🇷", ("brazil", "brasil")),
    ("france", "Francia", "🇫🇷", ("france", "francia")),
    ("germany", "Alemania", "🇩🇪", ("germany", "alemania")),
    ("italy", "Italia", "🇮🇹", ("italy", "italia")),
    ("united-kingdom", "Reino Unido", "🇬🇧", ("united kingdom", "reino unido", "uk")),
    ("portugal", "Portugal", "🇵🇹", ("portugal",)),
    ("netherlands", "Países Bajos", "🇳🇱", ("netherlands", "paises bajos", "holanda")),
    ("switzerland", "Suiza", "🇨🇭", ("switzerland", "suiza")),
    ("belgium", "Bélgica", "🇧🇪", ("belgium", "belgica")),
    ("poland", "Polonia", "🇵🇱", ("poland", "polonia")),
    ("australia", "Australia", "🇦🇺", ("australia",)),
    ("japan", "Japón", "🇯🇵", ("japan", "japon")),
    ("all", "Todos los países (global)", "🌎", ("todos", "global", "all")),
]


def _plain(s: str) -> str:
    txt = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()
    return " ".join(txt.replace("-", " ").split())


_BY_SLUG = {slug: {"slug": slug, "name": name, "flag": flag} for slug, name, flag, _ in COUNTRIES}
_ALIAS_TO_SLUG = {}
_TAG_MATCHERS = {}

for _slug, _name, _flag, _aliases in COUNTRIES:
    _ALIAS_TO_SLUG[_plain(_slug)] = _slug
    _ALIAS_TO_SLUG[_plain(_name)] = _slug
    for _a in _aliases:
        _ALIAS_TO_SLUG[_plain(_a)] = _slug
    _TAG_MATCHERS[_slug] = {_plain(_slug), _plain(_name), *(_plain(a) for a in _aliases)}


def normalize_country(raw: str | None) -> str:
    """Devuelve slug OFF (ej. 'colombia') o '' si es global ('all' / vacío)."""
    val = (raw or "").strip()
    if not val:
        return ""
    if ":" in val:
        val = val.split(":", 1)[1]
    key = _plain(val)
    if key in ("all", "todos", "todos los paises", "global", ""):
        return ""
    return _ALIAS_TO_SLUG.get(key, val.lower().replace(" ", "-"))


def country_info(slug: str | None) -> dict:
    """Metadata UI para un país (si es '' devuelve el modo global)."""
    norm_slug = normalize_country(slug)
    if not norm_slug:
        return _BY_SLUG["all"]
    if norm_slug in _BY_SLUG:
        return _BY_SLUG[norm_slug]
    return {"slug": norm_slug, "name": norm_slug.replace("-", " ").title(), "flag": "🌍"}


def matches_country(product_countries: list, country_slug: str) -> bool:
    """Comprueba si un producto pertenece al país indicado (acepta tags en inglés o español)."""
    slug = normalize_country(country_slug)
    if not slug:
        return True
    accepted = _TAG_MATCHERS.get(slug, {_plain(slug)})
    for tag in product_countries or ():
        clean = tag.split(":", 1)[1] if ":" in tag else tag
        if _plain(clean) in accepted:
            return True
    return False
