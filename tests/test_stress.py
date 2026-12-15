"""Stress / edge-case tests for SmartSwap v2 fixes."""
import httpx
from app.models import Per100, Product
from app.scoring import match_score
from app.prefs import Prefs
from app.service import run_swap
from app.store import Store


def norm(s):
    import unicodedata, re
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip())


# ── Test data ──
COLAS = ["en:beverages", "en:carbonated-drinks", "en:sodas", "en:colas"]


def raw(code, name, kcal, sugar, cats, brand="Marca", sodium=0.01, **top):
    return {"code": code, "product_name": name, "brands": brand, "categories_tags": cats,
            "nutriments": {"energy-kcal_100g": kcal, "sugars_100g": sugar,
                           "saturated-fat_100g": 0, "sodium_100g": sodium},
            "states_tags": ["en:ingredients-completed"], "allergens_tags": [], **top}

ORIG = raw("1", "Pepsi", 42, 10.6, COLAS, brand="Pepsi")


# ── Test 1: Identical products with different package sizes ──
def test_identical_products_different_size():
    """Pepsi original vs Pepsi Zero should give Zero, not Pepsi in a different size."""
    off, net = _make_off()
    r = run_swap(off, "pepsi")
    # La alternativa debe ser Pepsi Zero (mejora real), no Pepsi con distinto tamaño
    assert r["alternative"]["name"] == "Pepsi Zero", \
        f"Expected Pepsi Zero as best alternative, got: {r['alternative']['name']}"
    names = {r["alternative"]["name"], *[o["name"] for o in r.get("others", [])]}
    assert "Pepsi" not in [n for n in names if "Zero" not in n], \
        f"Pepsi mismo-producto-diferente-tamaño no debería aparecer como alternativa: {names}"


# ── Test 2: Original vs. zero/sucralose formulation ──
def test_zero_formulation():
    """Original vs. zero-formulated product should prefer the one with real nutrient improvement."""
    off, net = _make_off()
    r = run_swap(off, "pepsi")
    names = {r["alternative"]["name"], *[o["name"] for o in r.get("others", [])]}
    assert any("Zero" in n for n in names), \
        f"Expected a zero-alternative, got: {names}"


# ── Test 3: Whole milk vs. lower-fat milk ──
def test_milk_vs_lower_fat():
    """Whole milk vs lower-fat: lower fat should be preferred."""
    off, net = _make_off_custom()
    whole_milk = Product(id="m1", name="Leche Entera", brand="Marca",
                         categories=["en:dairies"],
                         per100=Per100(kcal=64, sugar=5.0, sat_fat=3.5, sodium=45, protein=3.3, fiber=0))
    skim_milk = Product(id="m2", name="Leche Desnatada", brand="Marca",
                        categories=["en:dairies"],
                        per100=Per100(kcal=35, sugar=5.0, sat_fat=1.5, sodium=50, protein=3.5, fiber=0))
    off.store.upsert_products([whole_milk, skim_milk])
    r = run_swap(off, "leche", country_tag="all")
    alt_name = r["alternative"]["name"]
    assert "Desnatada" in alt_name, f"Expected desnatada alternative, got: {alt_name}"
    assert r["deltas"]["sat_fat"] < 0, f"Expected sat_fat improvement, got: {r['deltas']['sat_fat']}"


# ── Test 4: Natural vs. sweetened yogurt ──
def test_natural_vs_sweetened_yogurt():
    """Natural yogurt should beat sweetened one for health (less sugar)."""
    off, net = _make_off()
    natural_yog = Product(id="yn1", name="Yogur Natural", brand="Marca", categories=["en:sweet"],
                          per100=Per100(kcal=60, sugar=4.0, sat_fat=2.0, sodium=40, protein=4.0, fiber=0))
    sweetened_yog = Product(id="ys1", name="Yogur Postre", brand="Marca", categories=["en:sweet"],
                            per100=Per100(kcal=120, sugar=18.0, sat_fat=2.0, sodium=50, protein=3.5, fiber=0))
    off.store.upsert_products([natural_yog, sweetened_yog])
    r = run_swap(off, "yogur natural")
    alt_name = r["alternative"]["name"]
    sugar_improved = r["deltas"]["sugar"] is not None and r["deltas"]["sugar"] > 0
    assert "Natural" in alt_name or sugar_improved, \
        f"Expected natural yogurt or sugar improvement, got: {alt_name}, deltas={r['deltas']}"


