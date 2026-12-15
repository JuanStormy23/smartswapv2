"""Modelos y constantes compartidas."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Optional

# Categorías demasiado amplias: nunca se usan para buscar sustitutos ni para medir similitud.
GENERIC_TAGS = {"en:food", "en:foods", "en:beverages", "en:groceries", "en:snacks",
                "en:non-alcoholic-beverages", "en:plant-based-foods-and-beverages",
                "en:plant-based-foods"}


@dataclass
class Per100:
    """Valores por 100 g / 100 ml (sodio en gramos)."""
    kcal: Optional[float] = None
    sugar: Optional[float] = None
    sat_fat: Optional[float] = None
    sodium: Optional[float] = None
    protein: Optional[float] = None
    fiber: Optional[float] = None
    carbs: Optional[float] = None
    fat: Optional[float] = None


@dataclass
class Product:
    id: str
    name: str
    brand: str = ""
    aliases: list = field(default_factory=list)      # nombres en otros idiomas
    categories: list = field(default_factory=list)   # de lo general a lo específico
    countries: list = field(default_factory=list)
    allergens: list = field(default_factory=list)
    analysis: list = field(default_factory=list)     # ingredients_analysis_tags (vegan, vegetarian...)
    image: Optional[str] = None
    nutriscore: Optional[str] = None
    nova: Optional[int] = None
    per100: Per100 = field(default_factory=Per100)
    popularity: int = 0
    serving_g: Optional[float] = None
    ingredients_known: bool = False
    issues: list = field(default_factory=list)       # problemas de calidad detectados
    trusted: bool = True
    source: str = ""                                 # catálogo de origen ("off", "usda")
    # Rellenados al evaluar un candidato
    matched_category: Optional[str] = None
    level: int = 0                                   # 0 = subcategoría más específica
    similarity: Optional[float] = None
    health: Optional[float] = None
    utility: Optional[float] = None
    contribs: dict = field(default_factory=dict)

    def is_usable(self) -> bool:
        return bool(self.name and self.categories and
                    (self.per100.kcal is not None or self.per100.sugar is not None))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Product":
        d = dict(d)
        pf = {f.name for f in fields(Per100)}
        d["per100"] = Per100(**{k: v for k, v in (d.get("per100") or {}).items() if k in pf})
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})
