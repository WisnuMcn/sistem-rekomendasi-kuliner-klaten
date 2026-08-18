from flask import Flask


# ── 1. INISIALISASI APLIKASI ──
def create_app(config_class="config.Config"):
    """
    Fungsi Factory untuk membuat dan mengonfigurasi instance aplikasi Flask.
    Input: config_class (String) - Path menuju kelas konfigurasi (default: "config.Config").
    Output: app (Flask Object) - Instance aplikasi Flask yang sudah dikonfigurasi.
    """
    # Menginisialisasi instance Flask dengan folder template dan statis
    app = Flask(__name__, template_folder='templates', static_folder='static')
    app.config.from_object(config_class)

    # Mengimpor blueprint untuk rute utama dan admin
    from app.routes.main_routes import main_bp
    from app.routes.admin_routes import admin_bp

    # Mendaftarkan blueprint ke dalam aplikasi
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp, url_prefix='/admin')

    return app


# Membuat instance aplikasi secara global
app = create_app()
