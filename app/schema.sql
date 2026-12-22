PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
    id   INTEGER PRIMARY KEY,
    sku  TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS marketplaces (
    id   INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS listings (
    id             INTEGER PRIMARY KEY,
    product_id     INTEGER NOT NULL REFERENCES products(id),
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    external_id    TEXT NOT NULL,
    UNIQUE (marketplace_id, external_id)
);

CREATE TABLE IF NOT EXISTS receipts (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    op_date     TEXT NOT NULL,
    qty         INTEGER NOT NULL CHECK (qty > 0),
    unit_cost   INTEGER NOT NULL CHECK (unit_cost >= 0),
    source      TEXT NOT NULL DEFAULT 'manual',
    external_id TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sales (
    id             INTEGER PRIMARY KEY,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    product_id     INTEGER NOT NULL REFERENCES products(id),
    op_date        TEXT NOT NULL,
    qty            INTEGER NOT NULL CHECK (qty > 0),
    unit_price     INTEGER NOT NULL CHECK (unit_price >= 0),
    source         TEXT NOT NULL DEFAULT 'manual',
    external_id    TEXT NOT NULL,
    payload_hash   TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (marketplace_id, external_id)
);

CREATE TABLE IF NOT EXISTS returns (
    id          INTEGER PRIMARY KEY,
    sale_id     INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    op_date     TEXT NOT NULL,
    qty         INTEGER NOT NULL CHECK (qty > 0),
    external_id TEXT
);

CREATE TABLE IF NOT EXISTS expenses (
    id             INTEGER PRIMARY KEY,
    sale_id        INTEGER REFERENCES sales(id) ON DELETE CASCADE,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    product_id     INTEGER REFERENCES products(id),
    op_date        TEXT NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('commission', 'logistics', 'ads', 'storage', 'other')),
    amount         INTEGER NOT NULL,
    external_id    TEXT
);

CREATE TABLE IF NOT EXISTS fifo_allocations (
    id         INTEGER PRIMARY KEY,
    sale_id    INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    receipt_id INTEGER REFERENCES receipts(id) ON DELETE CASCADE,
    qty        INTEGER NOT NULL,
    unit_cost  INTEGER NOT NULL,
    cost       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS raw_imports (
    id             INTEGER PRIMARY KEY,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    endpoint       TEXT NOT NULL,
    payload        TEXT NOT NULL,
    payload_hash   TEXT NOT NULL,
    fetched_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS import_runs (
    id             INTEGER PRIMARY KEY,
    marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL,
    fetched        INTEGER NOT NULL DEFAULT 0,
    inserted       INTEGER NOT NULL DEFAULT 0,
    updated        INTEGER NOT NULL DEFAULT 0,
    unchanged      INTEGER NOT NULL DEFAULT 0,
    error          TEXT
);

CREATE INDEX IF NOT EXISTS ix_sales_date ON sales (op_date);
CREATE INDEX IF NOT EXISTS ix_sales_product_date ON sales (product_id, op_date);
CREATE INDEX IF NOT EXISTS ix_receipts_product_date ON receipts (product_id, op_date);
CREATE INDEX IF NOT EXISTS ix_expenses_sale ON expenses (sale_id);
CREATE INDEX IF NOT EXISTS ix_alloc_sale ON fifo_allocations (sale_id);
CREATE INDEX IF NOT EXISTS ix_alloc_receipt ON fifo_allocations (receipt_id);
