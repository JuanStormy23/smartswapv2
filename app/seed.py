"""Precarga categorías en SQLite para que las consultas reales casi no toquen la API.
Uso: python -m app.seed en:colas en:salty-snacks --pages 3"""
import argparse

from dotenv import load_dotenv

load_dotenv()

from .off_client import OFFClient  # noqa: E402
from .store import Store  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tags", nargs="+", help="categorías de Open Food Facts, ej: en:colas")
    ap.add_argument("--pages", type=int, default=2, help="páginas de 100 productos por categoría")
    a = ap.parse_args()
    off = OFFClient(Store(), max_wait=90.0)       # aquí se puede esperar: es un proceso por lotes
    for tag in a.tags:
        for page in range(1, a.pages + 1):
            off.load_category(tag, page)
            print(f"{tag} página {page} lista")


if __name__ == "__main__":
    main()
