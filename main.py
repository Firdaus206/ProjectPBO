import threading
import math
import pymysql
from flask import Flask, send_from_directory, request, jsonify

try:
    import webview
    HAS_WEBVIEW = True
except ImportError:
    HAS_WEBVIEW = False


class KalkulatorMySQLOOP:
    def __init__(self):
        self.setup_database()

    def setup_database(self):
        try:
            self.conn = pymysql.connect(
                host='localhost',
                user='root',
                password='',
                database='db_kalkulator',
                cursorclass=pymysql.cursors.DictCursor
            )
            with self.conn.cursor() as cursor:
                # 1. Tabel users
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(50) UNIQUE NOT NULL,
                        password VARCHAR(50) NOT NULL
                    )
                """)

                # 2. Tabel riwayat
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS riwayat (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(50) NOT NULL,
                        mode VARCHAR(50) DEFAULT 'Standar',
                        kategori VARCHAR(50) DEFAULT 'Umum',
                        perhitungan VARCHAR(255) NOT NULL,
                        hasil VARCHAR(255) NOT NULL
                    )
                """)
                try:
                    cursor.execute("ALTER TABLE riwayat ADD COLUMN mode VARCHAR(50) DEFAULT 'Standar' AFTER username")
                except Exception:
                    pass
                try:
                    cursor.execute("ALTER TABLE riwayat ADD COLUMN kategori VARCHAR(50) DEFAULT 'Umum' AFTER mode")
                except Exception:
                    pass

                # 3. Tabel kategori
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS kategori (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        nama_kategori VARCHAR(50) UNIQUE NOT NULL,
                        deskripsi VARCHAR(150)
                    )
                """)

                # 4. Tabel rumus_preset
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS rumus_preset (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        nama_rumus VARCHAR(60) NOT NULL,
                        ekspresi VARCHAR(120) NOT NULL,
                        keterangan VARCHAR(150)
                    )
                """)

                # 5. Tabel log_aktivitas
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS log_aktivitas (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(50) NOT NULL,
                        aksi VARCHAR(50) NOT NULL,
                        detail VARCHAR(255),
                        waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Data awal users
                cursor.execute("SELECT COUNT(*) as total FROM users WHERE username = 'admin'")
                if cursor.fetchone()['total'] == 0:
                    cursor.execute("INSERT INTO users (username, password) VALUES ('admin', 'admin123')")

                # Data awal kategori
                cursor.execute("SELECT COUNT(*) as total FROM kategori")
                if cursor.fetchone()['total'] == 0:
                    cursor.executemany(
                        "INSERT IGNORE INTO kategori (nama_kategori, deskripsi) VALUES (%s, %s)",
                        [
                            ("Umum", "Perhitungan harian standar"),
                            ("Belanja", "Perhitungan pengeluaran dan diskon"),
                            ("Akademik", "Tugas kuliah dan praktikum")
                        ]
                    )

                # Data awal rumus_preset
                cursor.execute("SELECT COUNT(*) as total FROM rumus_preset")
                if cursor.fetchone()['total'] == 0:
                    cursor.executemany(
                        "INSERT INTO rumus_preset (nama_rumus, ekspresi, keterangan) VALUES (%s, %s, %s)",
                        [
                            ("Luas Lingkaran (r=7)", "pi * 7 * 7", "Contoh hitung luas lingkaran"),
                            ("Akar 144", "sqrt(144)", "Contoh hitung akar kuadrat"),
                            ("Sin 30 Derajat", "sin(30)", "Contoh hitung trigonometri")
                        ]
                    )

                self.conn.commit()
        except Exception as e:
            print(f"Gagal koneksi database: {e}")

    def get_connection(self):
        try:
            self.conn.ping(reconnect=True)
        except Exception:
            self.setup_database()
        return self.conn

    def catat_log(self, username, aksi, detail=""):
        try:
            connection = self.get_connection()
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO log_aktivitas (username, aksi, detail) VALUES (%s, %s, %s)",
                    (username or "guest", aksi, detail)
                )
                connection.commit()
        except Exception as e:
            print(f"Gagal catat log: {e}")

    def login(self, username, password):
        try:
            connection = self.get_connection()
            with connection.cursor() as cursor:
                sql = "SELECT * FROM users WHERE username = %s AND password = %s"
                cursor.execute(sql, (username, password))
                user = cursor.fetchone()
                if user:
                    self.catat_log(username, "LOGIN", "Berhasil masuk ke aplikasi")
                    return {"status": "success", "message": "Login berhasil!"}
                return {"status": "error", "message": "Username atau password salah!"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def register(self, username, password):
        try:
            if not username or not password:
                return {"status": "error", "message": "Username dan password wajib diisi!"}
            connection = self.get_connection()
            with connection.cursor() as cursor:
                cursor.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (username, password))
                connection.commit()
            self.catat_log(username, "REGISTER", "Akun baru terdaftar")
            return {"status": "success", "message": "Akun berhasil dibuat! Silakan login."}
        except Exception:
            return {"status": "error", "message": "Username sudah digunakan!"}

    def hitung_dan_simpan(self, username, mode, ekspresi, kategori="Umum"):
        try:
            safe_env = {
                "__builtins__": None,
                "sin": lambda x: math.sin(math.radians(x)),
                "cos": lambda x: math.cos(math.radians(x)),
                "tan": lambda x: math.tan(math.radians(x)),
                "sqrt": math.sqrt,
                "log": math.log10,
                "ln": math.log,
                "pi": math.pi,
                "e": math.e,
                "abs": abs,
                "pow": pow
            }
            if "=" in ekspresi:
                parts = ekspresi.split(" = ", 1)
                perhitungan_str = parts[0]
                hasil_str = parts[1]
            else:
                hasil_num = eval(ekspresi, safe_env)
                if isinstance(hasil_num, float):
                    hasil_str = str(round(hasil_num, 8)).rstrip('0').rstrip('.')
                else:
                    hasil_str = str(hasil_num)
                perhitungan_str = str(ekspresi)

            kat_bersih = (kategori or "Umum").strip()
            connection = self.get_connection()
            with connection.cursor() as cursor:
                sql = """
                    INSERT INTO riwayat (username, mode, kategori, perhitungan, hasil)
                    VALUES (%s, %s, %s, %s, %s)
                """
                cursor.execute(sql, (username, mode, kat_bersih, perhitungan_str, hasil_str))
                connection.commit()

            self.catat_log(username, "HITUNG", f"[{mode} | {kat_bersih}] {perhitungan_str} = {hasil_str}")
            return {"status": "success", "hasil": hasil_str}
        except Exception:
            return {"status": "error", "message": "Format perhitungan tidak valid!"}

    def ambil_riwayat(self, username):
        try:
            connection = self.get_connection()
            with connection.cursor() as cursor:
                sql = "SELECT id, mode, kategori, perhitungan, hasil FROM riwayat WHERE username = %s ORDER BY id DESC"
                cursor.execute(sql, (username,))
                return cursor.fetchall()
        except Exception as e:
            print(f"Error ambil riwayat: {e}")
            return []

    def hapus_riwayat(self, id_data):
        try:
            connection = self.get_connection()
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM riwayat WHERE id = %s", (id_data,))
                connection.commit()
            self.catat_log("system", "HAPUS_RIWAYAT", f"Menghapus ID riwayat {id_data}")
            return {"status": "success"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def bersihkan_semua_riwayat(self, username):
        try:
            connection = self.get_connection()
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM riwayat WHERE username = %s", (username,))
                connection.commit()
            self.catat_log(username, "BERSIHKAN_RIWAYAT", "Menghapus semua riwayat pengguna")
            return {"status": "success"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def ambil_kategori_dan_preset(self):
        try:
            connection = self.get_connection()
            with connection.cursor() as cursor:
                try:
                    cursor.execute("SELECT * FROM kategori ORDER BY id_kategori ASC")
                except Exception:
                    cursor.execute("SELECT * FROM kategori ORDER BY id ASC")
                kategori = cursor.fetchall()

                try:
                    cursor.execute("SELECT * FROM rumus_preset ORDER BY id_rumus ASC")
                except Exception:
                    cursor.execute("SELECT * FROM rumus_preset ORDER BY id ASC")
                preset = cursor.fetchall()
            return {"kategori": kategori, "preset": preset}
        except Exception as e:
            print(f"Error ambil kategori/preset: {e}")
            return {"kategori": [], "preset": []}

# ==========================================
# SERVER FLASK UNTUK AKSES WEB / MOBILE / APK
# ==========================================
api = KalkulatorMySQLOOP()
app = Flask(__name__, static_folder='.', static_url_path='')


@app.route('/')
def serve_index():
    return send_from_directory('.', 'index.html')


@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json(force=True)
    return jsonify(api.login(data.get('username', ''), data.get('password', '')))


@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.get_json(force=True)
    return jsonify(api.register(data.get('username', ''), data.get('password', '')))


@app.route('/api/hitung', methods=['POST'])
def api_hitung():
    data = request.get_json(force=True)
    return jsonify(api.hitung_dan_simpan(
        data.get('username', 'admin'),
        data.get('mode', 'Standar'),
        data.get('ekspresi', ''),
        data.get('kategori', 'Umum')
    ))


@app.route('/api/riwayat', methods=['GET'])
def api_riwayat():
    username = request.args.get('username', 'admin')
    return jsonify(api.ambil_riwayat(username))


@app.route('/api/hapus/<int:id_data>', methods=['DELETE', 'POST'])
def api_hapus(id_data):
    return jsonify(api.hapus_riwayat(id_data))


@app.route('/api/bersihkan', methods=['POST'])
def api_bersihkan():
    data = request.get_json(force=True)
    return jsonify(api.bersihkan_semua_riwayat(data.get('username', 'admin')))


@app.route('/api/meta', methods=['GET'])
def api_meta():
    return jsonify(api.ambil_kategori_dan_preset())


def run_flask():
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)


if __name__ == '__main__':
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    if HAS_WEBVIEW:
        window = webview.create_window(
            title='CalcHub Pro — Smart Math & Converter Suite',
            url='http://127.0.0.1:5000',
            js_api=api,
            width=1120,
            height=680,
            resizable=True,
            background_color='#0f172a'
        )
        webview.start()
    else:
        print("Server berjalan di http://127.0.0.1:5000")
        run_flask()
