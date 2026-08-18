import pandas as pd
import numpy as np
import re
from pathlib import Path
from Sastrawi.Stemmer.StemmerFactory import StemmerFactory

BASE_DIR = Path(__file__).resolve().parent.parent

RAW_DATA_PATH = BASE_DIR / "data" / "raw" / "DatasetCoba.csv"
OUTPUT_PATH = BASE_DIR / "data" / "processed" / "kuliner_clean.csv"


# ── 1. HELPER PARSING HARGA MENJADI MEDIAN ──
def parse_harga_to_median(harga):
    """
    Mengubah rentang parameter harga dari format numerik teks menjadi angka nilai tengah (median).
    Input: harga (String) - Teks rentang harga (misal: 'Rp 10rb-20rb').
    Output: Nilai Float tengah dari hasil kalkulasi, atau mengembalikan NaN jika string tidak terbaca.
    """
    if pd.isna(harga):
        return np.nan

    harga = str(harga).lower()
    harga = harga.replace("rp", "").strip()

    is_rb = "rb" in harga

    harga = harga.replace("rb", "")
    harga = harga.replace(".", "")
    harga = harga.replace(" ", "")

    if "–" in harga:
        parts = harga.split("–")
    elif "-" in harga:
        parts = harga.split("-")
    else:
        return np.nan

    try:
        low = int(parts[0])
        high = int(parts[1])

        if is_rb:
            low *= 1000
            high *= 1000
        else:
            if low < 1000:
                low *= 1000

        return (low + high) / 2
    except Exception:
        return np.nan


