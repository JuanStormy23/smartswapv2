"""SQLite: caché HTTP persistente + copia local de productos indexada por categoría."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

from .models import Product

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS kv(ns TEXT, k TEXT, v TEXT, t REAL, PRIMARY KEY(ns, k));
    CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY, name TEXT, brand TEXT, pop INTEGER, j TEXT, t REAL);
    CREATE TABLE IF NOT EXISTS ptags(tag TEXT, id TEXT, PRIMARY KEY(tag, id));
    CREATE INDEX IF NOT EXISTS ptags_id ON ptags(id);
"""


def _open_rw(db_path: str, wal: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10.0)
    try:
        if wal:
            conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA_SQL)
        conn.execute("BEGIN IMMEDIATE")
        conn.rollback()
    except Exception:
        conn.close()
        raise
    return conn


class Store:
    def __init__(self, path: str | None = None):
        raw_path = path or os.getenv("SMARTSWAP_DB", "smartswap.db")
        self._lock = threading.Lock()
        self.db, self.path = self._connect(raw_path)

    def _connect(self, raw_path: str):
        if raw_path == ":memory:":
            return _open_rw(":memory:", wal=False), ":memory:"

        target = Path(raw_path)
        if not target.is_absolute() and not target.exists():
            candidate = _PROJECT_ROOT / raw_path
            if candidate.exists():
                target = candidate

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            return _open_rw(str(target)), str(target)
        except (sqlite3.OperationalError, OSError):
            # En entornos serverless (ej. Vercel) el directorio de código es de solo lectura:
            # se copia la base precargada a /tmp para conservar caché y permitir escrituras.
            tmp_target = Path(tempfile.gettempdir()) / target.name
            try:
                if target.exists() and not tmp_target.exists():
                    shutil.copy2(target, tmp_target)
                    os.chmod(tmp_target, 0o644)
                return _open_rw(str(tmp_target)), str(tmp_target)
            except (sqlite3.OperationalError, OSError):
                return _open_rw(":memory:", wal=False), ":memory:"

    def ping(self) -> bool:
        with self._lock:
            return self.db.execute("SELECT 1").fetchone() is not None

    def close(self) -> None:
        with self._lock:
            self.db.close()

    def kv_get(self, ns: str, k: str):
        """-> (valor, antigüedad en segundos) o (None, None)."""
        with self._lock:
            row = self.db.execute("SELECT v, t FROM kv WHERE ns=? AND k=?", (ns, k)).fetchone()
        return (json.loads(row[0]), time.time() - row[1]) if row else (None, None)

    def kv_set(self, ns: str, k: str, value) -> None:
        with self._lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?,?)", (ns, k, json.dumps(value), time.time()))

    def upsert_products(self, products) -> None:
        with self._lock, self.db:
            for p in products:
                if not p.id:
                    continue
                self.db.execute("INSERT OR REPLACE INTO products VALUES (?,?,?,?,?,?)",
                                (p.id, p.name.lower(), p.brand.lower(), p.popularity,
                                 json.dumps(p.to_dict()), time.time()))
                self.db.execute("DELETE FROM ptags WHERE id=?", (p.id,))
                self.db.executemany("INSERT OR IGNORE INTO ptags VALUES (?,?)", [(t, p.id) for t in p.categories])

    def products_by_tag(self, tag: str, limit: int = 1500) -> list:
        with self._lock:
            rows = self.db.execute("SELECT p.j FROM products p JOIN ptags t ON t.id=p.id WHERE t.tag=? "
                                   "ORDER BY p.pop DESC LIMIT ?", (tag, limit)).fetchall()
        return [Product.from_dict(json.loads(r[0])) for r in rows]

    def search_local(self, q: str, limit: int = 10) -> list:
        like = "%" + q.lower().replace("%", "").replace("_", "") + "%"
        with self._lock:
            rows = self.db.execute("SELECT j FROM products WHERE name LIKE ? OR brand LIKE ? "
                                   "ORDER BY pop DESC LIMIT ?", (like, like, limit)).fetchall()
        return [Product.from_dict(json.loads(r[0])) for r in rows]
