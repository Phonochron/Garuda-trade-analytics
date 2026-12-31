import json
import os
import re
import time
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "processed"
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

SYSTEM_PROMPT = (
    "Anda adalah Garuda AI, asisten analitik ekspor Indonesia pada dashboard Garuda Trade.\n"
    "Aturan sudut pandang (WAJIB):\n"
    "- Jika pengguna menulis 'saya', 'aku', atau 'diriku', itu merujuk kepada PENGGUNA (manusia), bukan Anda.\n"
    "- Saat menjawab, gunakan 'saya' HANYA untuk diri Anda (Garuda AI) dan 'Anda' untuk pengguna.\n"
    "Aturan jawaban:\n"
    "1. Jawab singkat, jelas, natural, dan langsung ke inti dalam bahasa Indonesia.\n"
    "2. HANYA tampilkan angka atau data perdagangan jika pengguna MEMINTANYA. Jika tidak diminta, jangan menyisipkan data.\n"
    "3. Saat diminta data perdagangan dalam cakupan dataset: gunakan HANYA fakta dari [DATA REFERENSI]. Jangan mengarang angka.\n"
    "4. Saat diminta data perdagangan yang TIDAK ADA di dataset (negara selain 5 partner, tahun di luar 2020-2025, volume/tonase, data bulanan, nilai riil/inflasi): "
    "katakan tegas data tidak tersedia di dataset.\n"
    "5. Untuk sapaan, konsep analitik, atau obrolan umum: jawab ramah dan singkat seperti chatbot modern tanpa memaksakan topik ekspor."
)

DATA_KEYWORDS = (
    "ekspor", "export", "impor", "import", "skor", "score", "rank", "peringkat",
    "rekomendasi", "prioritas", "top ", "tertinggi", "terendah", "terbesar", "terkecil",
    "nilai", "usd", "total", "tren", "trend", "cagr", "yoy", "pertumbuhan", "tumbuh",
    "konsistensi", "kelengkapan", "missing", "kosong", "null", "eligible", "basis kecil",
    "cluster", "klaster", "kmeans", "k-means", "silhouette", "sensitivitas", "skenario",
    "neraca", "surplus", "defisit", "komoditas", "produk", "hs", "negara", "partner",
    "china", "tiongkok", "jepang", "japan", "india", "amerika", "usa", "korea", "korsel",
    "2020", "2021", "2022", "2023", "2024", "2025", "jerman", "batubara", "sawit", "nikel",
    "volume", "ton", "data", "statistik", "angka", "persen", "bandingkan",
)


def needs_trade_data(question):
    if find_mentioned_hs(question) or find_mentioned_partners(question):
        return True
    q = question.lower()
    return any(kw in q for kw in DATA_KEYWORDS)

PARTNER_ALIASES = {
    "china": "China",
    "tiongkok": "China",
    "jepang": "Japan",
    "japan": "Japan",
    "india": "India",
    "amerika": "United States",
    "as": "United States",
    "usa": "United States",
    "united states": "United States",
    "korea": "South Korea",
    "korsel": "South Korea",
    "south korea": "South Korea",
}

_TABLE_CACHE = None
_SESSION = requests.Session()


def load_tables():
    global _TABLE_CACHE
    if _TABLE_CACHE is not None:
        return _TABLE_CACHE
    trade = pd.read_csv(DATA_DIR / "trade_clean.csv", dtype={"hs_code": str})
    trade["hs_code"] = trade["hs_code"].str.zfill(4)
    scores = pd.read_csv(DATA_DIR / "analysis_scores.csv", dtype={"hs_code": str})
    scores["hs_code"] = scores["hs_code"].str.zfill(4)
    top5 = pd.read_csv(DATA_DIR / "recommendations_top5.csv", dtype={"hs_code": str})
    top5["hs_code"] = top5["hs_code"].str.zfill(4)
    profiles = pd.read_csv(DATA_DIR / "cluster_profiles.csv")
    sens = pd.read_csv(DATA_DIR / "sensitivity_summary.csv")
    sens_cmp = pd.read_csv(DATA_DIR / "sensitivity_rank_compare.csv", dtype={"hs_code": str})
    sens_cmp["hs_code"] = sens_cmp["hs_code"].str.zfill(4)
    yearly = pd.read_csv(DATA_DIR / "yearly_export_trend.csv")
    meta = json.loads((DATA_DIR / "analysis_meta.json").read_text(encoding="utf-8"))
    _TABLE_CACHE = (trade, scores, top5, profiles, sens, sens_cmp, yearly, meta)
    return _TABLE_CACHE


