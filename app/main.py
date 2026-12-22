from contextlib import asynccontextmanager, closing
from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from app.db import DB_PATH, ROOT, connect, to_kopecks
from app.importer import replace_expenses
from app.recalc import rebuild_product, shortages
from app.reports import dashboard, sale_details
from app.seed import initialize

Money = Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=2, allow_inf_nan=False)]


class OperationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: Annotated[int, Field(gt=0)]
    op_date: date
    qty: Annotated[int, Field(gt=0, le=1_000_000)]


class ReceiptBody(OperationBody):
    unit_cost: Money


class SaleBody(OperationBody):
    marketplace_id: Annotated[int, Field(gt=0)]
    unit_price: Money
    commission: Money
    logistics: Money
    ads: Money


def create_app(db_path=DB_PATH) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        results = initialize(db_path)
        failures = [f"{code}: {run['error']}" for code, run in results.items() if run["status"] == "failed"]
        if failures:
            raise RuntimeError("Ошибка при загрузке демоданных: " + ", ".join(failures))
        yield

    app = FastAPI(title="EXPIM. Управленческая аналитика", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "static" / "index.html")

    @app.get("/api/catalog")
    def get_catalog():
        with closing(connect(db_path)) as conn:
            return {
                "products": [dict(row) for row in conn.execute("SELECT * FROM products ORDER BY id")],
                "marketplaces": [dict(row) for row in conn.execute("SELECT * FROM marketplaces ORDER BY id")],
            }

    @app.get("/api/dashboard")
    def get_dashboard(date_from: date | None = None, date_to: date | None = None):
        if date_from and date_to and date_from > date_to:
            raise HTTPException(422, "Дата начала позже даты окончания.")
        with closing(connect(db_path)) as conn:
            conn.execute("BEGIN")
            return dashboard(conn, date_from, date_to)

    @app.get("/api/sales/{sale_id}")
    def get_sale(sale_id: int):
        with closing(connect(db_path)) as conn:
            conn.execute("BEGIN")
            result = sale_details(conn, sale_id)
            if result is None:
                raise HTTPException(404, "Продажа не найдена.")
            return result

    @app.post("/api/receipts", status_code=201)
    def add_receipt(body: ReceiptBody):
        with closing(connect(db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM products WHERE id = ?", (body.product_id,)).fetchone():
                raise HTTPException(422, "Товар не найден.")
            receipt_id = conn.execute(
                "INSERT INTO receipts (product_id, op_date, qty, unit_cost) VALUES (?, ?, ?, ?)",
                (body.product_id, body.op_date.isoformat(), body.qty, to_kopecks(body.unit_cost)),
            ).lastrowid
            rebuild_product(conn, body.product_id)
            return {"id": receipt_id}

    @app.post("/api/sales", status_code=201)
    def add_sale(body: SaleBody):
        with closing(connect(db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM products WHERE id = ?", (body.product_id,)).fetchone():
                raise HTTPException(422, "Товар не найден.")
            if not conn.execute("SELECT 1 FROM marketplaces WHERE id = ?", (body.marketplace_id,)).fetchone():
                raise HTTPException(422, "Площадка не найдена.")
            before = shortages(conn, body.product_id)
            op_date = body.op_date.isoformat()
            sale_id = conn.execute(
                """INSERT INTO sales (marketplace_id, product_id, op_date, qty, unit_price, external_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (body.marketplace_id, body.product_id, op_date, body.qty,
                 to_kopecks(body.unit_price), f"manual:{uuid4()}"),
            ).lastrowid
            rebuild_product(conn, body.product_id)
            after = shortages(conn, body.product_id)
            if any(qty > before.get(key, 0) for key, qty in after.items()):
                raise HTTPException(409, "Не хватает товара на дату этой или одной из следующих продаж. Проверьте дату и количество.")
            expenses = {kind: to_kopecks(getattr(body, kind)) for kind in ("commission", "logistics", "ads")}
            replace_expenses(conn, sale_id, body.marketplace_id, body.product_id, op_date, expenses)
            return {"id": sale_id}

    return app


app = create_app()
