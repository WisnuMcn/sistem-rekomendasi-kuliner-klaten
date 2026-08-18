"""
# ── 1. MODUL HYBRID RECOMMENDATION ENGINE ──
Logika Switching Hybrid Recommendation
--------------------------------------
- Jika query kosong -> Menggunakan Popularity-Based Filtering (PBF).
- Jika query tidak kosong -> Menggunakan Content-Based Filtering (CBF).
"""

from app.engine.cbf_model import get_content_recommendations
from app.engine.pbf_model import get_top_popular


# ── 2. LOGIKA SWITCHING HYBRID ──
def get_hybrid_recommendations(query=None, limit=10):
    """
    Fungsi untuk menjalankan logika Switching Hybrid Recommendation.
    Input: query (String|None) - Kata kunci pencarian dari pengguna. limit (Int) - Batas maksimal jumlah hasil.
    Output: Dictionary berisikan hasil rekomendasi ('mode', 'data', dan 'is_fallback').
    """
    # Mengecek apakah query pencarian masuk bernilai kosong
    if not query or not str(query).strip():
        results = get_top_popular(limit)
        return {"mode": "pbf", "data": results, "is_fallback": False, "original_query": query, "corrected_query": query}

    # Menjalankan fungsi CBF jika pengguna memberikan query yang valid
    results, is_fallback, original_query, corrected_query = get_content_recommendations(query=query, limit=limit)
    return {"mode": "cbf", "data": results, "is_fallback": is_fallback, "original_query": original_query, "corrected_query": corrected_query}

