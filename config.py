import os

# ── 1. KONFIGURASI APLIKASI ──
class Config:
    """
    Kelas Konfigurasi Utama.
    Input: Tidak ada.
    Output: Objek berisi variabel lingkungan dan path direktori untuk aplikasi.
    """
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'you-will-never-guess-klaten'
    # Mendefinisikan path direktori utama dan direktori data
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    DATA_DIR = os.path.join(BASE_DIR, 'app', 'data')
