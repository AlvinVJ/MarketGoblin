-- One row per security per exchange per day, with every series and group.
-- No PRIMARY KEY: reloading deletes a date and inserts it again in one
-- transaction, which DuckDB's index checks can reject. The loader checks for
-- duplicates before writing.
CREATE TABLE IF NOT EXISTS daily_prices (
    trade_date   DATE    NOT NULL,
    exchange     VARCHAR NOT NULL,   -- 'NSE' or 'BSE'
    code         VARCHAR NOT NULL,   -- NSE symbol, or BSE scrip code
    series       VARCHAR NOT NULL,   -- NSE series, or BSE group
    isin         VARCHAR,
    symbol       VARCHAR,
    name         VARCHAR,
    open         DECIMAL(18,4),
    high         DECIMAL(18,4),
    low          DECIMAL(18,4),
    close        DECIMAL(18,4),
    last         DECIMAL(18,4),
    prev_close   DECIMAL(18,4),
    volume       BIGINT,
    turnover     DECIMAL(22,2),      -- rupees
    trades       BIGINT,
    delivery_qty BIGINT              -- NULL when the delivery file has no row
);

CREATE VIEW IF NOT EXISTS securities AS
SELECT exchange, code, series, isin,
       MAX(symbol) AS symbol, MAX(name) AS name,
       MIN(trade_date) AS first_seen, MAX(trade_date) AS last_seen
FROM daily_prices
GROUP BY exchange, code, series, isin;

-- History of every load.
CREATE TABLE IF NOT EXISTS load_log (
    loaded_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    trade_date         DATE    NOT NULL,
    exchange           VARCHAR NOT NULL,
    price_rows         INTEGER NOT NULL,
    delivery_rows      INTEGER NOT NULL,
    unmatched_delivery INTEGER NOT NULL
);

-- Dates for which neither exchange had prices, so they are not asked for again.
CREATE TABLE IF NOT EXISTS no_data (
    trade_date DATE NOT NULL,
    checked_on DATE NOT NULL
);

-- The tables below are worked out from the files by `prepare`, and replaced each time.

-- ISINs that belong to the same stock. `stock` is its earliest ISIN we have.
CREATE TABLE IF NOT EXISTS stocks (
    isin  VARCHAR NOT NULL,
    stock VARCHAR NOT NULL
);

-- Splits, bonuses and consolidations. `shares` is how many shares one old share became.
CREATE TABLE IF NOT EXISTS share_changes (
    stock   VARCHAR NOT NULL,
    ex_date DATE    NOT NULL,
    shares  DOUBLE  NOT NULL,
    source  VARCHAR NOT NULL,
    purpose VARCHAR NOT NULL
);

-- What to divide a price by, and multiply a quantity by, for days from..to.
CREATE TABLE IF NOT EXISTS price_factors (
    stock    VARCHAR NOT NULL,
    from_day DATE    NOT NULL,
    to_day   DATE    NOT NULL,
    factor   DOUBLE  NOT NULL
);

-- The first day a listing traded after a change: its previous close is on the old basis.
CREATE TABLE IF NOT EXISTS price_steps (
    exchange   VARCHAR NOT NULL,
    stock      VARCHAR NOT NULL,
    trade_date DATE    NOT NULL,
    factor     DOUBLE  NOT NULL
);

CREATE TABLE IF NOT EXISTS prepared (
    last_day DATE NOT NULL
);

-- daily_prices with one identity per stock, and prices on today's share basis.
CREATE OR REPLACE VIEW prices AS
SELECT p.trade_date, p.exchange, p.code, p.series, p.isin, p.symbol, p.name,
       COALESCE(s.stock, p.isin) AS stock,
       p.open  / COALESCE(f.factor, 1) AS open,
       p.high  / COALESCE(f.factor, 1) AS high,
       p.low   / COALESCE(f.factor, 1) AS low,
       p.close / COALESCE(f.factor, 1) AS close,
       p.last  / COALESCE(f.factor, 1) AS last,
       p.close AS published_close,
       p.prev_close / COALESCE(f.factor, 1) / COALESCE(t.factor, 1) AS prev_close,
       p.volume * COALESCE(f.factor, 1) AS volume,
       p.turnover, p.trades,
       p.delivery_qty * COALESCE(f.factor, 1) AS delivery_qty
FROM daily_prices p
LEFT JOIN stocks s ON s.isin = p.isin
LEFT JOIN price_factors f ON f.stock = COALESCE(s.stock, p.isin)
     AND p.trade_date BETWEEN f.from_day AND f.to_day
LEFT JOIN price_steps t ON t.exchange = p.exchange
     AND t.stock = COALESCE(s.stock, p.isin) AND t.trade_date = p.trade_date;