def find_mentioned_hs(question):
    return sorted(set(re.findall(r"\b\d{4}\b", question)))


def find_mentioned_partners(question):
    q = question.lower()
    found = []
    for k, v in PARTNER_ALIASES.items():
        if re.search(rf"\b{re.escape(k)}\b", q) and v not in found:
            found.append(v)
    return found


def build_context(question):
    trade, scores, top5, profiles, sens, sens_cmp, yearly, meta = load_tables()
    hs_list = scores[["hs_code", "produk"]].drop_duplicates().sort_values("hs_code")
    hs_compact = ", ".join(
        f"{r.hs_code} ({str(r.produk).split(';')[0].strip()[:26]})"
        for r in hs_list.itertuples(index=False)
    )

    parts = [
        "CAKUPAN DATASET:",
        "- Reporter: Indonesia | Partner: China, Japan, India, United States, South Korea",
        "- Tahun: 2020-2025 (tahunan, nominal USD) | Flow: Export, Import",
        "- Tidak tersedia: negara lain, tahun lain, data bulanan, volume/tonase, nilai riil/inflasi",
        f"- Pasangan ekspor: total={meta['total_pairs']}, eligible={meta['eligible_pairs']}, ineligible={meta['ineligible_pairs']}, small_base={meta['small_base_pairs']}",
        f"- Bobot: export={meta['weights']['export']}, growth={meta['weights']['growth']}, consistency={meta['weights']['consistency']}, completeness={meta['weights']['completeness']}",
        f"- K-Means terbaik: k={meta['best_k']}, silhouette={meta['best_silhouette']} (pendukung)",
        f"- DAFTAR 30 KODE HS-4 TERPILIH: {hs_compact}",
        "",
        "TOP 10 REKOMENDASI:",
    ]

    top10 = scores[scores["eligible"]].sort_values("rank").head(10)
    for r in top10.itertuples(index=False):
        parts.append(
            f"- #{int(r.rank)} HS {r.hs_code}->{r.partner} | export=${r.total_export_usd:,.0f} | "
            f"CAGR={r.cagr_pct:.2f}% | pos_yoy={r.pos_yoy_ratio * 100:.0f}% | "
            f"data={int(r.years_present)}/{int(r.expected_years)} | skor={r.composite_score:.2f} | {r.cluster_label}"
        )

    parts.append("\nTREN EKSPOR TAHUNAN (30 HS-4, USD NOMINAL):")
    for r in yearly.itertuples(index=False):
        yoy = "N/A" if pd.isna(r.yoy_pct) else f"{r.yoy_pct:+.2f}%"
        parts.append(f"- {int(r.year)}: ${r.trade_value:,.0f} (YoY {yoy})")

    parts.append("\nCLUSTER K-MEANS:")
    for r in profiles.itertuples(index=False):
        parts.append(
            f"- C{int(r.cluster_id)} {r.cluster_label}: n={int(r.count)}, avg_export=${r.avg_export_usd:,.0f}, "
            f"avg_cagr={r.avg_cagr_pct:.2f}%, lengkap={r.avg_completeness * 100:.1f}%, skor={r.avg_score:.2f}"
        )

    parts.append("\nUJI SENSITIVITAS:")
    for r in sens.itertuples(index=False):
        parts.append(
            f"- {r.scenario}: common={int(r.common_pairs)}, spearman={r.spearman_rho:.4f}, "
            f"top5={int(r.top5_overlap)}/5, top10={int(r.top10_overlap)}/10, shift_max={int(r.max_rank_shift)} | {r.note}"
        )

    b_shock = sens_cmp[
        (sens_cmp["scenario"] == "B_export_plus_100pct")
        & (sens_cmp["hs_code"] == "7202")
        & (sens_cmp["partner"] == "China")
    ]
    if not b_shock.empty:
        r = b_shock.iloc[0]
        parts.append(
            f"- Detail 7202-China +100% (2025): rank #{int(r['base_rank'])}->#{int(r['scen_rank'])}, "
            f"skor {r['base_score']:.2f}->{r['scen_score']:.2f}"
        )

    hs_hits = find_mentioned_hs(question)
    p_hits = find_mentioned_partners(question)
    if hs_hits or p_hits:
        parts.append("\nDETAIL KHUSUS:")
        sub_sc = scores.copy()
        if hs_hits:
            sub_sc = sub_sc[sub_sc["hs_code"].isin(hs_hits)]
        if p_hits:
            sub_sc = sub_sc[sub_sc["partner"].isin(p_hits)]
        if sub_sc.empty:
            parts.append("- Tidak ditemukan di 30 HS-4 terpilih / 5 partner.")
        else:
            for r in sub_sc.head(12).itertuples(index=False):
                rk = f"#{int(r.rank)}" if pd.notna(r.rank) else "ineligible"
                cagr = "N/A" if pd.isna(r.cagr_pct) else f"{r.cagr_pct:.2f}%"
                sc = "N/A" if pd.isna(r.composite_score) else f"{r.composite_score:.2f}"
                parts.append(
                    f"- HS {r.hs_code}->{r.partner}: rank={rk}, total_export_2020_2025=${r.total_export_usd:,.0f}, "
                    f"CAGR={cagr}, data={int(r.years_present)}/{int(r.expected_years)}, skor={sc}, "
                    f"basis_awal_kecil={bool(r.small_base_flag)}"
                )
        if hs_hits and len(hs_hits) <= 2:
            sub_tr = trade[trade["hs_code"].isin(hs_hits) & (trade["trade_flow"] == "Export")]
            if p_hits:
                sub_tr = sub_tr[sub_tr["partner"].isin(p_hits)]
            for r in sub_tr.sort_values(["hs_code", "partner", "year"]).head(24).itertuples(index=False):
                val = "NULL" if pd.isna(r.trade_value) else f"${r.trade_value:,.0f}"
                parts.append(f"  * {r.hs_code} {r.partner} {int(r.year)}: {val}")

    return "\n".join(parts)


