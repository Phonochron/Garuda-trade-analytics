import pandas as pd
from psycopg2.extras import execute_values

from src.db import BASE_DIR, get_conn, init_schema

OUT_DIR = BASE_DIR / "data" / "processed"
REPORTER = "Indonesia"
PARTNERS = ["China", "Japan", "India", "United States", "South Korea"]
YEARS = [2020, 2021, 2022, 2023, 2024, 2025]
FLOWS = ["Export", "Import"]
SOURCE_NAME = "UN Comtrade API v1"


def load_selected_and_raw():
    with get_conn() as conn:
        hs_df = pd.read_sql(
            "SELECT hs_code, produk, rank_no FROM selected_hs ORDER BY rank_no",
            conn,
        )
        raw_df = pd.read_sql(
            """
            SELECT r.reporter, r.partner, r.hs_code, r.produk, r.year,
                   r.trade_flow, r.trade_value, r.source, r.retrieved_at
            FROM raw_trade r
            INNER JOIN selected_hs s ON s.hs_code = r.hs_code
            WHERE r.year BETWEEN 2020 AND 2025
              AND r.trade_flow IN ('Export', 'Import')
            """,
            conn,
        )
    return hs_df, raw_df


def build_clean_df(hs_df, raw_df):
    raw_df = raw_df.copy()
    raw_df["reporter"] = raw_df["reporter"].astype(str).str.strip()
    raw_df["partner"] = raw_df["partner"].astype(str).str.strip()
    raw_df["hs_code"] = raw_df["hs_code"].astype(str).str.strip().str.zfill(4)
    raw_df["produk"] = raw_df["produk"].astype(str).str.strip()
    raw_df["year"] = raw_df["year"].astype(int)
    raw_df["trade_flow"] = raw_df["trade_flow"].astype(str).str.strip().str.title()
    raw_df["trade_value"] = pd.to_numeric(raw_df["trade_value"], errors="coerce")
    raw_df["source"] = raw_df["source"].astype(str).str.strip()

    key_cols = ["reporter", "partner", "hs_code", "year", "trade_flow", "source"]
    raw_df = raw_df.sort_values("retrieved_at").drop_duplicates(subset=key_cols, keep="last")

    grid_rows = [
        (REPORTER, p, row.hs_code, str(row.produk).strip(), y, f, SOURCE_NAME)
        for row in hs_df.itertuples(index=False)
        for p in PARTNERS
        for y in YEARS
        for f in FLOWS
    ]
    grid_df = pd.DataFrame(
        grid_rows,
        columns=["reporter", "partner", "hs_code", "produk_ref", "year", "trade_flow", "source"],
    )

    merged = grid_df.merge(raw_df, on=key_cols, how="left")
    merged["produk"] = merged["produk"].fillna(merged["produk_ref"])
    merged = merged.drop(columns=["produk_ref"])
    merged["is_missing"] = merged["trade_value"].isna()
    merged = merged[
        [
            "reporter",
            "partner",
            "hs_code",
            "produk",
            "year",
            "trade_flow",
            "trade_value",
            "source",
            "retrieved_at",
            "is_missing",
        ]
    ]
    return merged.sort_values(["hs_code", "partner", "trade_flow", "year"]).reset_index(drop=True)


def save_to_db(df):
    rows = []
    for r in df.itertuples(index=False):
        val = None if pd.isna(r.trade_value) else float(r.trade_value)
        ret = None if pd.isna(r.retrieved_at) else r.retrieved_at.to_pydatetime()
        rows.append(
            (
                r.reporter,
                r.partner,
                r.hs_code,
                r.produk,
                int(r.year),
                r.trade_flow,
                val,
                r.source,
                ret,
                bool(r.is_missing),
            )
        )
    sql = """
        INSERT INTO trade_clean (
            reporter, partner, hs_code, produk, year,
            trade_flow, trade_value, source, retrieved_at, is_missing
        )
        VALUES %s
        ON CONFLICT (reporter, partner, hs_code, year, trade_flow, source)
        DO UPDATE SET
            produk = EXCLUDED.produk,
            trade_value = EXCLUDED.trade_value,
            retrieved_at = EXCLUDED.retrieved_at,
            is_missing = EXCLUDED.is_missing
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            execute_values(cur, sql, rows, page_size=500)
        conn.commit()


def main():
    init_schema()
    hs_df, raw_df = load_selected_and_raw()
    clean_df = build_clean_df(hs_df, raw_df)

    dup_count = int(
        clean_df.duplicated(
            subset=["reporter", "partner", "hs_code", "year", "trade_flow", "source"]
        ).sum()
    )
    neg_count = int((clean_df["trade_value"] < 0).sum())
    if dup_count > 0:
        raise ValueError(f"Ditemukan {dup_count} duplikat pada trade_clean")
    if neg_count > 0:
        raise ValueError(f"Ditemukan {neg_count} nilai negatif pada trade_clean")

    save_to_db(clean_df)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    clean_csv = OUT_DIR / "trade_clean.csv"
    clean_df.to_csv(clean_csv, index=False)

    summary = (
        clean_df.groupby(["partner", "trade_flow"], as_index=False)
        .agg(
            expected_rows=("is_missing", "size"),
            present_rows=("is_missing", lambda s: int((~s).sum())),
            missing_rows=("is_missing", lambda s: int(s.sum())),
            total_value_usd=("trade_value", "sum"),
        )
    )
    summary["completeness_pct"] = (summary["present_rows"] / summary["expected_rows"] * 100).round(2)
    summary_csv = OUT_DIR / "trade_clean_summary.csv"
    summary.to_csv(summary_csv, index=False)

    total_rows = len(clean_df)
    missing_rows = int(clean_df["is_missing"].sum())
    present_rows = total_rows - missing_rows
    print(f"ETL selesai | total={total_rows} present={present_rows} missing={missing_rows} neg={neg_count} dup={dup_count}")
    print(summary.to_string(index=False))

    by_year = (
        clean_df.groupby("year", as_index=False)
        .agg(
            expected_rows=("is_missing", "size"),
            present_rows=("is_missing", lambda s: int((~s).sum())),
            missing_rows=("is_missing", lambda s: int(s.sum())),
        )
    )
    by_year["completeness_pct"] = (by_year["present_rows"] / by_year["expected_rows"] * 100).round(2)
    print("\nKelengkapan per tahun:")
    print(by_year.to_string(index=False))


if __name__ == "__main__":
    main()
