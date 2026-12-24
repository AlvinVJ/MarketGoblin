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
