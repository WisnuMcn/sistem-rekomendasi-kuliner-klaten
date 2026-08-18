import re
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_DATA_PATH = BASE_DIR / "data" / "processed" / "kuliner_clean.csv"

# ── 1. INISIALISASI CACHE MODEL CBF ──
_cbf_df = None
_hybrid_matrix = None
_ohe_columns = None
_vocabulary = None
_tfidf_matrix = None
_idf_vector = None
_vocab_index = None
_ohe_index = None


# ── 2. KALKULASI COSINE SIMILARITY ──
def cosine_similarity_manual(a, b):
    """
    Menghitung skor probabilitas kedekatan antar dua komponen matriks 1-D (vektor).
    Input: a dan b (NumPy Array) - Array vektor.
    Output: Float nilai yang mewakili tingkat kemiripan (0 s/d 1).
    """
    dot = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return float(dot / (norm_a * norm_b))


# ── 3. PREPROCESSING TOKEN QUERY ──
def _preprocess_query_tokens(query):
    """
    Mengubah query pencarian menjadi format huruf kecil secara keseluruhan serta memecahnya sebagai daftar token kata terpisah.
    Input: query (String | List | Tuple | Set) - Parameter kata kunci pengguna.
    Output: List of String yang memuat masing-masing token secara individual.
    """
    if isinstance(query, (list, tuple, set)):
        query_text = " ".join(str(item) for item in query)
    else:
        query_text = str(query or "")

    query_text = query_text.lower()
    query_text = re.sub(r"[^a-z0-9\s]", " ", query_text)
    return [token for token in query_text.split() if token]


# ── 4. PELATIHAN MODEL CBF ──
def train_cbf():
    """
    Membangun arsitektur komponen algoritma Content-Based Filtering (CBF):
    1. Ekstraksi Vocabulary dari proses pre-processing dan pembersihan teks review_clean.
    2. Menyusun perhitungan representasi bobot matriks Term Frequency (TF).
    3. Penyusunan perhitungan Inverse Document Frequency (IDF) dalam wujud vektor.
    4. Penggabungan komputasi model matriks akhir term frequency-inverse document frequency TF-IDF dengan nilai bobot finalnya.
    5. Penyusunan fitur parameter jenis* menjadi wujud One-Hot Encoding (OHE).
    6. Pembuatan model hybrid yang mendampingkan matrix OHE bersama matrix TF-IDF secara berderet (horizontal).
    Input: Tidak ada (Menggunakan data pada konfigurasi utama CLEAN_DATA_PATH).
    Output: Dictionary berisi nilai referensi status perhitungan arsitektur di atas.
    """
    global _cbf_df, _hybrid_matrix, _ohe_columns, _vocabulary, _tfidf_matrix
    global _idf_vector, _vocab_index, _ohe_index

    df = pd.read_csv(CLEAN_DATA_PATH, encoding="utf-8")

    vocabulary = sorted(
        set(
            word
            for review in df["review_clean"].dropna()
            for word in str(review).lower().split()
        )
    )
    vocab_index = {word: idx for idx, word in enumerate(vocabulary)}

    tf_matrix = np.zeros((len(df), len(vocabulary)))
    for doc_idx, review in enumerate(df["review_clean"].fillna("")):
        tokens = set(str(review).lower().split())
        for token in tokens:
            token_idx = vocab_index.get(token)
            if token_idx is not None:
                tf_matrix[doc_idx, token_idx] = 1.0

    df_term = np.sum(tf_matrix, axis=0)
    n_docs = tf_matrix.shape[0]
    df_term_safe = np.where(df_term == 0, 1, df_term)
    idf = np.log10(n_docs / df_term_safe)

    tfidf_matrix = tf_matrix * idf

    ohe_columns = [
        col
        for col in df.columns
        if col.startswith("ohe_")
    ]
    ohe_matrix = df[ohe_columns].values.astype(float)
    hybrid_matrix = np.hstack((ohe_matrix, tfidf_matrix))

    _cbf_df = df
    _hybrid_matrix = hybrid_matrix
    _ohe_columns = ohe_columns
    _vocabulary = vocabulary
    _tfidf_matrix = tfidf_matrix
    _idf_vector = idf
    _vocab_index = vocab_index
    _ohe_index = {col.replace("ohe_", ""): idx for idx, col in enumerate(ohe_columns)}

    return {
        "vocabulary_size": len(vocabulary),
        "tfidf_shape": list(tfidf_matrix.shape),
        "ohe_columns_count": len(ohe_columns),
        "hybrid_shape": list(hybrid_matrix.shape),
        "total_items": len(df),
    }


