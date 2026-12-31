import pandas as pd

from src.ai_assistant import find_mentioned_hs, find_mentioned_partners, needs_trade_data
from src.analysis import WEIGHTS, compare_scenario, compute_metrics, score_pairs
from src.db import BASE_DIR
from src.etl import build_clean_df


def test_etl_preserves_missing_as_null_and_deduplicates():
    hs_df = pd.DataFrame([{"hs_code": "1511", "produk": "Palm oil", "rank_no": 1}])
    raw_df = pd.DataFrame(
        [
            {
                "reporter": "Indonesia",
                "partner": "China",
                "hs_code": "1511",
                "produk": "Palm oil",
                "year": 2020,
                "trade_flow": "Export",
                "trade_value": 100.0,
                "source": "UN Comtrade API v1",
                "retrieved_at": pd.Timestamp("2026-01-01"),
            },
            {
                "reporter": "Indonesia",
                "partner": "China",
                "hs_code": "1511",
                "produk": "Palm oil",
                "year": 2020,
                "trade_flow": "Export",
                "trade_value": 250.0,
                "source": "UN Comtrade API v1",
                "retrieved_at": pd.Timestamp("2026-01-02"),
            },
        ]
    )
    clean = build_clean_df(hs_df, raw_df)
    assert len(clean) == 60
    assert clean.duplicated(subset=["reporter", "partner", "hs_code", "year", "trade_flow", "source"]).sum() == 0
    row_2020 = clean[(clean["partner"] == "China") & (clean["year"] == 2020) & (clean["trade_flow"] == "Export")].iloc[0]
    assert row_2020["trade_value"] == 250.0
    assert bool(row_2020["is_missing"]) is False
    missing_rows = clean[clean["is_missing"]]
    assert len(missing_rows) == 59
    assert missing_rows["trade_value"].isna().all()


def test_weights_sum_to_one():
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-9


def test_small_base_sets_flag_and_nan_cagr():
    df = pd.DataFrame(
        [
            {"hs_code": "7113", "produk": "Jewellery", "partner": "India", "year": 2020, "trade_value": 200_000.0},
            {"hs_code": "7113", "produk": "Jewellery", "partner": "India", "year": 2021, "trade_value": 5_000_000.0},
            {"hs_code": "7113", "produk": "Jewellery", "partner": "India", "year": 2022, "trade_value": 20_000_000.0},
            {"hs_code": "7113", "produk": "Jewellery", "partner": "India", "year": 2023, "trade_value": 50_000_000.0},
        ]
    )
    m = compute_metrics(df, expected_years=6)
    assert bool(m.loc[0, "small_base_flag"]) is True
    assert pd.isna(m.loc[0, "cagr_pct"])
    assert abs(m.loc[0, "completeness_ratio"] - (4 / 6)) < 1e-6


def test_compare_scenario_identical_is_perfect():
    df = pd.DataFrame(
        [
            {"hs_code": f"100{i}", "produk": f"P{i}", "partner": "China", "year": y, "trade_value": 10_000_000.0 * (i + 1) * (1 + 0.1 * (y - 2020))}
            for i in range(6)
            for y in range(2020, 2026)
        ]
    )
    scored = score_pairs(compute_metrics(df, expected_years=6), WEIGHTS)
    summary, _ = compare_scenario(scored, scored, "same", "identical")
    assert summary["spearman_rho"] == 1.0
    assert summary["top5_overlap"] == 5
    assert summary["max_rank_shift"] == 0


def test_ai_routing_and_entity_extraction():
    assert needs_trade_data("Halo, apa kabar?") is False
    assert needs_trade_data("Apa 3 kombinasi prioritas ekspor?") is True
    assert find_mentioned_hs("Kenapa HS 1516 ke China peringkat 1?") == ["1516"]
    assert find_mentioned_partners("Kenapa HS 1516 ke China peringkat 1?") == ["China"]


def test_processed_outputs_invariants():
    data_dir = BASE_DIR / "data" / "processed"
    trade = pd.read_csv(data_dir / "trade_clean.csv", dtype={"hs_code": str})
    top5 = pd.read_csv(data_dir / "recommendations_top5.csv", dtype={"hs_code": str})
    assert len(trade) == 1800
    assert int(trade["is_missing"].sum()) == 85
    assert trade.loc[trade["is_missing"], "trade_value"].isna().all()
    assert len(top5) == 5
    assert top5["composite_score"].notna().all()
    assert top5["cagr_pct"].notna().all()
