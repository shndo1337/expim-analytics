import os
import sqlite3
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("EXPIM_DB", ROOT / "expim.db"))


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path if path is not None else DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))


def to_kopecks(value: Decimal | str | int) -> int:
    cents = Decimal(str(value)) * 100
    if not cents.is_finite() or cents != cents.to_integral_value():
        raise ValueError("Укажите денежную сумму с точностью до копейки.")
    return int(cents)