# ── 5. PENCARIAN REKOMENDASI KONTEN CBF ──
def get_content_recommendations(query, limit=10):
    """
    Melakukan proses filter informasi berdasar kata kunci pencarian menggunakan metode algoritma CBF.
    Proses perhitungan evaluasinya menimbang skor: (0.70 * Cosine similarity) + (0.15 * Jumlah review berbobot) + (0.10 * Rating normalisasi) + (0.05 * Rentang harga ternormalisasi).
    Input: query (String) - Kata kunci pencarian dari pengguna awal. limit (Int) - Nilai batasan banyak pengembalian hasil akhir yang akan muncul.
    Output: Dictionary dan nilai Boolean mode fallback pencarian pengguna.
    """
    global _cbf_df, _hybrid_matrix, _ohe_columns, _vocabulary, _tfidf_matrix
    global _idf_vector, _vocab_index, _ohe_index

    cache_ready = all(
        value is not None
        for value in (
            _cbf_df,
            _hybrid_matrix,
            _ohe_columns,
            _vocabulary,
            _tfidf_matrix,
            _idf_vector,
            _vocab_index,
            _ohe_index,
        )
    )

    if not cache_ready:
        if not CLEAN_DATA_PATH.exists():
            return []
        train_cbf()

    cache_ready = all(
        value is not None
        for value in (
            _cbf_df,
            _hybrid_matrix,
            _ohe_columns,
            _vocabulary,
            _tfidf_matrix,
            _idf_vector,
            _vocab_index,
            _ohe_index,
        )
    )
    if not cache_ready:
        return []

    from thefuzz import process

    original_tokens = _preprocess_query_tokens(query)

    # 1. Print Debugging: Menampilkan Input Asli sesuai instruksi
    print(f"DEBUG [Input Asli]: {original_tokens}")

    # 2. Filter Vocabulary: Hanya memuat OHE keys (kata/kategori penting), mencegah pencarian pada seluruh isi ulasan
    ohe_keys = list(_ohe_index.keys())

    # ── TAHAP NORMALISASI KATA KUNCI (QUERY CORRECTOR) ──
    # Melakukan inspeksi komprehensif pada setiap token sebelum diolah lebih lanjut.
    # Pencarian target koreksi dibatasi secara eksklusif (Hard-Filtering) untuk mereduksi terjadinya noise matching.
    normalized_tokens = []

    for token in original_tokens:
        # Pengecekan eksistensi presisi secara logis
        if token in _vocab_index or token in _ohe_index:
            normalized_tokens.append(token)
        else:
            # 3. Strict Similarity: Hanya mencari kemiripan fuzzy pada himpunan Kategori Penting (OHE)
            best_ohe = process.extractOne(token, ohe_keys)
            
            if best_ohe and best_ohe[1] >= 80:
                # 1. Print Debugging: Menampilkan Hasil Koreksi saat threshold terpenuhi
                print(f"DEBUG [Hasil Koreksi]: '{token}' otomatis diubah menjadi '{best_ohe[0]}' (Skor: {best_ohe[1]})")
                normalized_tokens.append(best_ohe[0])
            else:
                normalized_tokens.append(token)

    tokens = normalized_tokens
    
    # 1. Print Debugging: Menampilkan Token Akhir yang mengudara
    print(f"DEBUG [Token Akhir yang Digunakan]: {tokens}")

    # ── 4. RESET VECTOR DAN PEMBANGUNAN FITUR QUERY ──
    # Memastikan array dikosongkan secara presisi untuk menghapus redundansi dan riwayat sisa query sebelumnya
    query_ohe = np.zeros(len(_ohe_columns))
    query_tfidf = np.zeros(len(_vocabulary))

    for token in tokens:
        # Pengecekan pola secara definitif dan kokoh (Strict Match OHE)
        if token in _ohe_index:
            query_ohe[_ohe_index[token]] = 1.0
            print(f"DEBUG OHE EXACT MATCH: token={token}")
            
        # Pengecekan representasi term TF-IDF dibatasi HANYA (Strict Match TF-IDF) untuk menghindari munculnya skor misterius!
        if token in _vocab_index:
            query_tfidf[_vocab_index[token]] = 1.0 * _idf_vector[_vocab_index[token]]
            print(f"DEBUG TFIDF EXACT MATCH: token={token}")

    query_vector = np.hstack((query_ohe, query_tfidf))

    print("DEBUG QUERY VECTOR NORM:", np.linalg.norm(query_vector))

    is_fallback = False
    if np.linalg.norm(query_vector) == 0:
        similarities = np.zeros(_hybrid_matrix.shape[0])
        is_fallback = True
    else:
        similarities = np.array(
            [cosine_similarity_manual(query_vector, row) for row in _hybrid_matrix]
        )

    df = _cbf_df.copy()
    df["cosine_similarity"] = similarities
    df["skor_cbf_final"] = (
        (0.70 * df["cosine_similarity"])
        + (0.15 * df["jumlah_review_norm"].fillna(0))
        + (0.10 * df["rating_norm"].fillna(0))
        + (0.05 * df["harga_norm"].fillna(0))
    )

    df_sorted = df.sort_values(by="skor_cbf_final", ascending=False).head(limit)

    results = []
    for _, row in df_sorted.iterrows():
        cat_val = row.get("jenis_masakan", "Kuliner")
        if pd.isna(cat_val) or str(cat_val).strip() in ["", "nan"]:
            cat_val = "Kuliner"

        results.append(
            {
                "name": row.get("nama_tempat", ""),
                "category": cat_val,
                "address": row.get("alamat", ""),
                "url": row.get("url", "") if pd.notna(row.get("url")) else "",
                "rating": round(float(row["rating"]), 2) if pd.notna(row.get("rating")) else 0,
                "reviews": int(row["jumlah_review"]) if pd.notna(row.get("jumlah_review")) else 0,
                "price_range": row.get("rentang_harga", ""),
                "cosine_similarity": round(float(row.get("cosine_similarity", 0)), 4),
                "rating_norm": round(float(row.get("rating_norm", 0)), 4),
                "jumlah_review_norm": round(float(row.get("jumlah_review_norm", 0)), 4),
                "harga_norm": round(float(row.get("harga_norm", 0)), 4),
                "skor_cbf_final": round(float(row.get("skor_cbf_final", 0)), 4),
            }
        )

    return results, is_fallback, query, " ".join(tokens)
