from app import app


# ── 1. EKSEKUSI APLIKASI ──
if __name__ == '__main__':
    # Menjalankan server Flask pada mode debug
    app.run(debug=True, port=5000)
   