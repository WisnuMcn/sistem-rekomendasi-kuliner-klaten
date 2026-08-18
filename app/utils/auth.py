from functools import wraps
from flask import session, redirect, url_for, flash

def admin_required(f):
    """
    Decorator kustom untuk memproteksi rute administratif.
    Memastikan pengguna telah terautentikasi sebelum memberikan akses ke endpoint.
    
    Persyaratan Keamanan:
    - Memeriksa keberadaan kunci 'logged_in' pada session Flask.
    - Jika tidak valid, pengguna akan dialihkan ke halaman login dengan pesan peringatan.
    
    Input: f (Fungsi rute yang akan dilindungi)
    Output: Fungsi atau pengalihan (redirect) navigasi
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Memeriksa status login pada objek session klien
        if not session.get('logged_in'):
            # Menandai pengalihan otomatis dengan kategori khusus untuk memicu modal di frontend
            flash('Silakan login terlebih dahulu', 'auth_required')
            # Mengalihkan navigasi kembali ke halaman utama (index)
            return redirect(url_for('main.index'))
        return f(*args, **kwargs)
    return decorated_function
