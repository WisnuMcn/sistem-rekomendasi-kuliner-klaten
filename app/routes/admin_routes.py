from flask import Blueprint, render_template, jsonify, request, session, redirect, url_for, flash
from app.utils.auth import admin_required
import traceback
import numpy as np
import os
import csv
import re
import io
import pandas as pd
from werkzeug.utils import secure_filename

admin_bp = Blueprint('admin', __name__)

# ── 1. SKEMA KOLOM WAJIB ──
REQUIRED_COLUMNS = [
    'url', 'nama_tempat', 'rating', 'jumlah_review', 'rentang_harga',
    'jenis_masakan', 'ikon', 'alamat', 'status', 'jam_operasional',
    'url_gambar', 'review', 'jenis_kuliner'
]

# (Middleware require_login telah digantikan oleh decorator @admin_required demi kepatuhan modularitas)

@admin_bp.route('/')
@admin_required
def dashboard():
    """
    Mengarahkan rute antarmuka pengguna ke halaman Dashboard Admin.
    Input: Tidak ada.
    Output: Rendering template HTML ke panel utama Dashboard Admin.
    """
    # Merender dan menampilkan template HTML Dashboard Admin
    return render_template('admin.html')

@admin_bp.route('/upload', methods=['POST'])
@admin_required
def upload_dataset():
    """
    Menangani proses unggahan dataset CSV untuk divalidasi struktur dan anomali nilai sebelum menormalisasikan isinya.
    Input: File obyek berekstensi .csv hasil unggahan admin.
    Output: Informasi JSON yang memuat notifikasi, status validasi, hingga log baris bermasalah jika ada.
    """
    if 'file' not in request.files:
        return jsonify({"success": False, "message": "No file part in the request."}), 400

    file = request.files['file']

    if file.filename == '':
        return jsonify({"success": False, "message": "No file selected."}), 400

    # Melakukan validasi pengamanan tipe ekstensi .csv
    filename = secure_filename(file.filename)
    if not filename.lower().endswith('.csv'):
        return jsonify({"success": False, "message": "Invalid file type. Only .csv files are accepted."}), 400

    try:
        # ── 2. PROSES SMART INGESTION ──
        # Membaca data sementara di memori serta mendeteksi delimiter berformat tersembunyi (termasuk BOM karakter Excel)
        raw_bytes = file.read()
        buffer = io.BytesIO(raw_bytes)

        df = pd.read_csv(
            buffer,
            sep=None,           # auto-detect delimiter (, or ;)
            engine='python',
            encoding='utf-8-sig' # handle Excel BOM character
        )

        # Menghapus pola whitespace tersembunyi berlebih dari struktur nama header pada kolom
        df.columns = df.columns.str.strip()

        # ── 3. VALIDASI KETAT STRUKTUR DATA (LAPIS A) ──
        actual_cols = list(df.columns)

        if len(actual_cols) != 13 or actual_cols != REQUIRED_COLUMNS:
            return jsonify({
                "success": False,
                "error_type": "structure",
                "message": "Gagal: Struktur Kolom Tidak Valid! Pastikan mapping A-M sesuai panduan.",
                "expected": REQUIRED_COLUMNS,
                "received": actual_cols
            }), 422

        # ── 4. PEMERIKSAAN INTEGRITAS RANGE COLLAPSE (LAPIS B) ──
        corrupt_rows = []
        range_collapse_pattern = re.compile(r'\d{4,}')  # Deteksi lebih dari tiga angka mendempet berturut-turut

        for idx, val in df['rentang_harga'].items():
            if pd.isna(val):
                continue
            cell = str(val)
            # Mengabaikan evaluasi sel apabila sel di dalamnya tidak memuat satupun karakter angka
            if not re.search(r'\d', cell):
                continue
            # Menghapus simbol mata uang dan pemisah angka saat mengevaluasi masalah konversi
            cleaned = cell.replace('$', '').replace('Rp', '').replace('rp', '').strip()
            # Mengabaikan peringatan anomali saat sel ternyata terbaca memuat separator rentang yang lumrah
            if '–' in cleaned or '-' in cleaned:
                continue
            # Memeriksa probabilitas 4 angka desimal berdempetan untuk mengonfirmasi kerusakan format Range Collapse
            if range_collapse_pattern.search(cleaned):
                corrupt_rows.append(idx + 2)  # Pemberian tambahan indikator +2 sejalan dengan pengondisian header dan indeks baris awal yang bernilai 1

        if corrupt_rows:
            row_list = ', '.join(str(r) for r in corrupt_rows[:20])
            suffix = f' ... dan {len(corrupt_rows) - 20} baris lainnya' if len(corrupt_rows) > 20 else ''
            return jsonify({
                "success": False,
                "error_type": "integrity",
                "message": f"Gagal: Terdeteksi Range Collapse pada baris [{row_list}{suffix}]. Gunakan Prosedur Force Text di Excel!",
                "corrupt_rows": corrupt_rows
            }), 422

        # ── 5. NORMALISASI OUTPUT CSV FINAL ──
        save_path = os.path.join('app', 'data', 'raw', 'DatasetCoba.csv')
        os.makedirs(os.path.dirname(save_path), exist_ok=True)

        df.to_csv(
            save_path,
            index=False,
            sep=',',
            quoting=csv.QUOTE_ALL,
            encoding='utf-8-sig'
        )

        return jsonify({
            "success": True,
            "message": f"Dataset berhasil divalidasi & disimpan ({len(df)} baris). Ready for preprocessing.",
            "rows": len(df),
            "columns": list(df.columns)
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "message": f"Upload failed: {str(e)}"}), 500


