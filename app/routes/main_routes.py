import pandas as pd
from pathlib import Path
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for, flash

main_bp = Blueprint('main', __name__)

BASE_DIR = Path(__file__).resolve().parent.parent
CLEAN_DATA_PATH = BASE_DIR / "data" / "processed" / "kuliner_clean.csv"


# ── 1. FUNGSI HELPER TEKS AMAN ──
def _safe_text(value, default):
    """
    Membersihkan nilai teks agar aman dari anomali variabel kosong dan memberikan pengembalian default.
    Input: value (Any) - Nilai input asal. default (String) - Kembalian substitusi bila parameter salah/tidak tersedia.
    Output: Nilai teks string yang terverifikasi dan dibersihkan dari spasi putih.
    """
    if pd.isna(value):
        return default
    text = str(value).strip()
    return text if text and text.lower() != "nan" else default


# ── 2. FORMAT KEMBALIAN FRONTEND ──
def _to_frontend_item(row):
    """
    Memetakan fitur atribut setiap baris data kedalam bentuk konstruksi struktur keluaran yang dapat dikenali sistem antarmuka frontend.
    Input: row (Pandas Series) - Baris kalkulasi data hasil olahan engine.
    Output: Dictionary dengan kata kunci yang dapat dibaca lancar pada komunikasi berformat JSON.
    """
    return {
        "name": _safe_text(row.get("nama_tempat"), "-"),
        "category": _safe_text(row.get("jenis_masakan"), "-"),
        "rating": round(float(row.get("rating")), 2) if pd.notna(row.get("rating")) else 0,
        "reviews": int(float(row.get("jumlah_review"))) if pd.notna(row.get("jumlah_review")) else 0,
        "price_range": _safe_text(row.get("rentang_harga"), "---"),
        "address": _safe_text(row.get("alamat"), "Hubungi Toko"),
        "url": _safe_text(row.get("url"), ""),
        "pbf_score": round(float(row.get("skor_pbf", 0)), 3) if pd.notna(row.get("skor_pbf")) else 0.0,
        "cosine_sim": 0.0,
        "final_score": round(float(row.get("skor_pbf", 0)), 3) if pd.notna(row.get("skor_pbf")) else 0.0,
    }


# ── 3. RUTE ANTARMUKA HALAMAN AWAL ──
@main_bp.route('/')
def index():
    """
    Mengirimkan tampilan rute awal menuju beranda pengguna dan merender konten daftar objek kuliner bawaan berdasarkan visibilitas PBF tanpa parameter pencarian khusus.
    Input: Memanggil rute utama / (GET).
    Output: Mengirim objek array rekomendasi dan perenderan HTML pada elemen browser.
    """
    recommendations = []

    if CLEAN_DATA_PATH.exists():
        try:
            df = pd.read_csv(CLEAN_DATA_PATH, encoding="utf-8")

            # Mengurutkan tatanan observasi mengikuti nilai dari skor_pbf / rating metrik utamanya
            sort_col = 'skor_pbf' if 'skor_pbf' in df.columns else 'rating'
            df = df.sort_values(by=sort_col, ascending=False)

            # Membatasi tampilan kepada entitas sebanyak puluhan nilai puncak
            top = df.head(10)

            for _, row in top.iterrows():
                recommendations.append(_to_frontend_item(row))
        except Exception:
            # Menyediakan variabel kerangka daftar kosong kalau sekiranya informasi ekstensi data belum ada atau malfungsi logikanya
            recommendations = []

    return render_template(
        'index.html',
        recommendations=recommendations,
        query_aktif="",
        active_query="",
        corrected_query="",
        is_query_corrected=False,
        is_fallback=False,
    )


# ── 4. RUTE API MODUL REKOMENDASI ──
@main_bp.route('/api/recommend', methods=['GET'])
def recommend():
    """
    Melakukan proses penerimaan respon sinyal pencarian kueri dari situs klien beserta kuantitasnya menuju gerbang Hybrid Recommendation.
    Input: q (String) - Isian kata dasar pada navigasi teks masukan formulir. limit (Int) - Ukuran total kumpulan informasi.
    Output: Pengembalian nilai berantai melalui saluran JSON (berisi sukses status, metadata mode rekomendasi, atribut fallback, hingga parameter muatan utamanya).
    """
    from app.engine import hybrid_engine

    query = request.args.get('q', '').strip()
    limit = request.args.get('limit', 10, type=int)

    try:
        result = hybrid_engine.get_hybrid_recommendations(query=query, limit=limit)
        mode = result.get("mode", "pbf")
        mapped_data = []
        for item in result.get("data", []):
            # Mengisi matriks probabilitas sesuai dengan persentase model komputasi yang sedang memandu hasil
            if mode == "cbf":
                pbf_score = 0.0
                cosine_sim = round(float(item.get("cosine_similarity", 0) or 0), 3)
                final_score = round(float(item.get("skor_cbf_final", 0) or 0), 3)
            else:
                pbf_score = round(float(item.get("skor_pbf", 0) or 0), 3)
                cosine_sim = 0.0
                final_score = pbf_score

            mapped_data.append({
                "name": _safe_text(item.get("name"), "-"),
                "category": _safe_text(item.get("category"), "-"),
                "rating": float(item.get("rating", 0) or 0),
                "reviews": int(float(item.get("reviews", 0) or 0)),
                "price_range": _safe_text(item.get("price_range"), "---"),
                "address": _safe_text(item.get("address"), "Hubungi Toko"),
                "url": _safe_text(item.get("url"), ""),
                "pbf_score": pbf_score,
                "cosine_sim": cosine_sim,
                "final_score": final_score,
            })

        original_query = _safe_text(result.get("original_query", ""), "")
        corrected_query = _safe_text(result.get("corrected_query", ""), "")
        active_query = corrected_query or original_query
        is_query_corrected = bool(
            original_query and corrected_query and original_query.lower() != corrected_query.lower()
        )

        return jsonify({
            "success": True,
            "mode": result.get("mode", "pbf"),
            "is_fallback": result.get("is_fallback", False),
            "original_query": original_query,
            "corrected_query": corrected_query,
            "active_query": active_query,
            "is_query_corrected": is_query_corrected,
            "data": mapped_data,
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "message": f"Recommendation failed: {str(e)}",
            "data": [],
        }), 500