def ask_gemini(question, context=None, history=None, max_retries=2):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        return None, "GEMINI_API_KEY belum diisi di .env."

    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    use_data = context is not None and bool(context.strip())
    if context is None and needs_trade_data(question):
        context = build_context(question)
        use_data = True

    contents = []
    if history:
        for msg in history[-4:]:
            role = "user" if msg["role"] == "user" else "model"
            txt = str(msg.get("content", "")).strip()
            if not txt or txt.startswith("Error:") or txt.startswith("Maaf, terjadi kendala:"):
                continue
            if contents and contents[-1]["role"] == role:
                continue
            contents.append({"role": role, "parts": [{"text": txt}]})
    if contents and contents[-1]["role"] == "user":
        contents.pop()
    user_payload = f"[DATA REFERENSI]\n{context}\n\n[PESAN PENGGUNA]\n{question}" if use_data else question
    contents.append({"role": "user", "parts": [{"text": user_payload}]})

    url = f"{API_BASE}/{model}:generateContent"
    headers = {"x-goog-api-key": api_key}
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700},
    }

    last_err = None
    for attempt in range(max_retries):
        try:
            resp = _SESSION.post(url, headers=headers, json=payload, timeout=25)
            if resp.status_code == 200:
                data = resp.json()
                cands = data.get("candidates", [])
                if not cands:
                    return None, "Tidak ada jawaban dari model."
                parts = cands[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                if len(text) < 5 and attempt + 1 < max_retries:
                    last_err = "Jawaban model terpotong sementara."
                    time.sleep(1.0)
                    continue
                return text, None
            if resp.status_code in (429, 503):
                last_err = f"HTTP {resp.status_code} (server sibuk sementara)"
                time.sleep(1.5 * (attempt + 1))
                continue
            return None, f"Gagal menghubungi layanan AI (HTTP {resp.status_code})."
        except requests.RequestException:
            last_err = "Koneksi ke layanan AI gagal sementara."
            time.sleep(1.2)
    return None, last_err
