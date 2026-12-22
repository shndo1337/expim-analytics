import sqlite3

from app.fifo import Lot, Sale, allocate


def shortages(conn: sqlite3.Connection, product_id: int) -> dict[int, int]:
    return dict(conn.execute(
        """SELECT a.sale_id, SUM(a.qty) FROM fifo_allocations a
           JOIN sales s ON s.id = a.sale_id
           WHERE s.product_id = ? AND a.receipt_id IS NULL GROUP BY a.sale_id""",
        (product_id,),
    ).fetchall())


def rebuild_product(conn: sqlite3.Connection, product_id: int) -> None:
    lots = [Lot(*row) for row in conn.execute(
        "SELECT id, op_date, qty, unit_cost FROM receipts WHERE product_id = ?", (product_id,),
    )]
    sales = [Sale(*row) for row in conn.execute(
        "SELECT id, op_date, qty FROM sales WHERE product_id = ?", (product_id,),
    )]
    conn.execute(
        "DELETE FROM fifo_allocations WHERE sale_id IN (SELECT id FROM sales WHERE product_id = ?)",
        (product_id,),
    )
    conn.executemany(
        "INSERT INTO fifo_allocations (sale_id, receipt_id, qty, unit_cost, cost) VALUES (?, ?, ?, ?, ?)",
        [(a.sale_id, a.receipt_id, a.qty, a.unit_cost, a.cost) for a in allocate(lots, sales)],
    )
