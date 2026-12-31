# Dokumentasi Penggunaan AI (`docs/ai-usage.md`)

Sesuai instruksi umum PDF technical test, dokumen ini mencatat penggunaan alat AI selama pengerjaan proyek secara transparan.

## 1. Alat AI yang Digunakan
- **Antigravity (Google DeepMind)** — asisten coding, debugging, analisis data, perancangan UI/UX Streamlit, dan penyusunan dokumentasi.
- **Gemini API (Google AI Studio — free tier)** — model bahasa di dalam fitur prototipe chatbot **Garuda AI** pada dashboard (`src/ai_assistant.py`).
- **Image Generator subagent** — membuat ikon emblem Garuda minimalis (`assets/garuda_icon.png`) untuk tombol mengambang Garuda AI.

## 2. Tujuan Penggunaan
- Mempercepat penulisan boilerplate pipeline Python/PostgreSQL sesuai gaya sederhana.
- Membantu mendiagnosis error API UN Comtrade (`400 Bad Request`, `429`), error koneksi PostgreSQL (encoding locale `cp1252`), serta bug Streamlit (`st.chat_input` di dalam `st.popover`, cache modul, dan styling CSS).
- Merancang dan menguji evaluasi chatbot grounded terhadap hasil perhitungan aktual.

## 3. Bagian Pekerjaan yang Dibantu
| Tahap | Bagian yang Dibantu | Bentuk Bantuan |
| --- | --- | --- |
| Tahap 1–2 | `schema.sql`, `src/db.py`, `src/acquire.py` | Penyusunan skema upsert, retry/log, `--retry-failed`, dan pemilihan otomatis 30 HS-4. |
| Tahap 3 | `src/etl.py` | Pembuatan grid 1.800 baris (`NULL` tetap `NULL`), validasi duplikat & negatif. |
| Tahap 4 | `src/analysis.py` | Normalisasi `log1p`/winsorizing, skor komposit, K-Means pendukung, dan 3 skenario uji sensitivitas. |
| Tahap 5 | `app.py`, `.streamlit/config.toml`, `assets/garuda_icon.png` | Perancangan tema *Light Editorial*, navigasi sidebar button, format tooltip & tabel `column_config`, serta ikon Garuda. |
| Tahap 6 | `src/ai_assistant.py`, `src/eval_ai.py` | Prompt grounded + intent router (`needs_trade_data`), memori multi-turn, cache tabel, dan evaluasi 8 pertanyaan uji. |
| Tahap 7 | `tests/test_pipeline.py`, `README.md`, `docs/*` | Penyusunan unit test pytest dan dokumentasi. |

## 4. Verifikasi & Perubahan yang Dilakukan
- **Akuisisi data**: diverifikasi langsung lewat **2 run penuh** (`60/60` request `SUCCESS`, `0` failed, `0` empty). Total `raw_trade` tetap **`55.223`** baris tanpa duplikat setelah run ke-2.
- **ETL**: diverifikasi langsung di PostgreSQL (`trade_clean = 1.800` baris, `85` sel `is_missing = TRUE` dengan `trade_value IS NULL`, `0` diubah menjadi `0`).
- **Analisis & ML**: ditemukan dan diperbaiki bug **label cluster duplikat** (sebelumnya Cluster 0 dan Cluster 1 sama-sama diberi label *"Skala Besar & Tumbuh"*). Skenario B diubah dari Rank #1 (`1516-China`) ke **Rank #6 (`7202-China`)** agar lebih informatif dalam menguji geseran batas Top 5 (`#6 → #1`).
- **Keamanan**: sempat terdeteksi `GEMINI_API_KEY` diletakkan di `.env.example` dan langsung dipindahkan ke `.env`; audit ulang menunjukkan `SECRET_LEAKS: []`.
- **Evaluasi AI Run 1 vs Run 2 vs Final**:
  - **Run 1** ([ai_eval_before_fix.csv](../data/processed/ai_eval_before_fix.csv)): `Q4` terpotong karena `maxOutputTokens=600` terpakai *thinking tokens*, dan `Q7` keliru mengklaim batubara tidak ada di dataset karena daftar 30 HS-4 belum dimasukkan ke konteks.
  - **Run 2**: `Q4` teratasi, namun terjadi `HTTP 503` sementara pada `Q2` & `Q7`, serta `Q8` kurang presisi membedakan *basis awal `< $1M`* vs *total ekspor*.
  - **Run Final** ([ai_eval_results.csv](../data/processed/ai_eval_results.csv)): setelah perbaikan prompt, penambahan daftar 30 HS-4, cache tabel, `requests.Session()`, dan `needs_trade_data()`, hasil evaluasi mencapai **8/8 tepat** dalam `24 detik` tanpa error `503` maupun halusinasi.
- **Bug UI Dashboard**: diperbaiki `TypeError: ask_gemini() got an unexpected keyword argument 'history'` (akibat cache modul di server Streamlit lama) dengan restart penuh server, mengganti `st.chat_input` di dalam popover ke `st.form`, menghapus `overflow: hidden` yang memotong kotak input, serta merapikan tooltip 12 grafik & 6 tabel.
