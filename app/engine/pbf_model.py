import pandas as pd
import numpy as np
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_DATA_PATH = BASE_DIR / "data" / "processed" / "kuliner_clean.csv"

# ── 1. INISIALISASI CACHE MODEL PBF ──
_pbf_df = None


# ── 2. PELATIHAN MODEL PBF ──
def train_pbf(alpha=0.6, min_review_threshold=5):
    """
    Melatih model Popularity-Based Filtering (PBF) dari dataset hasil preprocessing.
    Input: alpha (Float) - Bobot komponen rating. min_review_threshold (Int) - Batas minimum ulasan.
    Output: Dictionary berisi statistik pemrosesan dari model tersebut.
    """
    global _pbf_df

    df = pd.read_csv(CLEAN_DATA_PATH, encoding="utf-8")

    # Memastikan kolom hasil normalisasi tersedia untuk diolah
    for col in ['rating_norm', 'jumlah_review_norm']:
        if col not in df.columns:
            raise ValueError(f"Column '{col}' not found in cleaned data. Run preprocessing first.")

    # Memastikan tipe data berupa numerik agar stabil saat perhitungan
    df['rating_norm'] = pd.to_numeric(df['rating_norm'], errors='coerce').fillna(0.0)
    df['jumlah_review_norm'] = pd.to_numeric(df['jumlah_review_norm'], errors='coerce').fillna(0.0)
    if 'jumlah_review' in df.columns:
        df['jumlah_review'] = pd.to_numeric(df['jumlah_review'], errors='coerce').fillna(0.0)
    else:
        df['jumlah_review'] = 0.0

    # Mengurangi bobot skor pada tempat yang memiliki jumlah ulasan sangat sedikit agar adil
    df['jumlah_review_norm'] = np.where(
        df['jumlah_review'] < float(min_review_threshold),
        0.0,
        df['jumlah_review_norm']
    )

    df['skor_pbf'] = (
        (0.6 * df['rating_norm']) +
        (0.4 * df['jumlah_review_norm'])
    )

    df = df.sort_values(by='skor_pbf', ascending=False).reset_index(drop=True)

    # Menyimpan hasil skor yang terhitung kembali ke dataset csv utama
    df.to_csv(CLEAN_DATA_PATH, index=False, encoding='utf-8')

    _pbf_df = df

    return {
        "total_items": len(df),
        "alpha": 0.6,
        "min_review_threshold": int(min_review_threshold),
        "top_score": float(df['skor_pbf'].iloc[0]) if len(df) > 0 else 0,
        "top_restaurant": df['nama_tempat'].iloc[0] if len(df) > 0 else "N/A",
    }


# ── 3. PENGAMBILAN DATA REKOMENDASI POPULER ──
def get_top_popular(limit=10):
    """
    Mengambil daftar rekomendasi objek populer yang terpilih.
    Input: limit (Int) - Batas maksimal jumlah rekomendasi yang diminta.
    Output: List of dictionaries berisi detail setiap rekomendasi.
    """
    global _pbf_df

    if _pbf_df is None:
        # Melatih dan membangun fitur secara otomatis jika belum di-cache
        if not CLEAN_DATA_PATH.exists():
            return []
        train_pbf()

    if _pbf_df is None or _pbf_df.empty:
        return []

    top = _pbf_df.head(limit)

    results = []
    for _, row in top.iterrows():
        cat_val = row.get("jenis_masakan", "Kuliner")
        if pd.isna(cat_val) or str(cat_val).strip() in ["", "nan"]:
            cat_val = "Kuliner"

        results.append({
            "name": row.get("nama_tempat", ""),
            "category": cat_val,
            "address": row.get("alamat", "Hubungi Toko"),
            "url": row.get("url", "") if pd.notna(row.get("url")) else "",
            "rating": round(float(row["rating"]), 2) if pd.notna(row.get("rating")) else 0,
            "reviews": int(row["jumlah_review"]) if pd.notna(row.get("jumlah_review")) else 0,
            "price_range": row.get("rentang_harga", "---"),
            "rating_norm": round(float(row.get("rating_norm", 0)), 4),
            "jumlah_review_norm": round(float(row.get("jumlah_review_norm", 0)), 4),
            "skor_pbf": round(float(row.get("skor_pbf", 0)), 4),
        })

    return results
