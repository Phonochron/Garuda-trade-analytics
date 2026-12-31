# Garuda Trade Analytics

Pipeline analitik perdagangan internasional untuk mengidentifikasi minimal 5 kombinasi produk–negara prioritas ekspor Indonesia (**2020–2025**) menggunakan API resmi **UN Comtrade v1**, **PostgreSQL 17**, **pandas**, **scikit-learn**, **Streamlit**, **pytest**, dan asisten AI **Garuda AI** (Gemini API free tier).

## Cakupan Data
- **Reporter**: Indonesia (`360`)
- **Partner**: China (`156`), Jepang (`392`), India (`699`), Amerika Serikat (`842`), Korea Selatan (`410`)
- **Periode**: 2020–2025 (tahunan, **nominal USD**)
- **Arus**: Ekspor (`X`) dan Impor (`M`)
- **Komoditas**: 30 kode HS-4 dengan total ekspor terbesar ke 5 partner yang muncul di seluruh 5 negara partner (dipilih otomatis dari hasil akuisisi seluruh HS-4, bukan daftar manual)
- **Nilai kosong**: dipertahankan sebagai `NULL` / `is_missing = TRUE` (**tidak diubah menjadi `0`**)

## Struktur Proyek
```text
.
├── app.py                     # Dashboard interaktif Streamlit + floating Garuda AI
├── schema.sql                 # Skema 7 tabel PostgreSQL
├── requirements.txt           # Daftar dependensi Python
├── .env.example               # Template kredensial (aman untuk di-commit)
├── assets/garuda_icon.png     # Ikon emblem Garuda untuk floating AI widget
├── data/
│   ├── raw/                   # Daftar 30 HS terpilih (JSON mentah di-ignore)
│   └── processed/             # CSV hasil ETL, skoring, clustering, sensitivitas, eval AI
├── logs/acquisition.log       # Log keberhasilan & kegagalan akuisisi
├── src/
│   ├── db.py                  # Koneksi PostgreSQL & inisialisasi schema
│   ├── acquire.py             # Akuisisi API UN Comtrade + upsert + retry + --retry-failed
│   ├── etl.py                 # Pembersihan, grid 1.800 baris, validasi missing
│   ├── analysis.py            # Skor komposit, K-Means pendukung, uji sensitivitas 3 skenario
│   ├── ai_assistant.py        # Integrasi Gemini API grounded + intent router
│   └── eval_ai.py             # Evaluasi 8 pertanyaan uji AI vs hasil aktual
├── tests/test_pipeline.py     # Unit test pytest
└── docs/
    ├── ai-usage.md            # Dokumentasi penggunaan AI sesuai ketentuan PDF
    └── presentation.md        # Ringkasan materi presentasi wawancara teknis
```

## Cara Menjalankan

### 1. Siapkan Environment & Database
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Isi kredensial di `.env`:
- `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` (PostgreSQL 17 lokal)
- `COMTRADE_API_KEY` (API key gratis dari UN Comtrade+)
- `GEMINI_API_KEY` dan opsional `GEMINI_MODEL=gemini-2.5-flash` (Google AI Studio free tier)

Jangan pernah commit `.env`.

### 2. Akuisisi Data (Idempotent)
```powershell
python -m src.acquire
python -m src.acquire --retry-failed
```
Catatan teknis: endpoint `/public/v1/preview/` membatasi 1 `period` per request (mengirim multi-tahun menghasilkan `400 Bad Request`). Oleh karena itu, skrip memakai endpoint `/data/v1/get/C/A/HS` dengan header `Ocp-Apim-Subscription-Key`, dipecah per partner + tahun + flow (60 request).

### 3. ETL
```powershell
python -m src.etl
```
Menghasilkan tabel `trade_clean` (1.800 baris: 1.715 terisi, 85 `NULL`) dan CSV di `data/processed/`.

### 4. Analisis, K-Means & Uji Sensitivitas
```powershell
python -m src.analysis
```
Menghasilkan tabel `analysis_scores`, `cluster_eval`, `sensitivity_summary`, dan CSV terkait.

### 5. Dashboard Streamlit & Garuda AI
```powershell
streamlit run app.py --server.port 8501
```
Buka `http://localhost:8501`. Fitur AI tersedia lewat tombol bulat **emblem Garuda** di pojok kanan bawah.

### 6. Evaluasi AI & Unit Test
```powershell
python -m src.eval_ai
pytest -v
```

## Ringkasan Hasil Utama
**Top 5 Kombinasi Prioritas Ekspor (2020–2025):**
1. **HS `1516` — China** | Skor `92,46` | `$4,28B` | CAGR `+88,2%` | YoY positif `100%` | `6/6`
2. **HS `8541` — United States** | Skor `92,25` | `$3,27B` | CAGR `+172,8%` | YoY positif `100%` | `6/6`
3. **HS `2603` — China** | Skor `91,15` | `$10,98B` | CAGR `+34,5%` | YoY positif `100%` | `6/6`
4. **HS `7113` — Japan** | Skor `91,02` | `$0,27B` | CAGR `+49,0%` | YoY positif `100%` | `6/6`
5. **HS `8543` — United States** | Skor `87,54` | `$3,74B` | CAGR `+96,1%` | YoY positif `80%` | `6/6`

**Catatan Keterbatasan:**
- Nilai perdagangan bersifat **nominal USD**; basis **2020** (pandemi: `$45,78B`) dan puncak harga komoditas **2022** (`$97,44B`) memengaruhi besaran CAGR.
- Pemilihan 30 HS-4 teratas memiliki **bias skala** (didominasi komoditas besar seperti batubara, fero-aloi, dan sawit) dan tidak mencakup produk *emerging* bernilai kecil.
- **K-Means (`k=3`, silhouette `0,3057`)** hanya berfungsi sebagai segmentasi pendukung; peringkat rekomendasi murni berasal dari skor komposit.
