CREATE TABLE IF NOT EXISTS raw_trade (
    id SERIAL PRIMARY KEY,
    reporter VARCHAR(100) NOT NULL,
    partner VARCHAR(100) NOT NULL,
    hs_code VARCHAR(10) NOT NULL,
    produk TEXT,
    year INT NOT NULL,
    trade_flow VARCHAR(20) NOT NULL,
    trade_value NUMERIC(24, 4),
    source VARCHAR(50) NOT NULL,
    retrieved_at TIMESTAMP NOT NULL,
    CONSTRAINT uq_raw_trade UNIQUE (reporter, partner, hs_code, year, trade_flow, source)
);

CREATE TABLE IF NOT EXISTS selected_hs (
    hs_code VARCHAR(10) PRIMARY KEY,
    produk TEXT,
    total_export_usd NUMERIC(24, 4) NOT NULL,
    partner_count INT NOT NULL,
    year_count INT NOT NULL,
    rank_no INT NOT NULL,
    selected_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS acquisition_log (
    id SERIAL PRIMARY KEY,
    run_id VARCHAR(40) NOT NULL,
    logged_at TIMESTAMP NOT NULL,
    partner VARCHAR(100) NOT NULL,
    partner_code INT NOT NULL,
    year INT NOT NULL,
    trade_flow VARCHAR(20) NOT NULL,
    flow_code VARCHAR(5) NOT NULL,
    endpoint TEXT NOT NULL,
    status VARCHAR(20) NOT NULL,
    http_status INT,
    record_count INT NOT NULL DEFAULT 0,
    retry_count INT NOT NULL DEFAULT 0,
    error_message TEXT
);
