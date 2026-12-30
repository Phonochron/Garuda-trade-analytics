import argparse
import csv
import json
import logging
import os
import re
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from psycopg2.extras import execute_values

from src.db import BASE_DIR, get_conn, init_schema

load_dotenv()

DATA_URL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
REF_HS_URL = "https://comtradeapi.un.org/files/v1/app/reference/HS.json"
SOURCE_NAME = "UN Comtrade API v1"
REPORTER_CODE = 360
REPORTER_NAME = "Indonesia"
PARTNERS = {
    156: "China",
    392: "Japan",
    699: "India",
    842: "United States",
    410: "South Korea",
}
FLOWS = {
    "X": "Export",
    "M": "Import",
}
YEARS = [2020, 2021, 2022, 2023, 2024, 2025]
RAW_DIR = BASE_DIR / "data" / "raw"
LOG_DIR = BASE_DIR / "logs"
HS4_PATTERN = re.compile(r"^\d{4}$")


def setup_logger():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("acquire")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        fh = logging.FileHandler(LOG_DIR / "acquisition.log", encoding="utf-8")
        fh.setFormatter(fmt)
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(fh)
        logger.addHandler(sh)
    return logger


def fetch_hs_labels(logger):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ref_path = RAW_DIR / "hs_reference.json"
    if ref_path.exists():
        data = json.loads(ref_path.read_text(encoding="utf-8"))
    else:
        resp = requests.get(REF_HS_URL, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        ref_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        logger.info("Downloaded HS reference metadata")
    labels = {}
    for item in data.get("results", []):
        code = str(item.get("id", "")).strip()
        text = str(item.get("text", "")).strip()
        if HS4_PATTERN.match(code):
            if text.startswith(code + " - "):
                text = text[len(code) + 3 :]
            labels[code] = text
    return labels


def fetch_slice(api_key, partner_code, year, flow_code, max_retries=3):
    headers = {"Ocp-Apim-Subscription-Key": api_key}
    params = {
        "reporterCode": REPORTER_CODE,
        "partnerCode": partner_code,
        "partner2Code": 0,
        "motCode": 0,
        "customsCode": "C00",
        "period": year,
        "flowCode": flow_code,
    }
    last_status = None
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(DATA_URL, headers=headers, params=params, timeout=90)
            last_status = resp.status_code
            if resp.status_code == 200:
                payload = resp.json()
                return payload, last_status, attempt - 1, None
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 5 * attempt))
                time.sleep(wait)
                last_error = "HTTP 429 rate limited"
                continue
            last_error = f"HTTP {resp.status_code}: {resp.text[:300]}"
            if resp.status_code >= 500:
                time.sleep(3 * attempt)
                continue
            return None, last_status, attempt - 1, last_error
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(3 * attempt)
    return None, last_status, max_retries - 1, last_error


def upsert_rows(rows):
    if not rows:
        return
    sql = """
        INSERT INTO raw_trade (
            reporter, partner, hs_code, produk, year,
            trade_flow, trade_value, source, retrieved_at
        )
        VALUES %s
        ON CONFLICT (reporter, partner, hs_code, year, trade_flow, source)
        DO UPDATE SET
            produk = EXCLUDED.produk,
            trade_value = EXCLUDED.trade_value,
            retrieved_at = EXCLUDED.retrieved_at
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            execute_values(cur, sql, rows, page_size=500)
        conn.commit()


def write_log_row(run_id, partner_name, partner_code, year, flow_name, flow_code, status, http_status, count, retries, error_msg):
    sql = """
        INSERT INTO acquisition_log (
            run_id, logged_at, partner, partner_code, year,
            trade_flow, flow_code, endpoint, status, http_status,
            record_count, retry_count, error_message
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    run_id,
                    datetime.now(timezone.utc).replace(tzinfo=None),
                    partner_name,
                    partner_code,
                    year,
                    flow_name,
                    flow_code,
                    DATA_URL,
                    status,
                    http_status,
                    count,
                    retries,
                    error_msg,
                ),
            )
        conn.commit()


