from contextlib import closing
from copy import deepcopy

from fastapi.testclient import TestClient

from app.db import connect
from app.importer import import_marketplace
from app.integrations.ozon import OzonAdapter
from app.main import create_app
from app.seed import initialize


def test_seeded_report_and_date_filters(tmp_path):
    with TestClient(create_app(tmp_path / "analytics.db")) as client:
        report = client.get("/api/dashboard").json()
        totals = report["totals"]
        assert [totals[key] for key in ("revenue", "cogs", "expenses", "profit")] == [690000, 400000, 129000, 161000]
        assert round(totals["margin"] * 100, 1) == 23.3
        assert [totals[key] for key in ("commission", "logistics", "ads")] == [69000, 27000, 33000]
        assert [row["profit"] for row in report["by_product"]] == [85000, 76000]
        assert [row["profit"] for row in report["by_marketplace"]] == [141000, 20000]
        assert report["stock"]["value"] == 280000
        assert [(row["qty"], row["unit_cost"]) for row in report["stock"]["lots"]] == [(1, 100000), (3, 60000)]
        first_sale = client.get(f"/api/sales/{report['sales'][0]['id']}").json()
        assert [(row["qty"], row["unit_cost"]) for row in first_sale["allocations"]] == [(1, 80000), (1, 100000)]
        assert sum(row["amount"] for row in first_sale["expenses"]) == 55000

        single_day = client.get("/api/dashboard?date_from=2026-12-06&date_to=2026-12-06").json()
        assert single_day["receipts"] == []
        assert single_day["totals"]["cogs"] == 100000
        assert single_day["totals"]["profit"] == 20000
        assert single_day["stock"]["value"] == 400000


def test_backdated_changes_rebuild_fifo_and_reject_shortage(tmp_path):
    db_path = tmp_path / "analytics.db"
    with TestClient(create_app(db_path)) as client:
        receipt = client.post("/api/receipts", json={"product_id": 1, "op_date": "2026-12-01", "qty": 1, "unit_cost": "700.25"})
        assert receipt.status_code == 201
        report = client.get("/api/dashboard").json()
        first = client.get(f"/api/sales/{report['sales'][0]['id']}").json()
        assert [row["unit_cost"] for row in first["allocations"]] == [80000, 70025]

        sale = dict(product_id=1, marketplace_id=2, op_date="2026-12-04", qty=1,
                    unit_price="1200.20", commission="99.10", logistics="0", ads="0")
        assert client.post("/api/sales", json=sale).status_code == 201
        updated = client.get("/api/dashboard").json()
        assert [row["cogs"] for row in updated["sales"] if row["product_id"] == 1] == [80000, 170025, 100000]
        assert updated["sales"][0]["profit"] == 30110

        # На 4 декабря товар ещё есть, но продажа создаст дефицит позже.
        assert client.post("/api/sales", json={**sale, "qty": 2}).status_code == 409
        assert client.get("/api/dashboard").json() == updated

    with TestClient(create_app(db_path)) as restarted:
        assert restarted.get("/api/dashboard").json() == updated


def test_mock_import_is_idempotent_and_rebuilds_after_correction(tmp_path):
    db_path = tmp_path / "analytics.db"
    initialize(db_path)
    adapter = OzonAdapter()
    payload = adapter.fetch()

    with closing(connect(db_path)) as conn:
        assert import_marketplace(conn, adapter)["unchanged"] == 2
        assert conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0] == 3

        corrected = deepcopy(payload)
        changed = corrected["result"]["postings"][0]
        changed["in_process_at"] = "2026-12-07T09:14:00Z"
        changed["products"][0]["quantity"] = 4
        changed["financial_data"]["sale_commission"] = "350.01"
        adapter.fetch = lambda: corrected
        result = import_marketplace(conn, adapter)
        assert (result["updated"], result["unchanged"]) == (1, 1)
        assert import_marketplace(conn, adapter)["unchanged"] == 2

    with TestClient(create_app(db_path)) as client:
        report = client.get("/api/dashboard").json()
        wb, corrected_sale, _ = report["sales"]
        assert wb["cogs"] == 80000
        assert corrected_sale["commission"] == 35001
        assert corrected_sale["shortage"] == 1 and corrected_sale["profit"] is None
        assert report["totals"]["profit"] is None
        assert report["stock"]["shortage"] == 1