@admin_bp.route('/data', methods=['GET'])
@admin_required
def get_data():
    """
    Rute fungsi API yang melayani sistem antarmuka tabel admin dengan mengembalikan rincian perulangan tabel.
    Input: limit (Int) limit jumlah per halaman. page (Int) halaman aktif saat ini.
    Output: Informasi pagination objek JSON untuk perenderan antarmuka tabel.
    """
    try:
        import pandas as pd
        from app.engine.data_loader import OUTPUT_PATH

        if not OUTPUT_PATH.exists():
            return jsonify({
                "success": False,
                "message": "Dataset not found. Please run preprocessing first.",
                "data": [],
                "total": 0,
                "page": 1,
                "per_page": 10
            }), 404

        page = request.args.get('page', 1, type=int)
        limit = request.args.get('limit', 10, type=int)

        # Mengirim respon membaca hasil proses penyimpanan data bersih pada file CSV utama
        df = pd.read_csv(OUTPUT_PATH)

        # Mengganti karakter NaN / Inf bawaan algoritme agar tidak menyalahi aturan sistem JSON
        df = df.replace({np.nan: None, np.inf: None, -np.inf: None})

        total_records = len(df)
        
        # Logika sistem paginasi data per bagian halamannya
        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        
        paginated_df = df.iloc[start_idx:end_idx]
        data = paginated_df.to_dict(orient='records')

        return jsonify({
            "success": True,
            "data": data,
            "total": total_records,
            "page": page,
            "per_page": limit
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            "success": False,
            "message": f"Failed to fetch data: {str(e)}",
            "data": [],
            "total": 0,
            "page": 1,
            "per_page": 10
        }), 500


@admin_bp.route('/preprocess', methods=['POST'])
@admin_required
def preprocess():
    """
    Rute kontrol dari tombol panel admin yang memicu operasional algoritma Pipeline Preprocessing secara keseluruhan.
    Input: Sinyal permintaan POST dari UI (tanpa payload parameter khusus).
    Output: Objek JSON beserta data pengembalian rekam jejak statistik komputasinya.
    """
    try:
        from app.engine.data_loader import load_and_preprocess

        df, stats = load_and_preprocess()

        return jsonify({
            "success": True,
            "message": "Preprocessing completed successfully",
            "stats": {
                "total_raw": stats.get('total_raw'),
                "after_drop_empty_review": stats.get('after_drop_empty_review'),
                "after_dedup": stats.get('after_dedup'),
                "after_text_preprocessing": stats.get('after_text_preprocessing'),
                "unique_cuisine_tokens": stats.get('unique_cuisine_tokens'),
                "final_rows": stats.get('final_rows'),
                "final_columns": stats.get('final_columns'),
                "output_path": stats.get('output_path'),
            }
        })

    except FileNotFoundError as e:
        return jsonify({
            "success": False,
            "message": f"Dataset file not found. Please upload the dataset first. ({e})"
        }), 404

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            "success": False,
            "message": f"Preprocessing failed: {str(e)}"
        }), 500


@admin_bp.route('/train_pbf', methods=['POST'])
@admin_required
def train_pbf_route():
    """
    Mengontrol fungsi untuk memerintahkan inisialisasi / melatih ulang komputasi skor model model PBF (Popularity-Based Filtering).
    Input: Payload parameter alpha atau ambang ulasan minimum berupa permintaan POST dari Antarmuka Web.
    Output: Objek log rincian indikator komputasinya berformat JSON.
    """
    try:
        from app.engine.pbf_model import train_pbf

        payload = request.get_json(silent=True) or {}
        min_review_threshold = payload.get('min_review_threshold', 5)
        stats = train_pbf(min_review_threshold=min_review_threshold)

        return jsonify({
            "success": True,
            "message": "PBF Model updated successfully",
            "stats": stats,
        })

    except FileNotFoundError as e:
        return jsonify({
            "success": False,
            "message": f"Cleaned data not found. Run preprocessing first. ({e})"
        }), 404

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            "success": False,
            "message": f"PBF training failed: {str(e)}"
        }), 500