def get_failed_tasks():
    sql = """
        SELECT partner_code, year, flow_code
        FROM (
            SELECT partner_code, year, flow_code, status,
                   ROW_NUMBER() OVER (
                       PARTITION BY partner_code, year, flow_code
                       ORDER BY id DESC
                   ) AS rn
            FROM acquisition_log
        ) t
        WHERE rn = 1 AND status = 'failed'
        ORDER BY year, partner_code, flow_code
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()


def select_top_30_hs(logger):
    sql = """
        SELECT
            hs_code,
            MAX(produk) AS produk,
            SUM(trade_value) AS total_export_usd,
            COUNT(DISTINCT partner) AS partner_count,
            COUNT(DISTINCT year) AS year_count
        FROM raw_trade
        WHERE trade_flow = 'Export'
          AND year BETWEEN 2020 AND 2025
          AND trade_value IS NOT NULL
        GROUP BY hs_code
        HAVING COUNT(DISTINCT partner) = %s
        ORDER BY total_export_usd DESC
        LIMIT 30
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (len(PARTNERS),))
            results = cur.fetchall()
            cur.execute("DELETE FROM selected_hs")
            insert_sql = """
                INSERT INTO selected_hs (
                    hs_code, produk, total_export_usd,
                    partner_count, year_count, rank_no, selected_at
                )
                VALUES %s
            """
            values = [
                (r[0], r[1], r[2], r[3], r[4], idx + 1, now)
                for idx, r in enumerate(results)
            ]
            if values:
                execute_values(cur, insert_sql, values)
        conn.commit()

    out_csv = RAW_DIR / "selected_30_hs.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank_no", "hs_code", "produk", "total_export_usd", "partner_count", "year_count"])
        for idx, r in enumerate(results):
            w.writerow([idx + 1, r[0], r[1], r[2], r[3], r[4]])
    logger.info("Selected %d HS-4 codes saved to selected_hs and %s", len(results), out_csv)
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--sleep", type=float, default=1.2)
    args = parser.parse_args()

    api_key = os.getenv("COMTRADE_API_KEY", "").strip()
    if not api_key or api_key == "your_comtrade_api_key_here":
        raise SystemExit("COMTRADE_API_KEY belum diisi di .env")

    logger = setup_logger()
    init_schema()
    hs_labels = fetch_hs_labels(logger)

    if args.retry_failed:
        tasks = get_failed_tasks()
        logger.info("Retry mode: %d failed tasks", len(tasks))
    else:
        tasks = [(p, y, f) for y in YEARS for p in PARTNERS for f in FLOWS]
        logger.info("Full mode: %d tasks", len(tasks))

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    success_n = 0
    empty_n = 0
    failed_n = 0
    total_hs4_rows = 0

    for partner_code, year, flow_code in tasks:
        partner_name = PARTNERS[partner_code]
        flow_name = FLOWS[flow_code]
        payload, http_status, retries, err = fetch_slice(api_key, partner_code, year, flow_code)

        if payload is None:
            failed_n += 1
            write_log_row(run_id, partner_name, partner_code, year, flow_name, flow_code, "failed", http_status, 0, retries, err)
            logger.error("FAILED %s %s %s | %s", partner_name, year, flow_name, err)
            time.sleep(args.sleep)
            continue

        RAW_DIR.mkdir(parents=True, exist_ok=True)
        raw_file = RAW_DIR / f"idn_{partner_code}_{year}_{flow_code}.json"
        raw_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        retrieved_at = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = []
        seen = set()
        for item in payload.get("data", []):
            cmd = str(item.get("cmdCode", "")).strip()
            if not HS4_PATTERN.match(cmd):
                continue
            key = (REPORTER_NAME, partner_name, cmd, int(item["refYear"]), flow_name, SOURCE_NAME)
            if key in seen:
                continue
            seen.add(key)
            val = item.get("primaryValue")
            if val is not None:
                val = float(val)
            produk = hs_labels.get(cmd) or item.get("cmdDesc")
            rows.append((REPORTER_NAME, partner_name, cmd, produk, int(item["refYear"]), flow_name, val, SOURCE_NAME, retrieved_at))

        if not rows:
            empty_n += 1
            write_log_row(run_id, partner_name, partner_code, year, flow_name, flow_code, "empty", http_status, 0, retries, None)
            logger.warning("EMPTY %s %s %s", partner_name, year, flow_name)
        else:
            upsert_rows(rows)
            success_n += 1
            total_hs4_rows += len(rows)
            write_log_row(run_id, partner_name, partner_code, year, flow_name, flow_code, "success", http_status, len(rows), retries, None)
            logger.info("SUCCESS %s %s %s | %d HS-4 rows", partner_name, year, flow_name, len(rows))

        time.sleep(args.sleep)

    logger.info("Run %s done | success=%d empty=%d failed=%d hs4_rows=%d", run_id, success_n, empty_n, failed_n, total_hs4_rows)
    if not args.retry_failed or success_n > 0:
        select_top_30_hs(logger)


if __name__ == "__main__":
    main()