# ── 2. PREPROCESSING PIPELINE ──
def load_and_preprocess():
    """
    Alur proses komputasi yang bekerja dalam mengolah, membersihkan, dan menyiapkan kumpulan data akhir.
    Langkah yang terlibat bervariasi mulai dari tahapan memuat data mentah (CSV), membersihkan rating numerik dan tipe data jumlah ulasan, evaluasi baris yang memuat teks bernilai Null, dedplikasi item kembar, normalisasi parameter numerik dasar menggunakan Min-Max Scaler, memproses tahap pre-processing NLP dan Sastrawi Stemming untuk masukan Bahasa Indonesia, memberikan bobot matriks komponen One-Hot Encoding pada meta-data klasifikasi restoran, lalu berujung pada penulisan dan pencetakan data akhir ke storage.
    Input: Tidak ada. Semua variabel diarahkan ke alamat path di memori utama.
    Output: Tuple memuat dua parameter utama yaitu DataFrame hasil olahan, serta Dictionary sebagai log parameter penyelesaian komputasi sistem.
    """

    stats = {}

    # ── 1. MEMUAT DATA CSV ──
    df = pd.read_csv(
        RAW_DATA_PATH,
        sep=',',
        encoding='utf-8-sig',
        engine='python'
    )
    stats['total_raw'] = len(df)

    # ── 2. PEMBERSIHAN DATA RATING ──
    df['rating'] = df['rating'].astype(str)
    df['rating'] = df['rating'].str.replace(',', '.', regex=False)
    df['rating'] = pd.to_numeric(df['rating'], errors='coerce')

    # ── 3. PEMBERSIHAN DATA JUMLAH ULASAN ──
    df['jumlah_review'] = df['jumlah_review'].astype(str)
    df['jumlah_review'] = df['jumlah_review'].str.replace('(', '', regex=False)
    df['jumlah_review'] = df['jumlah_review'].str.replace(')', '', regex=False)
    df['jumlah_review'] = df['jumlah_review'].str.replace('.', '', regex=False)
    df['jumlah_review'] = df['jumlah_review'].str.replace('-', '', regex=False)
    df['jumlah_review'] = pd.to_numeric(df['jumlah_review'], errors='coerce')

    # ── 4. PENANGANAN NILAI ULASAN KOSONG ──
    df['review'] = df['review'].fillna('').astype(str)
    stats['after_handle_empty_review'] = len(df)

 # ── 5. PENYARINGAN DATA DUPLIKAT ──
    df['punya_review'] = df['review'].str.strip() != ''
    df = df.sort_values(
        ['punya_review', 'jumlah_review'],
        ascending=[False, False]
    )

    df = df.drop_duplicates(subset=['nama_tempat'], keep='first')
    stats['after_dedup'] = len(df)

    # ── 6. KONVERSI RENTANG HARGA MENJADI MEDIAN ──
    df['median_harga'] = df['rentang_harga'].apply(parse_harga_to_median)

    # ── 7. NORMALISASI MIN-MAX SCALER ──
    # Menghitung rasio evaluasi matriks min-max guna mengubah skor rating dalam rentang angka parameter 0 hingga 1
    rating_range = df['rating'].max() - df['rating'].min()
    df['rating_norm'] = (
        (df['rating'] - df['rating'].min()) / rating_range
        if rating_range != 0 else 0
    )

    # Mengaplikasikan konversi pembagian Min-Max Scaler serupa dalam parameter jumlah komentar
    review_range = df['jumlah_review'].max() - df['jumlah_review'].min()
    df['jumlah_review_norm'] = (
        (df['jumlah_review'] - df['jumlah_review'].min()) / review_range
        if review_range != 0 else 0
    )

    # Menerapkan konversi bobot harga terbalik yang membuat harga termurah menempati representasi skor probabilitas yang tertinggi
    harga_range = df['median_harga'].max() - df['median_harga'].min()
    if harga_range != 0:
        harga_norm = (df['median_harga'] - df['median_harga'].min()) / harga_range
        df['harga_norm'] = 1 - harga_norm
    else:
        df['harga_norm'] = 0

    # ── 8. PREPROCESSING TEKS ULASAN ──
    # Merubah pola format teks kalimat input ke bentuk karakter alfabet konstan huruf kecil dengan operasi str.lower (Casefolding)
    df['review_clean'] = df['review'].str.lower()

    # Menghilangkan unsur keberadaan nilai nominal angka numerik
    df['review_clean'] = df['review_clean'].apply(lambda x: re.sub(r'\d+', '', x))

    # Menghapus kemunculan simbol berupa karakter spesial dan unsur tanda baca kalimat
    df['review_clean'] = df['review_clean'].apply(lambda x: re.sub(r'[^\w\s]', '', x))

    # Mengevaluasi spasi berlebih pada susunan antar-kata
    df['review_clean'] = df['review_clean'].str.strip()
    df['review_clean'] = df['review_clean'].apply(lambda x: re.sub(r'\s+', ' ', x))

    # Menghilangkan kata hubung awalan maupun akhiran untuk mengurangi kepadatan string (Stopword Removal)
    stopwords = set([
        'yang', 'dan', 'di', 'ke', 'dari', 'untuk', 'dengan', 'pada', 'adalah',
        'ini', 'itu', 'karena', 'sangat', 'juga', 'atau', 'sebagai', 'sudah',
        'ada', 'tidak', 'lebih', 'jadi', 'kami', 'kita', 'saya'
    ])

    df['review_clean'] = df['review_clean'].apply(
        lambda x: ' '.join([word for word in x.split() if word not in stopwords])
    )

    # Menghitung probabilitas transformasi kalimat dasar menggunakan Sastrawi Python Stemmer
    factory = StemmerFactory()
    stemmer = factory.create_stemmer()

    df['review_clean'] = df['review_clean'].apply(
        lambda x: stemmer.stem(x)
    )

    # Menghindari kegagalan parsing nilai saat parameter kosong berpotensi mengambil nilai Not-a-Number (NaN)
    df['review_clean'] = df['review_clean'].fillna('')
    stats['after_text_preprocessing'] = len(df)

    # ── 9. OHE UNTUK KLASIFIKASI JENIS MASAKAN ──
    df['jenis_masakan'] = df['jenis_masakan'].fillna('').astype(str)

    df['jenis_masakan_clean'] = (
        df['jenis_masakan']
        .str.lower()
        .str.strip()
    )

    df['jenis_tokens'] = df['jenis_masakan_clean'].str.split()

    # Mengamankan kumpulan entitas array unik dan mengeliminasi redudansinya
    all_tokens = sorted(set(
        token
        for tokens in df['jenis_tokens']
        for token in tokens
    ))

    stats['unique_cuisine_tokens'] = len(all_tokens)

    # Membuat representasi boolean kolom spesifik dari kemunculan jenis kuliner masakan yang dinilai bernilai integer (float) 1.0 jikalau terdapat kata penanda token OHE
    for token in all_tokens:
        df[f'ohe_{token}'] = df['jenis_tokens'].apply(
            lambda tokens: 1 if token in tokens else 0
        )

    # ── 10. PENYIMPANAN DATASET BERSIH ──
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False)

    stats['final_rows'] = len(df)
    stats['final_columns'] = len(df.columns)
    stats['output_path'] = str(OUTPUT_PATH)

    return df, stats
