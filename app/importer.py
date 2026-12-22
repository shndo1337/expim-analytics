import hashlib
import json
import sqlite3
from dataclasses import asdict
from datetime import date

from app.integrations.base import Adapter, Operation
from app.integrations.ozon import OzonAdapter
from app.integrations.wb import WildberriesAdapter
from app.recalc import rebuild_product

ADAPTERS = {adapter.code: adapter for adapter in (OzonAdapter(), WildberriesAdapter())}


def fingerprint(value: object) -> tuple[str, str]:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return payload, hashlib.sha256(payload.encode()).hexdigest()


def replace_expenses(conn, sale_id, marketplace_id, product_id, op_date, expenses):
    conn.execute("DELETE FROM expenses WHERE sale_id = ?", (sale_id,))
    conn.executemany(
        """INSERT INTO expenses (sale_id, marketplace_id, product_id, op_date, kind, amount)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(sale_id, marketplace_id, product_id, op_date, kind, amount)
         for kind, amount in expenses.items() if amount],
    )


def upsert_operation(conn: sqlite3.Connection, marketplace_id: int, op: Operation) -> tuple[str, set[int]]:
    if date.fromisoformat(op.op_date).isoformat() != op.op_date:
        raise ValueError(f"Неканоническая дата операции {op.external_id}")
    if type(op.qty) is not int or op.qty < 1 or op.unit_price < 0 or not op.external_id:
        raise ValueError(f"Некорректная операция {op.external_id}")
    listing = conn.execute(
        "SELECT product_id FROM listings WHERE marketplace_id = ? AND external_id = ?",
        (marketplace_id, op.listing_id),
    ).fetchone()
    if listing is None:
        raise ValueError(f"Карточка {op.listing_id} не сопоставлена с товаром")
    product_id = listing["product_id"]
    _, op_hash = fingerprint(asdict(op))
    current = conn.execute(
        "SELECT id, product_id, payload_hash FROM sales WHERE marketplace_id = ? AND external_id = ?",
        (marketplace_id, op.external_id),
    ).fetchone()
    if current and current["payload_hash"] == op_hash and current["product_id"] == product_id:
        return "unchanged", set()

    if current:
        sale_id = current["id"]
        conn.execute(
            "UPDATE sales SET product_id = ?, op_date = ?, qty = ?, unit_price = ?, payload_hash = ? WHERE id = ?",
            (product_id, op.op_date, op.qty, op.unit_price, op_hash, sale_id),
        )
        affected = {product_id, current["product_id"]}
        status = "updated"
    else:
        sale_id = conn.execute(
            """INSERT INTO sales (marketplace_id, product_id, op_date, qty, unit_price, source, external_id, payload_hash)
               VALUES (?, ?, ?, ?, ?, 'mock', ?, ?)""",
            (marketplace_id, product_id, op.op_date, op.qty, op.unit_price, op.external_id, op_hash),
        ).lastrowid
        affected = {product_id}
        status = "inserted"
    replace_expenses(conn, sale_id, marketplace_id, product_id, op.op_date, op.expenses)
    return status, affected


def import_marketplace(conn: sqlite3.Connection, adapter: Adapter) -> dict:
    marketplace_id = conn.execute("SELECT id FROM marketplaces WHERE code = ?", (adapter.code,)).fetchone()[0]
    counts = dict(fetched=0, inserted=0, updated=0, unchanged=0)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        run_id = conn.execute(
            "INSERT INTO import_runs (marketplace_id, started_at, status) VALUES (?, datetime('now'), 'running')",
            (marketplace_id,),
        ).lastrowid
        status, error = "success", None
        try:
            response = adapter.fetch()
            payload, payload_hash = fingerprint(response)
            conn.execute(
                "INSERT INTO raw_imports (marketplace_id, endpoint, payload, payload_hash) VALUES (?, ?, ?, ?)",
                (marketplace_id, adapter.endpoint, payload, payload_hash),
            )
            conn.execute("SAVEPOINT normalized_import")
            try:
                operations = adapter.normalize(response)
                counts["fetched"] = len(operations)
                if len({op.external_id for op in operations}) != len(operations):
                    raise ValueError("В пакете несколько строк с одним внешним ID")
                affected = set()
                for op in operations:
                    outcome, products = upsert_operation(conn, marketplace_id, op)
                    counts[outcome] += 1
                    affected.update(products)
                for product_id in sorted(affected):
                    rebuild_product(conn, product_id)
            except (TypeError, KeyError, ValueError, ArithmeticError, sqlite3.IntegrityError):
                conn.execute("ROLLBACK TO normalized_import")
                counts.update(inserted=0, updated=0, unchanged=0)
                raise
            finally:
                conn.execute("RELEASE normalized_import")
        except (OSError, TypeError, KeyError, ValueError, ArithmeticError, sqlite3.IntegrityError) as exc:
            status, error = "failed", str(exc)
        conn.execute(
            """UPDATE import_runs SET finished_at = datetime('now'), status = :status, error = :error,
               fetched = :fetched, inserted = :inserted, updated = :updated, unchanged = :unchanged WHERE id = :id""",
            {**counts, "id": run_id, "status": status, "error": error},
        )
    return {**counts, "status": status, "error": error}
