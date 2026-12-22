import json
from dataclasses import dataclass
from pathlib import Path

MOCK_DIR = Path(__file__).resolve().parents[2] / "data" / "mock_api"


@dataclass(frozen=True)
class Operation:
    external_id: str
    listing_id: str
    op_date: str
    qty: int
    unit_price: int
    expenses: dict[str, int]


class Adapter:
    code: str
    endpoint: str
    mock_file: str

    def fetch(self) -> object:
        return json.loads((MOCK_DIR / self.mock_file).read_text(encoding="utf-8"))

    def normalize(self, payload) -> list[Operation]:
        raise NotImplementedError
