from app.db import to_kopecks
from app.integrations.base import Adapter, Operation


class OzonAdapter(Adapter):
    code = "ozon"
    endpoint = "/v3/posting/fbo/list"
    mock_file = "ozon.json"

    def normalize(self, payload) -> list[Operation]:
        operations = []
        for posting in payload["result"]["postings"]:
            products = posting["products"]
            if posting["status"] != "delivered" or len(products) != 1:
                raise ValueError("Мок Ozon поддерживает доставленные отправления с одной товарной строкой.")
            item = products[0]
            finance = posting["financial_data"]
            operations.append(Operation(
                external_id=str(posting["posting_number"]),
                listing_id=str(item["offer_id"]),
                op_date=posting["in_process_at"][:10],
                qty=item["quantity"],
                unit_price=to_kopecks(item["price"]),
                expenses={
                    "commission": to_kopecks(finance["sale_commission"]),
                    "logistics": to_kopecks(finance["logistics"]),
                    "ads": to_kopecks(finance["promotion"]),
                },
            ))
        return operations
