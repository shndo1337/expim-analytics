from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Lot:
    id: int
    op_date: str
    qty: int
    unit_cost: int


@dataclass(frozen=True)
class Sale:
    id: int
    op_date: str
    qty: int


@dataclass(frozen=True)
class Allocation:
    sale_id: int
    receipt_id: int | None
    qty: int
    unit_cost: int

    @property
    def cost(self) -> int:
        return self.qty * self.unit_cost


def allocate(lots: list[Lot], sales: list[Sale]) -> list[Allocation]:
    """Распределить продажи одного товара по партиям в порядке FIFO."""
    lots = sorted(lots, key=lambda lot: (lot.op_date, lot.id))
    queue: deque[tuple[Lot, int]] = deque()
    result: list[Allocation] = []
    next_lot = 0
    for sale in sorted(sales, key=lambda sale: (sale.op_date, sale.id)):
        while next_lot < len(lots) and lots[next_lot].op_date <= sale.op_date:
            lot = lots[next_lot]
            queue.append((lot, lot.qty))
            next_lot += 1

        need = sale.qty
        while need and queue:
            lot, available = queue.popleft()
            taken = min(need, available)
            result.append(Allocation(sale.id, lot.id, taken, lot.unit_cost))
            need -= taken
            if taken < available:
                queue.appendleft((lot, available - taken))
        if need:
            result.append(Allocation(sale.id, None, need, 0))
    return result
