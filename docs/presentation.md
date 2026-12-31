# Materi Presentasi Wawancara Teknis — Garuda Trade Analytics

## Slide 1 — Judul & Masalah
- **Judul**: Prioritas Pengembangan Ekspor Indonesia ke 5 Negara Mitra Utama (2020–2025)
- **Masalah**: Data perdagangan berasal dari API dengan kelengkapan dan skala berbeda; pengolahan manual rawan salah dan bias terhadap komoditas bernilai besar atau lonjakan 1 tahun.
- **Solusi**: Pipeline end-to-end **reproducible** dari akuisisi API UN Comtrade → PostgreSQL → ETL → analisis & uji sensitivitas → dashboard Streamlit + asisten AI grounded.

## Slide 2 — Arsitektur & Rekayasa Data
- **Sumber**: UN Comtrade API v1 (`/data/v1/get/C/A/HS`), tanpa download file manual.
- **Temuan teknis**: Endpoint `/public/v1/preview/` membatasi maksimal 1 `period` per request (`400 Bad Request` bila multi-tahun). Solusi: pecah per **partner × tahun × flow** (`60` request) dengan retry & `--retry-failed`.
- **Idempotency**: Unique key `(reporter, partner, hs_code, year, trade_flow, source)`.
  - Run 1: `60/60` sukses, `55.223` baris HS-4.
  - Run 2: `60/60` sukses, total tetap **`55.223` baris** (`0` duplikat).
- **Missing data**: `85` dari `1.800` kombinasi (`4,72%`) pada 30 HS-4 terpilih tidak muncul di API → disimpan sebagai `NULL` + `is_missing = TRUE` (**bukan `0`**).

## Slide 3 — Pemilihan 30 HS-4 & Bias
- **Aturan**: Ambil seluruh HS-4 (`1.226` kode unik), filter yang hadir di **ke-5 partner** pada 2020–2025, pilih **30 terbesar** berdasarkan total ekspor USD.
- **Bias yang disadari**:
  1. Bias skala (didominasi energi/logam/sawit seperti `2701`, `7202`, `1511`).
  2. Bias pasar dominan (China & AS memengaruhi total gabungan).
  3. Nilai nominal belum dideflasi (dipengaruhi basis pandemi 2020 & lonjakan harga 2021–2022).
  4. Belum ada harmonisasi HS 2017 ↔ HS 2022.

## Slide 4 — Tren Makro & Efek Basis 2020
Total ekspor nominal 30 HS-4 terpilih:
- **2020**: `$45,78B` *(basis rendah pandemi)*
- **2021**: `$72,12B` (**+57,5%** YoY)
- **2022**: `$97,44B` (**+35,1%** YoY — *puncak harga komoditas*)
- **2023**: `$83,72B` (−14,1% YoY)
- **2024**: `$80,44B` (−3,9% YoY)
- **2025**: `$78,36B` (−2,6% YoY)

## Slide 5 — Indikator, Bobot & Penanganan Outlier
Dari `150` pasangan ekspor: **`134` eligible**, **`16` tidak eligible** (`10` berbasis awal `< $1M`).
- **Nilai Ekspor (`0,35`)**: `log1p(total_export_usd)` + Min-Max.
- **Pertumbuhan (`0,30`)**: CAGR (hanya jika basis awal `≥ $1M`), *winsorized* P5–P95 + Min-Max.
- **Konsistensi (`0,20`)**: `0,6 × proporsi YoY positif + 0,4 × (1 / (1 + std YoY clipped))` + Min-Max.
- **Kelengkapan (`0,15`)**: `tahun terisi / jumlah tahun`.

## Slide 6 — Top 5 Rekomendasi Prioritas
| Rank | HS-4 | Partner | Total Ekspor | CAGR | YoY Positif | Kelengkapan | Skor |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | `1516` | China | `$4,28B` | `+88,2%` | `100%` | `6/6` | **92,46** |
| 2 | `8541` | United States | `$3,27B` | `+172,8%` | `100%` | `6/6` | **92,25** |
| 3 | `2603` | China | `$10,98B` | `+34,5%` | `100%` | `6/6` | **91,15** |
| 4 | `7113` | Japan | `$0,27B` | `+49,0%` | `100%` | `6/6` | **91,02** |
| 5 | `8543` | United States | `$3,74B` | `+96,1%` | `80%` | `6/6` | **87,54** |

## Slide 7 — Machine Learning (K-Means Pendukung)
- **Alasan**: cocok untuk deret waktu tahunan pendek (6 titik), sebagai segmentasi deskriptif (**bukan** penentu ranking).
- **Preprocessing**: `StandardScaler` pada 4 fitur (`log_export`, `cagr_winsor`, `consistency_raw`, `completeness_ratio`).
- **Evaluasi (`k=2..6`)**: terbaik **`k=3`**, **silhouette `0,3057`**.
- **Profil**: C0 *Skala Besar & Tumbuh Tinggi* (`65`), C1 *Skala Besar & Melambat* (`67`), C2 *Data Kurang Lengkap* (`2`).
- **Keterbatasan**: silhouette lemah–sedang (irisan antar cluster), sensitif terhadap skala/outlier.

## Slide 8 — Uji Sensitivitas (3 Skenario)
| Skenario | Spearman ρ | Overlap Top 5 | Overlap Top 10 | Geser Maks |
| --- | ---: | ---: | ---: | ---: |
| A. Hapus 2025 (`2020–2024`) | `0,7658` | `4/5` | `6/10` | `99` |
| B. `7202-China` 2025 `+100%` | `0,9999` | `4/5` | `10/10` | `5` (`#6 → #1`) |
| C. Hapus CAGR | `0,7242` | `3/5` | `6/10` | `96` |

- **Tingkat kepercayaan**: tinggi untuk inti Top 4 (`1516-China`, `8541-US`, `2603-China`, `7113-Japan`), sensitif terhadap bobot pertumbuhan dan lonjakan 1 tahun di batas Top 5–6.

## Slide 9 — Dashboard & Garuda AI
- **Dashboard Streamlit (*Light Editorial*)**: 5 menu (Ringkasan, Tren Produk, Analisis Potensi, Clustering ML, Rekomendasi & Uji Sensitivitas) + filter global + unduh CSV.
- **Garuda AI (Gemini API)**: widget mengambang berikon emblem Garuda, *smart intent routing* (`needs_trade_data`), memori multi-turn, kartu rujukan data terstruktur, dan menolak tegas data di luar dataset.
- **Evaluasi AI**: **8/8 tepat** pada run final (`24 detik`), setelah perbaikan `maxOutputTokens` dan daftar 30 HS-4 dari temuan error Run 1.

## Slide 10 — Langkah Lanjutan yang Disarankan
- Tambahkan data **volume/net weight** untuk memisahkan efek harga vs volume.
- Gunakan deflator / harga riil agar perbandingan lintas 2020–2025 bebas distorsi inflasi.
- Tambah harmonisasi kode HS 2017 ↔ HS 2022 dan analisis negara *emerging* di luar 5 mitra utama.
