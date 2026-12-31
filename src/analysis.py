import json
import numpy as np
import pandas as pd
from psycopg2.extras import execute_values
from scipy.stats import spearmanr
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from src.db import BASE_DIR, get_conn

OUT_DIR = BASE_DIR / "data" / "processed"
MIN_BASE_USD = 1_000_000.0
MIN_TOTAL_EXPORT_USD = 10_000_000.0
MIN_YEARS_ELIGIBLE = 4
WEIGHTS = {
    "export": 0.35,
    "growth": 0.30,
    "consistency": 0.20,
    "completeness": 0.15,
}


def load_export_data():
    csv_path = OUT_DIR / "trade_clean.csv"
    df = pd.read_csv(csv_path, dtype={"hs_code": str})
    df["hs_code"] = df["hs_code"].str.zfill(4)
    df["trade_value"] = pd.to_numeric(df["trade_value"], errors="coerce")
    return df[df["trade_flow"] == "Export"].copy()


def minmax(series):
    valid = series.dropna()
    if valid.empty or valid.max() == valid.min():
        return pd.Series(np.where(series.notna(), 0.5, np.nan), index=series.index)
    return (series - valid.min()) / (valid.max() - valid.min())


def compute_metrics(exp_df, expected_years=6):
    rows = []
    for (hs_code, partner), g in exp_df.groupby(["hs_code", "partner"], sort=True):
        g = g.sort_values("year")
        produk = g["produk"].dropna().iloc[0] if not g["produk"].dropna().empty else hs_code
        present = g[g["trade_value"].notna()].copy()
        years_present = len(present)
        completeness = years_present / expected_years
        total_export = float(present["trade_value"].sum()) if years_present > 0 else np.nan
        avg_export = float(present["trade_value"].mean()) if years_present > 0 else np.nan
        last_year = int(present["year"].max()) if years_present > 0 else np.nan
        last_val = float(present.iloc[-1]["trade_value"]) if years_present > 0 else np.nan

        cagr_pct = np.nan
        small_base_flag = False
        if years_present >= 2:
            y0 = int(present.iloc[0]["year"])
            y1 = int(present.iloc[-1]["year"])
            v0 = float(present.iloc[0]["trade_value"])
            v1 = float(present.iloc[-1]["trade_value"])
            if v0 < MIN_BASE_USD:
                small_base_flag = True
            elif y1 > y0 and v0 > 0 and v1 >= 0:
                cagr_pct = ((v1 / v0) ** (1.0 / (y1 - y0)) - 1.0) * 100.0

        yoy_list = []
        vals = present.set_index("year")["trade_value"].to_dict()
        for y in sorted(vals.keys()):
            if (y - 1) in vals and vals[y - 1] >= MIN_BASE_USD:
                yoy_list.append((vals[y] - vals[y - 1]) / vals[y - 1])

        if len(yoy_list) >= 2:
            yoy_arr = np.clip(np.array(yoy_list), -1.0, 2.0)
            yoy_mean_pct = float(yoy_arr.mean() * 100.0)
            yoy_std = float(yoy_arr.std(ddof=0))
            pos_yoy_ratio = float((yoy_arr > 0).mean())
            consistency_raw = 0.6 * pos_yoy_ratio + 0.4 * (1.0 / (1.0 + yoy_std))
        else:
            yoy_mean_pct = np.nan
            yoy_std = np.nan
            pos_yoy_ratio = np.nan
            consistency_raw = np.nan

        rows.append(
            {
                "hs_code": hs_code,
                "produk": produk,
                "partner": partner,
                "years_present": years_present,
                "expected_years": expected_years,
                "completeness_ratio": completeness,
                "total_export_usd": total_export,
                "avg_export_usd": avg_export,
                "last_year": last_year,
                "last_year_export_usd": last_val,
                "cagr_pct": cagr_pct,
                "yoy_mean_pct": yoy_mean_pct,
                "yoy_std": yoy_std,
                "pos_yoy_ratio": pos_yoy_ratio,
                "consistency_raw": consistency_raw,
                "small_base_flag": small_base_flag,
            }
        )
    return pd.DataFrame(rows)


