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

CREATE TABLE IF NOT EXISTS trade_clean (
    id SERIAL PRIMARY KEY,
    reporter VARCHAR(100) NOT NULL,
    partner VARCHAR(100) NOT NULL,
    hs_code VARCHAR(10) NOT NULL,
    produk TEXT,
    year INT NOT NULL,
    trade_flow VARCHAR(20) NOT NULL,
    trade_value NUMERIC(24, 4),
    source VARCHAR(50) NOT NULL,
    retrieved_at TIMESTAMP,
    is_missing BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_trade_clean UNIQUE (reporter, partner, hs_code, year, trade_flow, source)
);

CREATE TABLE IF NOT EXISTS analysis_scores (
    hs_code VARCHAR(10) NOT NULL,
    produk TEXT,
    partner VARCHAR(100) NOT NULL,
    years_present INT,
    expected_years INT,
    completeness_ratio NUMERIC(10, 4),
    total_export_usd NUMERIC(24, 4),
    avg_export_usd NUMERIC(24, 4),
    last_year INT,
    last_year_export_usd NUMERIC(24, 4),
    cagr_pct NUMERIC(14, 4),
    yoy_mean_pct NUMERIC(14, 4),
    yoy_std NUMERIC(14, 4),
    pos_yoy_ratio NUMERIC(10, 4),
    consistency_raw NUMERIC(10, 4),
    small_base_flag BOOLEAN,
    eligible BOOLEAN,
    composite_score NUMERIC(10, 4),
    rank INT,
    cluster_id INT,
    cluster_label VARCHAR(100),
    PRIMARY KEY (hs_code, partner)
);

CREATE TABLE IF NOT EXISTS cluster_eval (
    k INT PRIMARY KEY,
    inertia NUMERIC(20, 4),
    silhouette NUMERIC(10, 4)
);

CREATE TABLE IF NOT EXISTS sensitivity_summary (
    scenario VARCHAR(100) PRIMARY KEY,
    common_pairs INT,
    spearman_rho NUMERIC(10, 4),
    top5_overlap INT,
    top10_overlap INT,
    max_rank_shift INT,
    note TEXT
);