# ── 5. OTENTIKASI SESI AKUN LOGIN ──
@main_bp.route('/login', methods=['POST'])
def login():
    """
    Rute otentikasi login administratif melalui modal pop-up.
    Validasi kredensial dilakukan terhadap data statis untuk keperluan demonstrasi sistem.
    
    Input: Username dan Password via JSON payload.
    Output: Objek JSON yang memuat status keberhasilan login.
    """
    data = request.get_json(silent=True) or {}
    username = data.get('username')
    password = data.get('password')
    
    if username == 'admin' and password == '123':
        session['logged_in'] = True
        return jsonify({"success": True, "message": "Login successful"}), 200
    
    return jsonify({"success": False, "message": "Invalid username or password"}), 401


# ── 6. PENGHAPUSAN LOG JEJAK SESI ──
@main_bp.route('/logout')
def logout():
    """
    Memutuskan pertalian status aksesori otoritas dari lingkup situs browser.
    Input: Sinyal pemanggilan lalu lintas metode GET dari modul interaktif navigasi.
    Output: Melakukan pengusiran dengan menavigasikan URL yang menugaskan halaman asal.
    """
    session.clear()
    return redirect(url_for('main.index'))


# ── 7. LOG EVALUASI OTOMATIS IR PENGGUNA (GRADED RELEVANCE) ──
@main_bp.route('/submit-feedback', methods=['POST'])
def submit_feedback():
    """
    Menerima sinyal JSON muatan feedback penilaian tingkat relevansi (Graded Relevance 0-3).
    Melakukan kalkulasi metrik Information Retrieval standar (Precision) 
    menggunakan metode transformasi biner (Binary Transformation) secara dinamis.
    
    Aturan Transformasi Biner:
    - Skor 2 & 3: Dianggap Relevan (1)
    - Skor 0 & 1: Dianggap Tidak Relevan (0)
    """
    import os
    import csv
    import uuid
    import datetime
    import json

    data = request.get_json(silent=True) or {}
    session_id = data.get('session_id', str(uuid.uuid4()))
    query = data.get('query', '')
    exposure = data.get('exposure', 0)
    feedbacks = data.get('feedbacks', []) # Berisi list of {rank: int, score: int}

    try:
        # Kalkulasi Information Retrieval dengan transformasi biner (Strict Requirement)
        # Sesuai blueprint: Skor 2 dan 3 dikonversi menjadi 1 (Relevan)
        tp = sum(1 for f in feedbacks if int(f.get('score', 0)) >= 2 and int(f.get('rank', 999)) <= exposure)
        fp = exposure - tp
        fn = 0  # Mengacu pada limitasi candidate pool per sesi eksperimen

        precision = tp / exposure if exposure > 0 else 0.0

        # Penyiapan database log evaluasi (evaluasi_log.csv)
        log_file = BASE_DIR / "data" / "evaluasi_log.csv"
        file_exists = log_file.exists()
        headers = ['session_id', 'timestamp', 'query', 'exposure', 'tp', 'fp', 'fn', 'precision', 'selected_items']

        # Format penyimpanan selected_items baru berupa string list of dictionaries JSON terurut
        # Contoh: "[{'rank': 1, 'score': 3}, {'rank': 2, 'score': 0}]"
        serialized_items = json.dumps(feedbacks)

        with open(log_file, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            if not file_exists:
                writer.writeheader()
            writer.writerow({
                'session_id': session_id,
                'timestamp': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'query': query,
                'exposure': exposure,
                'tp': tp,
                'fp': fp,
                'fn': fn,
                'precision': round(precision, 4),
                'selected_items': serialized_items
            })

        return jsonify({"success": True, "message": "Log evaluasi graded berhasil disimpan."}), 200
    except Exception as e:
        return jsonify({"success": False, "message": f"Server Error: {str(e)}"}), 500