def score_pairs(metrics_df, weights=None):
    if weights is None:
        weights = WEIGHTS
    df = metrics_df.copy()
    df["log_export"] = np.log1p(df["total_export_usd"].clip(lower=0))

    cagr_valid = df["cagr_pct"].dropna()
    if not cagr_valid.empty:
        lo, hi = cagr_valid.quantile(0.05), cagr_valid.quantile(0.95)
        df["cagr_winsor"] = df["cagr_pct"].clip(lower=lo, upper=hi)
    else:
        df["cagr_winsor"] = np.nan

    df["norm_export"] = minmax(df["log_export"])
    df["norm_growth"] = minmax(df["cagr_winsor"])
    df["norm_consistency"] = minmax(df["consistency_raw"])
    df["norm_completeness"] = df["completeness_ratio"].clip(0, 1)

    df["eligible"] = (
        (df["years_present"] >= min(MIN_YEARS_ELIGIBLE, df["expected_years"].iloc[0]))
        & (df["total_export_usd"] >= MIN_TOTAL_EXPORT_USD)
        & df["norm_export"].notna()
        & df["norm_growth"].notna()
        & df["norm_consistency"].notna()
    )

    score = pd.Series(0.0, index=df.index)
    active_w = {k: v for k, v in weights.items() if v > 0}
    w_sum = sum(active_w.values())
    norm_cols = {
        "export": "norm_export",
        "growth": "norm_growth",
        "consistency": "norm_consistency",
        "completeness": "norm_completeness",
    }
    for k, w in active_w.items():
        score = score + (w / w_sum) * df[norm_cols[k]]

    df["composite_score"] = np.where(df["eligible"], score * 100.0, np.nan)
    df = df.sort_values(
        ["eligible", "composite_score", "total_export_usd"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
    df["rank"] = np.where(df["eligible"], np.arange(1, len(df) + 1), np.nan)
    return df


def run_clustering(scored_df):
    elig = scored_df[scored_df["eligible"]].copy()
    feat_cols = ["log_export", "cagr_winsor", "consistency_raw", "completeness_ratio"]
    X = elig[feat_cols].values
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    eval_rows = []
    best_k = 2
    best_sil = -1.0
    for k in range(2, 7):
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = km.fit_predict(X_scaled)
        sil = float(silhouette_score(X_scaled, labels))
        eval_rows.append({"k": k, "inertia": float(km.inertia_), "silhouette": round(sil, 4)})
        if sil > best_sil:
            best_sil = sil
            best_k = k

    eval_df = pd.DataFrame(eval_rows)
    final_km = KMeans(n_clusters=best_k, random_state=42, n_init=10)
    elig["cluster_id"] = final_km.fit_predict(X_scaled)

    profiles = (
        elig.groupby("cluster_id", as_index=False)
        .agg(
            count=("hs_code", "size"),
            avg_export_usd=("total_export_usd", "mean"),
            avg_cagr_pct=("cagr_pct", "mean"),
            avg_consistency=("consistency_raw", "mean"),
            avg_completeness=("completeness_ratio", "mean"),
            avg_score=("composite_score", "mean"),
        )
        .sort_values("avg_score", ascending=False)
        .reset_index(drop=True)
    )

    label_map = {}
    exp_med = elig["total_export_usd"].median()
    for _, r in profiles.iterrows():
        cid = int(r["cluster_id"])
        if r["avg_completeness"] < 0.90:
            lbl = "Data Kurang Lengkap"
        elif r["avg_cagr_pct"] > 5.0 and r["avg_export_usd"] >= exp_med:
            lbl = "Skala Besar & Tumbuh Tinggi"
        elif r["avg_cagr_pct"] > 5.0:
            lbl = "Tumbuh Tinggi"
        elif r["avg_export_usd"] >= exp_med:
            lbl = "Skala Besar & Melambat"
        else:
            lbl = "Skala Menengah & Melambat"
        label_map[cid] = lbl

    profiles["cluster_label"] = profiles["cluster_id"].map(label_map)
    elig["cluster_label"] = elig["cluster_id"].map(label_map)

    out = scored_df.merge(
        elig[["hs_code", "partner", "cluster_id", "cluster_label"]],
        on=["hs_code", "partner"],
        how="left",
    )
    return out, eval_df, profiles, best_k, best_sil


def compare_scenario(base_df, scen_df, scenario_name, note):
    b = base_df[base_df["eligible"]][["hs_code", "partner", "rank", "composite_score"]].rename(
        columns={"rank": "base_rank", "composite_score": "base_score"}
    )
    s = scen_df[scen_df["eligible"]][["hs_code", "partner", "rank", "composite_score"]].rename(
        columns={"rank": "scen_rank", "composite_score": "scen_score"}
    )
    m = b.merge(s, on=["hs_code", "partner"], how="inner")
    rho, _ = spearmanr(m["base_rank"], m["scen_rank"])
    base_top5 = set(b.sort_values("base_rank").head(5).apply(lambda r: f"{r.hs_code}-{r.partner}", axis=1))
    scen_top5 = set(s.sort_values("scen_rank").head(5).apply(lambda r: f"{r.hs_code}-{r.partner}", axis=1))
    base_top10 = set(b.sort_values("base_rank").head(10).apply(lambda r: f"{r.hs_code}-{r.partner}", axis=1))
    scen_top10 = set(s.sort_values("scen_rank").head(10).apply(lambda r: f"{r.hs_code}-{r.partner}", axis=1))
    m["rank_diff"] = m["scen_rank"] - m["base_rank"]
    m["scenario"] = scenario_name
    summary = {
        "scenario": scenario_name,
        "common_pairs": int(len(m)),
        "spearman_rho": round(float(rho), 4),
        "top5_overlap": int(len(base_top5 & scen_top5)),
        "top10_overlap": int(len(base_top10 & scen_top10)),
        "max_rank_shift": int(m["rank_diff"].abs().max()),
        "note": note,
    }
    return summary, m


def build_reasons(row):
    parts = [
        f"Total ekspor 2020-2025 USD {row['total_export_usd'] / 1e9:.2f} M",
        f"CAGR {row['cagr_pct']:.1f}%/tahun",
        f"konsistensi YoY positif {row['pos_yoy_ratio'] * 100:.0f}%",
        f"kelengkapan {row['years_present']}/{row['expected_years']} tahun",
    ]
    if pd.notna(row.get("cluster_label")):
        parts.append(f"klaster {row['cluster_label']}")
    return "; ".join(parts)


def yearly_yoy_check(exp_df):
    yr = exp_df.groupby("year", as_index=False)["trade_value"].sum().sort_values("year")
    yr["yoy_pct"] = yr["trade_value"].pct_change() * 100.0
    return yr


def save_to_db(scored_df, eval_df, sens_df):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS analysis_scores")
            cur.execute(
                """
                CREATE TABLE analysis_scores (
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
                )
                """
            )
            vals = []
            for r in scored_df.itertuples(index=False):
                vals.append(
                    (
                        r.hs_code,
                        r.produk,
                        r.partner,
                        int(r.years_present),
                        int(r.expected_years),
                        None if pd.isna(r.completeness_ratio) else float(r.completeness_ratio),
                        None if pd.isna(r.total_export_usd) else float(r.total_export_usd),
                        None if pd.isna(r.avg_export_usd) else float(r.avg_export_usd),
                        None if pd.isna(r.last_year) else int(r.last_year),
                        None if pd.isna(r.last_year_export_usd) else float(r.last_year_export_usd),
                        None if pd.isna(r.cagr_pct) else float(r.cagr_pct),
                        None if pd.isna(r.yoy_mean_pct) else float(r.yoy_mean_pct),
                        None if pd.isna(r.yoy_std) else float(r.yoy_std),
                        None if pd.isna(r.pos_yoy_ratio) else float(r.pos_yoy_ratio),
                        None if pd.isna(r.consistency_raw) else float(r.consistency_raw),
                        bool(r.small_base_flag),
                        bool(r.eligible),
                        None if pd.isna(r.composite_score) else float(r.composite_score),
                        None if pd.isna(r.rank) else int(r.rank),
                        None if pd.isna(r.cluster_id) else int(r.cluster_id),
                        None if pd.isna(r.cluster_label) else str(r.cluster_label),
                    )
                )
            execute_values(cur, "INSERT INTO analysis_scores VALUES %s", vals)

            cur.execute("DROP TABLE IF EXISTS cluster_eval")
            cur.execute(
                """
                CREATE TABLE cluster_eval (
                    k INT PRIMARY KEY,
                    inertia NUMERIC(20, 4),
                    silhouette NUMERIC(10, 4)
                )
                """
            )
            execute_values(
                cur,
                "INSERT INTO cluster_eval VALUES %s",
                [(int(r.k), float(r.inertia), float(r.silhouette)) for r in eval_df.itertuples(index=False)],
            )

            cur.execute("DROP TABLE IF EXISTS sensitivity_summary")
            cur.execute(
                """
                CREATE TABLE sensitivity_summary (
                    scenario VARCHAR(100) PRIMARY KEY,
                    common_pairs INT,
                    spearman_rho NUMERIC(10, 4),
                    top5_overlap INT,
                    top10_overlap INT,
                    max_rank_shift INT,
                    note TEXT
                )
                """
            )
            execute_values(
                cur,
                "INSERT INTO sensitivity_summary VALUES %s",
                [
                    (
                        r.scenario,
                        int(r.common_pairs),
                        float(r.spearman_rho),
                        int(r.top5_overlap),
                        int(r.top10_overlap),
                        int(r.max_rank_shift),
                        r.note,
                    )
                    for r in sens_df.itertuples(index=False)
                ],
            )
        conn.commit()


def main():
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9
    exp_df = load_export_data()
    base_metrics = compute_metrics(exp_df, expected_years=6)
    base_scored = score_pairs(base_metrics, WEIGHTS)
    scored_df, eval_df, profiles_df, best_k, best_sil = run_clustering(base_scored)

    exp_no2025 = exp_df[exp_df["year"] <= 2024].copy()
    scen1_df = score_pairs(compute_metrics(exp_no2025, expected_years=5), WEIGHTS)
    s1_sum, s1_cmp = compare_scenario(
        scored_df,
        scen1_df,
        "A_no_2025",
        "Hapus tahun 2025 (periode 2020-2024)",
    )

    target_row = scored_df[scored_df["eligible"]].iloc[5]
    exp_shock = exp_df.copy()
    mask = (
        (exp_shock["hs_code"] == target_row["hs_code"])
        & (exp_shock["partner"] == target_row["partner"])
        & (exp_shock["year"] == target_row["last_year"])
    )
    exp_shock.loc[mask, "trade_value"] = exp_shock.loc[mask, "trade_value"] * 2.0
    scen2_df = score_pairs(compute_metrics(exp_shock, expected_years=6), WEIGHTS)
    s2_sum, s2_cmp = compare_scenario(
        scored_df,
        scen2_df,
        "B_export_plus_100pct",
        f"Rank #6 ({target_row['hs_code']}-{target_row['partner']}) tahun {int(target_row['last_year'])} dinaikkan 100%",
    )

    no_growth_weights = {
        "export": 0.35 / 0.70,
        "growth": 0.0,
        "consistency": 0.20 / 0.70,
        "completeness": 0.15 / 0.70,
    }
    scen3_df = score_pairs(base_metrics, no_growth_weights)
    s3_sum, s3_cmp = compare_scenario(
        scored_df,
        scen3_df,
        "C_drop_growth",
        "Hapus indikator pertumbuhan (CAGR), bobot 3 indikator lain dinormalisasi ulang",
    )

    sens_df = pd.DataFrame([s1_sum, s2_sum, s3_sum])
    sens_cmp_df = pd.concat([s1_cmp, s2_cmp, s3_cmp], ignore_index=True)

    top10 = scored_df[scored_df["eligible"]].head(10).copy()
    top10["alasan"] = top10.apply(build_reasons, axis=1)
    top5 = top10.head(5).copy()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    scored_df.to_csv(OUT_DIR / "analysis_scores.csv", index=False)
    eval_df.to_csv(OUT_DIR / "cluster_eval.csv", index=False)
    profiles_df.to_csv(OUT_DIR / "cluster_profiles.csv", index=False)
    sens_df.to_csv(OUT_DIR / "sensitivity_summary.csv", index=False)
    sens_cmp_df.to_csv(OUT_DIR / "sensitivity_rank_compare.csv", index=False)
    top5.to_csv(OUT_DIR / "recommendations_top5.csv", index=False)

    yr_check = yearly_yoy_check(exp_df)
    yr_check.to_csv(OUT_DIR / "yearly_export_trend.csv", index=False)

    meta = {
        "total_pairs": int(len(scored_df)),
        "eligible_pairs": int(scored_df["eligible"].sum()),
        "ineligible_pairs": int((~scored_df["eligible"]).sum()),
        "small_base_pairs": int(scored_df["small_base_flag"].sum()),
        "weights": WEIGHTS,
        "best_k": int(best_k),
        "best_silhouette": round(float(best_sil), 4),
    }
    (OUT_DIR / "analysis_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    save_to_db(scored_df, eval_df, sens_df)

    print("META:", json.dumps(meta))
    print("\nTREN EKSPOR TAHUNAN (30 HS-4 TERPILIH):")
    print(yr_check.to_string(index=False))
    print("\nTOP 10 REKOMENDASI:")
    print(
        top10[
            [
                "rank",
                "hs_code",
                "partner",
                "total_export_usd",
                "cagr_pct",
                "pos_yoy_ratio",
                "completeness_ratio",
                "composite_score",
                "cluster_label",
            ]
        ].to_string(index=False)
    )
    print("\nEVALUASI K-MEANS:")
    print(eval_df.to_string(index=False))
    print("\nPROFIL CLUSTER:")
    print(profiles_df.to_string(index=False))
    print("\nUJI SENSITIVITAS:")
    print(sens_df.to_string(index=False))
    print("\nCONTOH PASANGAN TIDAK ELIGIBLE:")
    print(
        scored_df[~scored_df["eligible"]][
            ["hs_code", "partner", "years_present", "total_export_usd", "cagr_pct", "small_base_flag"]
        ]
        .head(15)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
