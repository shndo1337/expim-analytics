from app.db import to_kopecks
from app.integrations.base import Adapter, Operation


class WildberriesAdapter(Adapter):
    code = "wb"
    endpoint = "/api/v5/supplier/reportDetailByPeriod"
    mock_file = "wb.json"

    def normalize(self, payload) -> list[Operation]:
        return [Operation(
            external_id=str(row["srid"]),
            listing_id=str(row["nmId"]),
            op_date=row["date"][:10],
            qty=row["quantity"],
            unit_price=to_kopecks(row["retail_price_withdisc_rub"]),
            expenses={
                "commission": to_kopecks(row["ppvz_sales_commission"]),
                "logistics": to_kopecks(row["delivery_rub"]),
                "ads": to_kopecks(row["advert_rub"]),
            },
        ) for row in payload]
