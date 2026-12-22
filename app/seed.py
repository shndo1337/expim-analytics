import argparse
import json
from contextlib import closing

from app.db import ROOT, connect, init_schema, to_kopecks
from app.importer import ADAPTERS, import_marketplace
from app.recalc import rebuild_product


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def initialize(path=None, refresh=()):
    with closing(connect(path)) as conn:
        init_schema(conn)
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM marketplaces LIMIT 1").fetchone():
                catalog = load("catalog.json")
                markets, products = {}, {}
                for market in catalog["marketplaces"]:
                    markets[market["code"]] = conn.execute(
                        "INSERT INTO marketplaces (code, name) VALUES (:code, :name)", market,
                    ).lastrowid
                for product in catalog["products"]:
                    product_id = conn.execute(
                        "INSERT INTO products (sku, name) VALUES (:sku, :name)", product,
                    ).lastrowid
                    products[product["sku"]] = product_id
                    conn.executemany(
                        "INSERT INTO listings (product_id, marketplace_id, external_id) VALUES (?, ?, ?)",
                        [(product_id, markets[code], external_id) for code, external_id in product["listings"].items()],
                    )
                conn.executemany(
                    """INSERT INTO receipts (product_id, op_date, qty, unit_cost, source, external_id)
                       VALUES (?, ?, ?, ?, 'seed', ?)""",
                    [(products[row["sku"]], row["date"], row["qty"], to_kopecks(row["unit_cost"]), row["external_id"])
                     for row in load("receipts.json")],
                )
                for product_id in products.values():
                    rebuild_product(conn, product_id)
        results = {}
        for code, adapter in ADAPTERS.items():
            imported = conn.execute(
                """SELECT 1 FROM import_runs r JOIN marketplaces m ON m.id = r.marketplace_id
                   WHERE m.code = ? AND r.status = 'success' LIMIT 1""",
                (code,),
            ).fetchone()
            if code in refresh or not imported:
                results[code] = import_marketplace(conn, adapter)
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Загрузить исходные данные или повторить импорт моков.")
    parser.add_argument("--refresh", nargs="+", choices=ADAPTERS, default=[])
    result = initialize(refresh=parser.parse_args().refresh)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(any(run["status"] == "failed" for run in result.values()))
