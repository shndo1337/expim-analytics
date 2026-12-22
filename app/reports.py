from collections import defaultdict
from datetime import date

from app.db import ROOT

PNL_SQL = (ROOT / "sql" / "pnl_report.sql").read_text(encoding="utf-8")
SUM_FIELDS = ("qty", "revenue", "allocated_cost", "shortage", "expenses", "commission", "logistics", "ads")


def pnl(totals: dict) -> dict:
    revenue = totals["revenue"]
    cogs = None if totals["shortage"] else totals["allocated_cost"]
    gross_profit = None if cogs is None else revenue - cogs
    profit = None if gross_profit is None else gross_profit - totals["expenses"]
    return {
        **totals,
        "other": totals["expenses"] - totals["commission"] - totals["logistics"] - totals["ads"],
        "cogs": cogs,
        "gross_profit": gross_profit,
        "profit": profit,
        "gross_margin": gross_profit / revenue if revenue and gross_profit is not None else None,
        "margin": profit / revenue if revenue and profit is not None else None,
    }


def total(rows: list[dict]) -> dict:
    return pnl({key: sum(row[key] for row in rows) for key in SUM_FIELDS})


def group(rows: list[dict], dimension: str) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row[f"{dimension}_id"]].append(row)
    return [dict(id=key, name=items[0][dimension], **total(items)) for key, items in groups.items()]


def inventory(conn, date_to: str) -> dict:
    rows = [dict(row) for row in conn.execute(
        """WITH spent AS (
               SELECT a.receipt_id, SUM(a.qty) AS qty
               FROM fifo_allocations a JOIN sales s ON s.id = a.sale_id
               WHERE a.receipt_id IS NOT NULL AND s.op_date <= ? GROUP BY a.receipt_id
           ), remaining AS (
               SELECT r.id, r.product_id, p.name AS product, r.op_date, r.unit_cost,
                      r.qty - COALESCE(spent.qty, 0) AS qty
               FROM receipts r JOIN products p ON p.id = r.product_id
               LEFT JOIN spent ON spent.receipt_id = r.id WHERE r.op_date <= ?
           )
           SELECT *, qty * unit_cost AS value FROM remaining WHERE qty > 0
           ORDER BY product_id, op_date, id""",
        (date_to, date_to),
    )]
    shortage = conn.execute(
        """SELECT COALESCE(SUM(a.qty), 0) FROM fifo_allocations a
           JOIN sales s ON s.id = a.sale_id
           WHERE a.receipt_id IS NULL AND s.op_date <= ?""",
        (date_to,),
    ).fetchone()[0]
    return {
        "qty": sum(row["qty"] for row in rows),
        "value": sum(row["value"] for row in rows),
        "shortage": shortage,
        "lots": rows,
    }


def dashboard(conn, date_from: date | None, date_to: date | None) -> dict:
    bounds = conn.execute(
        "SELECT MIN(op_date), MAX(op_date) FROM (SELECT op_date FROM sales UNION ALL SELECT op_date FROM receipts)",
    ).fetchone()
    known_start, known_end = bounds
    today = date.today().isoformat()
    start = date_from.isoformat() if date_from else min(known_start or today, date_to.isoformat() if date_to else today)
    end = date_to.isoformat() if date_to else max(known_end or today, start)

    rows = [pnl(dict(row)) for row in conn.execute(PNL_SQL, {"date_from": start, "date_to": end})]
    receipts = [dict(row) for row in conn.execute(
        """SELECT r.id, r.op_date, p.name AS product, r.qty, r.unit_cost, r.qty * r.unit_cost AS value
           FROM receipts r JOIN products p ON p.id = r.product_id
           WHERE r.op_date BETWEEN ? AND ? ORDER BY r.op_date, r.id""",
        (start, end),
    )]
    return {
        "period": {"from": start, "to": end},
        "bounds": {"from": known_start or today, "to": known_end or today},
        "totals": total(rows),
        "by_product": group(rows, "product"),
        "by_marketplace": group(rows, "marketplace"),
        "sales": rows,
        "receipts": receipts,
        "stock": inventory(conn, end),
    }


def sale_details(conn, sale_id: int) -> dict | None:
    row = conn.execute("SELECT op_date FROM sales WHERE id = ?", (sale_id,)).fetchone()
    if row is None:
        return None
    day = row["op_date"]
    sale = next(dict(row) for row in conn.execute(PNL_SQL, {"date_from": day, "date_to": day}) if row["id"] == sale_id)
    allocations = [dict(row) for row in conn.execute(
        """SELECT a.receipt_id, r.op_date, a.qty, a.unit_cost, a.cost
           FROM fifo_allocations a LEFT JOIN receipts r ON r.id = a.receipt_id
           WHERE a.sale_id = ? ORDER BY a.id""",
        (sale_id,),
    )]
    expenses = [dict(row) for row in conn.execute(
        "SELECT kind, amount FROM expenses WHERE sale_id = ? ORDER BY id", (sale_id,),
    )]
    return {"sale": pnl(sale), "allocations": allocations, "expenses": expenses}