@admin_bp.route('/train_cbf', methods=['POST'])
@admin_required
def train_cbf_route():
    """
    Memicu rutinitas dari kalkulasi pelatihan model algoritma sistem rekomendasi hibrida TF-IDF OHE dalam lingkup model Content-Based Filtering.
    Input: Pemanggilan POST dari elemen antarmuka browser Admin.
    Output: Objek rekam status dan keberhasilan dari server aplikasi.
    """
    try:
        from app.engine.cbf_model import train_cbf

        stats = train_cbf()

        return jsonify({
            "success": True,
            "message": "CBF Model updated successfully",
            "stats": stats,
        })

    except FileNotFoundError as e:
        return jsonify({
            "success": False,
            "message": f"Cleaned data not found. Run preprocessing first. ({e})"
        }), 404

    except Exception as e:
        traceback.print_exc()
        return jsonify({
            "success": False,
            "message": f"CBF training failed: {str(e)}"
        }), 500


def _calculate_ndcg(scores_list, k):
    """
    Menghitung metrik Normalized Discounted Cumulative Gain (NDCG) pada kedalaman K.
    Metrik ini mengevaluasi efektivitas pemeringkatan berdasarkan tingkat relevansi bertingkat (0-3).
    
    Logika IDCG Global (Sesuai Standar Evaluasi Skripsi):
    1. DCG@K: Dihitung berdasarkan urutan aktual item pada posisi 1 sampai K.
    2. IDCG@K: Dihitung dengan mengurutkan SELURUH pool skor yang tersedia dalam satu sesi 
       (Top-20) secara menurun (descending), kemudian mengambil K elemen terbaik.
    3. NDCG@K: Rasio antara DCG@K aktual dengan IDCG@K ideal global.
    
    Input: scores_list (List[int]) - Pool skor relevansi sesi. k (int) - Kedalaman evaluasi.
    Output: float - Nilai NDCG (0.0 s/d 1.0).
    """
    if not scores_list or k <= 0:
        return 0.0
    
    import numpy as np

    # ── 1. HITUNG DCG@K (BERDASARKAN URUTAN RIIL SISTEM) ──
    current_scores = scores_list[:k]
    dcg = 0.0
    for i, score in enumerate(current_scores):
        dcg += float(score) / np.log2(i + 2)
        
    # ── 2. HITUNG IDCG@K (URUTAN IDEAL DARI SELURUH POOL SKOR) ──
    ideal_scores = sorted(scores_list, reverse=True)[:k]
    idcg = 0.0
    for i, score in enumerate(ideal_scores):
        idcg += float(score) / np.log2(i + 2)
        
    # ── 3. NORMALISASI NDCG@K ──
    if idcg == 0:
        return 0.0
        
    return round(dcg / idcg, 4)


