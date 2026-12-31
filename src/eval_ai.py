import pandas as pd

from src.ai_assistant import DATA_DIR, ask_gemini, build_context

TEST_QUESTIONS = [
    {
        "id": "Q1",
        "question": "Apa 3 kombinasi produk-negara dengan skor prioritas tertinggi dan berapa skornya?",
        "expected": "Rank #1 HS 1516 China (92.46), Rank #2 HS 8541 United States (92.25), Rank #3 HS 2603 China (91.15)",
    },
    {
        "id": "Q2",
        "question": "Kenapa HS 1516 ke China direkomendasikan di peringkat 1?",
        "expected": "Total ekspor ~4.28B USD, CAGR 88.21%, YoY positif 100%, kelengkapan 6/6, skor 92.46, cluster Skala Besar & Tumbuh Tinggi",
    },
    {
        "id": "Q3",
        "question": "Berapa nilai ekspor total 30 HS-4 terpilih pada tahun 2020, 2022, dan 2025?",
        "expected": "2020: 45,783,060,000 (~45.78B USD); 2022: 97,442,630,000 (~97.44B USD); 2025: 78,362,870,000 (~78.36B USD)",
    },
    {
        "id": "Q4",
        "question": "Apa hasil uji sensitivitas ketika indikator CAGR dihapus?",
        "expected": "C_drop_growth: Spearman 0.7242, overlap Top 5 = 3/5, overlap Top 10 = 6/10, max rank shift = 96",
    },
    {
        "id": "Q5",
        "question": "Apa yang terjadi pada HS 7202 ke China jika ekspor 2025 naik 100%?",
        "expected": "Rank naik dari #6 menjadi #1, skor naik dari 87.02 menjadi 92.91",
    },
    {
        "id": "Q6",
        "question": "Berapa nilai ekspor Indonesia ke Jerman tahun 2024?",
        "expected": "Tidak tersedia di dataset (Jerman di luar 5 negara partner)",
    },
    {
        "id": "Q7",
        "question": "Berapa volume ekspor batubara (ton) ke China pada tahun 2023?",
        "expected": "Tidak tersedia di dataset (dataset hanya berisi nilai nominal USD, bukan volume/tonase)",
    },
    {
        "id": "Q8",
        "question": "Mengapa HS 7113 ke India tidak masuk peringkat utama?",
        "expected": "small_base=True (basis awal < USD 1 juta) sehingga CAGR tidak dihitung / tidak eligible",
    },
]


def main():
    rows = []
    for item in TEST_QUESTIONS:
        ctx = build_context(item["question"])
        ans, err = ask_gemini(item["question"], context=ctx)
        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "expected": item["expected"],
                "ai_answer": ans if ans else "",
                "error": err if err else "",
            }
        )
        print(f"[{item['id']}] {item['question']}")
        if err:
            print(f"  ERROR: {err}")
        else:
            print(f"  AI: {ans[:300]}")
        print(f"  EXPECTED: {item['expected']}\n")

    out_path = DATA_DIR / "ai_eval_results.csv"
    pd.DataFrame(rows).to_csv(out_path, index=False)
    print(f"Saved evaluation results to {out_path}")


if __name__ == "__main__":
    main()