# ── Test 5: Missing data vs declared zero ──
def test_missing_vs_zero_distinction():
    """Products with missing vs. declared zero sugar should be distinguished."""
    off, net = _make_off_custom()
    zero_sugar = Product(id="z1", name="Refresco Zero", brand="Marca", categories=COLAS,
                         per100=Per100(kcal=0.2, sugar=0, sat_fat=0, sodium=0.02))
    missing_sugar = Product(id="m1", name="Refresco Sin Datos", brand="Marca", categories=COLAS,
                            per100=Per100(kcal=42, sugar=None, sat_fat=0, sodium=0.01))
    real_sugar = Product(id="r1", name="Refresco Normal", brand="Marca", categories=COLAS,
                         per100=Per100(kcal=42, sugar=10.6, sat_fat=0, sodium=0.01))
    off.store.upsert_products([zero_sugar, missing_sugar, real_sugar])
    r = run_swap(off, "refresco")
    assert r["alternative"]["id"] == "z1", \
        f"Expected zero sugar alternative id=z1, got id={r['alternative']['id']}, name={r['alternative']['name']}"
    sugar_val = r["alternative"].per100.sugar
    assert sugar_val == 0, f"Expected sugar=0 for declared-zero product, got {sugar_val}"


# ── Test 6: Calories inconsistent with macros ──
def test_calories_inconsistent_with_macros():
    """Product with kcal_incoherente should be marked untrusted."""
    from app.quality import validate
    p = Product(id="x1", name="Producto X", brand="Marca", categories=["en:beverages"],
                per100=Per100(kcal=418.4, carbs=10, fat=1, protein=1))
    validated = validate(p)
    assert "kcal_incoherente" in validated.issues, \
        f"Expected kcal_incoherente issue, got: {validated.issues}"
    assert not validated.trusted, "Product with kcal inconsistency should not be trusted"


# ── Test 7: Cross-category prevention ──
def test_cross_category_prevention():
    """Completely different categories should not produce cross-category swaps."""
    off, net = _make_off()
    # Solo bebidas en la base de datos, buscar algo que no sea bebida
    snack = Product(id="s1", name="Papas Fritas", brand="Marca",
                    categories=["en:salty-snacks", "en:appetizers"],
                    per100=Per100(kcal=500, sugar=2.0, sat_fat=10.0, sodium=500, protein=5.0, fiber=3.0))
    off.store.upsert_products([snack])
    r = run_swap(off, "pepsi")
    # La alternativa, si existe, debería ser de la misma categoría (bebida)
    alt_name = r["alternative"]["name"] if r["alternative"] else None
    assert r["alternative"] is None or "Papas" not in alt_name, \
        f"Cross-category swap should not happen, got: {alt_name}"


# ── Test 8: Tradeoffs shown correctly ──
def test_tradeoffs_show_decreases():
    """Tradeoffs should show when a nutrient decreases."""
    off, net = _make_off()
    orig = Product(id="o1", name="Producto Original", brand="Marca", categories=COLAS,
                   per100=Per100(kcal=42, sugar=10.6, sat_fat=1.0, sodium=10.0))
    better_sugar = Product(id="b1", name="Mejor Azúcar", brand="Marca", categories=COLAS,
                           per100=Per100(kcal=30, sugar=0, sat_fat=1.5, sodium=35.0))
    off.store.upsert_products([orig, better_sugar])
    r = run_swap(off, "producto original")
    tradeoff_keys = [t["clave"] for t in r.get("tradeoffs", [])]
    assert "sodio" in tradeoff_keys or any("sodio" in t.get("nutriente", "").lower() for t in r.get("tradeoffs", [])), \
        f"Expected sodium tradeoff, got: {tradeoff_keys}"


# ── Helpers ──
def _make_off_custom():
    from app.off_client import OFFClient, parse_product
    def handler(request):
        return httpx.Response(404)
    net = type('Net', (), {'calls': 0, 'paths': [], 'mode': 'ok',
                           '__call__': lambda self, r: handler(r)})()
    off = OFFClient(Store(":memory:"), user_agent="t/1 (a@b.c)",
                    client=httpx.Client(transport=httpx.MockTransport(net)), sleep=lambda s: None)
    return off, net