@admin_bp.route('/evaluasi')
@admin_required
def evaluasi_dashboard():
    """
    Antarmuka Dashboard Evaluasi Admin - Metrik Precision dan NDCG.
    Membaca aktivitas Information Retrieval dari evaluasi_log.csv dan melakukan 
    kalkulasi agregat untuk menghasilkan Insight Performa Rekomendasi (Top-10 & Top-20).
    """
    from pathlib import Path
    import json
    
    BASE_DIR = Path(__file__).resolve().parent.parent
    log_file = BASE_DIR / "data" / "evaluasi_log.csv"

    stats = {
        'p10': 0.0, 'ndcg10': 0.0,
        'p20': 0.0, 'ndcg20': 0.0
    }
    logs = []

    if log_file.exists():
        try:
            import ast
            df = pd.read_csv(log_file)

            def _parse_items(raw_items):
                # Ekstraksi data list of dicts dari kolom selected_items CSV
                if pd.isna(raw_items): return []
                try:
                    # Mencoba json.loads terlebih dahulu (format baru)
                    return json.loads(str(raw_items))
                except:
                    try:
                        # Fallback ke ast.literal_eval (format lama/hybrid)
                        parsed = ast.literal_eval(str(raw_items))
                        return parsed if isinstance(parsed, list) else []
                    except: return []

            def _get_score_map(items):
                # Membangun map {rank: score} untuk kalkulasi NDCG dinamis
                score_map = {}
                for it in items:
                    if isinstance(it, dict):
                        rank = it.get('rank')
                        score = it.get('score', 1) # Default score 1 jika legacy data
                        if rank is not None:
                            score_map[int(rank)] = int(score)
                return score_map

            def _get_binary_tp(items, threshold):
                # Menghitung TP secara biner: Skor >= 2 dianggap Relevan (1)
                count = 0
                for it in items:
                    if isinstance(it, dict):
                        rank = int(it.get('rank', 999))
                        score = int(it.get('score', 1))
                        if rank <= threshold and score >= 2:
                            count += 1
                return count

            # --- PROGRESSIVE EVALUATION (RECALCULATION) ---
            df = df.sort_values(by='timestamp', ascending=False)
            grouped = df.groupby('session_id')
            
            summary = []

            for session_id, group in grouped:
                query = group.iloc[0]['query']
                timestamp = group.iloc[0]['timestamp']

                group = group.copy()
                group['exposure_num'] = pd.to_numeric(group['exposure'], errors='coerce')
                row_10 = group[group['exposure_num'] == 10].head(1)
                row_20 = group[group['exposure_num'] == 20].head(1)

                items_10 = _parse_items(row_10.iloc[0]['selected_items']) if not row_10.empty else []
                items_20 = _parse_items(row_20.iloc[0]['selected_items']) if not row_20.empty else []

                # Persiapan List Skor untuk NDCG (Berdasarkan urutan Rank 1..K)
                # Jika item tidak ada di log, skor diasumsikan 0.
                def _build_full_scores(_items, _k):
                    _map = _get_score_map(_items)
                    return [_map.get(r, 0) for r in range(1, _k + 1)]

                # Persiapan Full Scores Pool (Maksimal Top-20 jika data tersedia)
                # Sinkronisasi dengan logika IDCG Global: Selalu gunakan pool terbesar yang tersedia dalam satu sesi
                scores_pool = []
                if not row_20.empty:
                    scores_pool = _build_full_scores(items_20, 20)
                elif not row_10.empty:
                    scores_pool = _build_full_scores(items_10, 10)

                # --- KALKULASI METRIK @10 ---
                if not row_10.empty or not row_20.empty:
                    # Ambil data dari row_10 jika ada, jika tidak fallback ke row_20 (skenario lompat langsung)
                    source_items = items_10 if not row_10.empty else items_20
                    tp_10 = _get_binary_tp(source_items, 10)
                    p_10 = tp_10 / 10.0
                    
                    # NDCG@10 menggunakan pool skor global (bisa jadi pool berisi 20 elemen)
                    ndcg_10 = _calculate_ndcg(scores_pool, 10)
                else:
                    p_10 = ndcg_10 = "-"

                # --- KALKULASI METRIK @20 ---
                if not row_20.empty:
                    tp_20 = _get_binary_tp(items_20, 20)
                    p_20 = tp_20 / 20.0
                    
                    # NDCG@20 menggunakan pool skor global 20 elemen
                    ndcg_20 = _calculate_ndcg(scores_pool, 20)
                else:
                    p_20 = ndcg_20 = "-"

                summary.append({
                    'query': query, 'timestamp': timestamp,
                    'p10': p_10, 'ndcg10': ndcg_10,
                    'p20': p_20, 'ndcg20': ndcg_20,
                    'max_depth': 'Top-20' if not row_20.empty else 'Top-10'
                })
                
            summary.sort(key=lambda x: x['timestamp'], reverse=True)
            logs = summary
            
            # Agregasi Rata-rata (Averages)
            def _avg(key):
                vals = [s[key] for s in summary if s[key] != "-"]
                return round(sum(vals)/len(vals), 4) if vals else 0.0

            stats['p10'] = _avg('p10')
            stats['ndcg10'] = _avg('ndcg10')
            stats['p20'] = _avg('p20')
            stats['ndcg20'] = _avg('ndcg20')

        except Exception as e:
            traceback.print_exc()

    return render_template('admin_evaluasi.html', evaluasi_status='active', stats=stats, logs=logs)


@admin_bp.route('/reset_evaluasi', methods=['POST'])
@admin_required
def reset_evaluasi_log():
    """
    Mereset riwayat evaluasi dengan mengosongkan isi evaluasi_log.csv
    dan menuliskan ulang header CSV agar struktur data tetap konsisten.
    """
    from pathlib import Path

    BASE_DIR = Path(__file__).resolve().parent.parent
    log_file = BASE_DIR / "data" / "evaluasi_log.csv"

    headers = [
        'session_id', 'timestamp', 'query', 'exposure', 'tp',
        'fp', 'fn', 'precision', 'selected_items'
    ]

    try:
        os.makedirs(log_file.parent, exist_ok=True)
        with open(log_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

        return jsonify({"success": True, "message": "Log evaluasi berhasil dibersihkan."}), 200
    except Exception as e:
        traceback.print_exc()
        return jsonify({"success": False, "message": f"Gagal mereset log evaluasi: {str(e)}"}), 500
