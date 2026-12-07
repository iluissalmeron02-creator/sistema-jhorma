BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    barcode TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    search_name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK(price_cents > 0),
    stock_milli INTEGER NOT NULL,
    critical_milli INTEGER NOT NULL CHECK(critical_milli >= 0),
    image_path TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_products_search ON products(search_name);
CREATE INDEX IF NOT EXISTS idx_products_stock ON products(stock_milli, critical_milli);
CREATE TABLE IF NOT EXISTS exchange_rates (
    day TEXT PRIMARY KEY,
    rate TEXT NOT NULL CHECK(CAST(rate AS REAL) > 0),
    source TEXT NOT NULL,
    effective_day TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shifts (
    id INTEGER PRIMARY KEY,
    day TEXT NOT NULL UNIQUE REFERENCES exchange_rates(day),
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    close_reason TEXT,
    summary_json TEXT
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    document TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL,
    created_at TEXT NOT NULL
);
-- Borrador persistente: no usar CREATE TEMP TABLE, que desaparece al cerrar SQLite.
CREATE TABLE IF NOT EXISTS active_cart (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    token TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cart_items (
    product_id INTEGER PRIMARY KEY REFERENCES products(id),
    cart_id INTEGER NOT NULL DEFAULT 1 REFERENCES active_cart(id) ON DELETE CASCADE,
    barcode TEXT NOT NULL,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK(price_cents > 0),
    qty_milli INTEGER NOT NULL CHECK(qty_milli > 0)
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY,
    cart_token TEXT NOT NULL UNIQUE,
    shift_id INTEGER NOT NULL REFERENCES shifts(id),
    day TEXT NOT NULL,
    created_at TEXT NOT NULL,
    rate TEXT NOT NULL,
    total_usd_cents INTEGER NOT NULL CHECK(total_usd_cents > 0),
    total_bs_cents INTEGER NOT NULL,
    tendered_usd_cents INTEGER NOT NULL,
    change_usd_cents INTEGER NOT NULL CHECK(change_usd_cents >= 0),
    change_bs_cents INTEGER NOT NULL CHECK(change_bs_cents >= 0),
    change_currency TEXT NOT NULL CHECK(change_currency IN ('USD', 'Bs')),
    rounding_bs_cents INTEGER NOT NULL DEFAULT 0,
    customer_id INTEGER REFERENCES customers(id)
);
CREATE INDEX IF NOT EXISTS idx_sales_day ON sales(day, id);
CREATE INDEX IF NOT EXISTS idx_sales_shift ON sales(shift_id);
CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    barcode TEXT NOT NULL,
    name TEXT NOT NULL,
    qty_milli INTEGER NOT NULL CHECK(qty_milli > 0),
    price_cents INTEGER NOT NULL,
    subtotal_cents INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id),
    method TEXT NOT NULL CHECK(method IN ('cash','mobile','card','credit')),
    currency TEXT NOT NULL CHECK(currency IN ('USD','Bs')),
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    usd_cents INTEGER NOT NULL CHECK(usd_cents > 0)
);
CREATE INDEX IF NOT EXISTS idx_payments_sale ON payments(sale_id);
CREATE TABLE IF NOT EXISTS credits (
    id INTEGER PRIMARY KEY,
    sale_id INTEGER NOT NULL UNIQUE REFERENCES sales(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    principal_cents INTEGER NOT NULL CHECK(principal_cents > 0),
    balance_cents INTEGER NOT NULL CHECK(balance_cents >= 0 AND balance_cents <= principal_cents),
    opened_day TEXT NOT NULL,
    due_day TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_credits_balance ON credits(balance_cents, opened_day);
CREATE TABLE IF NOT EXISTS credit_payments (
    id INTEGER PRIMARY KEY,
    credit_id INTEGER NOT NULL REFERENCES credits(id),
    shift_id INTEGER NOT NULL REFERENCES shifts(id),
    day TEXT NOT NULL,
    created_at TEXT NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('cash','mobile','card')),
    currency TEXT NOT NULL CHECK(currency IN ('USD','Bs')),
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    usd_cents INTEGER NOT NULL CHECK(usd_cents > 0),
    rate TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_credit_payments_shift ON credit_payments(shift_id);
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    sale_id INTEGER REFERENCES sales(id),
    delta_milli INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
PRAGMA user_version = 1;
COMMIT;
