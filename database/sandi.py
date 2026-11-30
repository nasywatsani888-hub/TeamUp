# database/sandi.py — hash password (PBKDF2-HMAC-SHA256, hanya modul bawaan Python)
#
# Perbaikan Orang 1 (Database & Persistence Core):
#   * [Bug #015]: Validasi format pecahan hash sandi secara defensif. Mencegah ValueError / crash
#                 jika hash tersimpan rusak atau terpotong, dan mengembalikan status verifikasi gagal (False).
import hashlib
import hmac
import secrets

ALGORITMA = "pbkdf2_sha256"
ITERASI = 120_000   # iterasi standar keamanan PBKDF2


def hash_password(teks, iterasi=None):
    # [Bug #032, #033]: Gunakan default hanya jika None, tolak bool dan iterasi non-positif eksplisit
    if iterasi is None:
        iterasi = ITERASI
    elif isinstance(iterasi, bool) or not isinstance(iterasi, int) or iterasi <= 0 or iterasi > 1_000_000:
        raise ValueError("Jumlah iterasi harus berupa bilangan bulat positif antara 1 dan 1.000.000 (bukan boolean)")
    salt = secrets.token_hex(16)
    kunci = hashlib.pbkdf2_hmac("sha256", teks.encode("utf-8"), bytes.fromhex(salt), iterasi)
    return f"{ALGORITMA}${iterasi}${salt}${kunci.hex()}"


def sudah_di_hash(tersimpan):
    return isinstance(tersimpan, str) and tersimpan.startswith(ALGORITMA + "$")


def cocok(tersimpan, masukan):
    """
    True jika 'masukan' cocok dengan nilai yang tersimpan.
    Mendukung hash PBKDF2 dan fallback perbandingan waktu-tetap untuk teks biasa.
    [Bug #015]: Memvalidasi jumlah token dan tipe data sebelum komputasi HMAC/hash.
    """
    if not sudah_di_hash(tersimpan):
        return hmac.compare_digest(str(tersimpan).encode("utf-8"), str(masukan).encode("utf-8"))

    # Validasi struktur token hash PBKDF2: algo$iterasi$salt$hasil
    bagian = tersimpan.split("$")
    if len(bagian) != 4:
        return False

    algo, iterasi_str, salt, hasil = bagian
    if algo != ALGORITMA:
        return False

    try:
        iterasi = int(iterasi_str)
        # [Bug #015]: Batasi rentang iterasi PBKDF2 (1 s.d. 1.000.000) untuk mencegah DoS CPU
        if not (1 <= iterasi <= 1_000_000):
            return False
        salt_bytes = bytes.fromhex(salt)
        if len(salt_bytes) == 0:
            return False
    except (ValueError, TypeError):
        # Format angka iterasi salah atau salt bukan valid hexadecimal
        return False

    try:
        kunci = hashlib.pbkdf2_hmac("sha256", masukan.encode("utf-8"), salt_bytes, iterasi)
        return hmac.compare_digest(kunci.hex(), hasil)
    except Exception:
        return False
