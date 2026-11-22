# Pertemuan 13 — Testing & Debugging (TeamUp)

Topik RPS: *penggunaan profiler tools, unit testing, serta pengujian performa CPU & memori.*

Semua angka di bawah diukur (di komputer pengembang), bukan perkiraan. Setiap alat bersifat terisolasi: memakai database
salinan, folder data sementara, dan kunci acak, sehingga `teamup.db` dan data asli tidak tersentuh.

---

## 1. Peta alat

| Alat | Menjawab pertanyaan | Perintah |
|---|---|---|
| `jalankan_semua_tes.py` | "Apakah semuanya masih lulus?" | `python3 jalankan_semua_tes.py` |
| `profil_cpu.py` | "Kenapa lambat? Fungsi mana yang paling makan waktu?" | `python3 profil_cpu.py enkripsi` |
| `ukur_cakupan.py` | "Bagian kode mana yang tidak dijaga tes sama sekali?" | `python3 ukur_cakupan.py --html cakupan.html` |
| `tes_performa.py` | "Apakah performa CPU dan memori masih sehat?" | `python3 tes_performa.py` |
| `tes_unit_halaman.py` | "Apakah tiap perilaku halaman UI benar?" (unit test) | `python3 tes_unit_halaman.py -v` |

Pasangan yang sering tertukar: **profiler menganalisis** (dijalankan manusia saat ada yang lambat), **tes performa menjaga**
(otomatis, gagal kalau melewati anggaran). **Cakupan** menunjukkan bagian yang belum dijaga, tetapi tidak membuktikan
bagian yang sudah dijalankan itu benar.

---

## 2. Piramida pengujian di TeamUp

| Lapisan | Contoh | Ciri |
|---|---|---|
| **Unit** (kecil, cepat, banyak) | `tes_unit_halaman` (79), `tes_crud` (8), `tes_penanganan_error` (82) | Satu perilaku per tes; bagian luar ditiru (*mock*) |
| **Integrasi** | `tes_keamanan` (206), `tes_filesystem` (111), `tes_thread` (32), `tes_paginasi` (21) | Beberapa modul bekerja bersama, database sungguhan (sementara) |
| **Performa** | `tes_performa` (52), `tes_memori`, `tes_responsif`, `tes_skala` | Anggaran waktu dan memori, kebocoran, skalabilitas |

Prinsip yang dipegang: tes harus **mandiri** (urutan tidak berpengaruh), **deterministik** (hasil sama tiap dijalankan),
**terisolasi** (tidak menyentuh data asli), dan **cepat** (seluruh suite sekitar 95 detik).

---

## 3. Unit test dengan `unittest` (`tes_unit_halaman.py`)

Dibuat karena laporan cakupan menunjukkan alur UI paling lemah dijaga. Isinya 79 tes untuk 6 kelompok: `DropZone`,
`UploadDialog`, `BiodataPage`, `EditProfilePage` (+ `SkillChip`), alur reset password (lupa password, OTP, password
baru), dan `MainWindow`.

Konsep yang dipakai:

| Konsep | Penerapan |
|---|---|
| **Arrange-Act-Assert** | Siapkan data, jalankan satu aksi, periksa hasilnya |
| **`setUp` / `tearDown`** | Setiap tes mulai dengan akun baru dan form bersih, jadi urutan tes tidak berpengaruh |
| **Mock** (`unittest.mock`) | Dialog pilih file, kotak input, dan dialog UI lain dipalsukan supaya tes tidak macet |
| **`subTest`** | Satu perilaku dengan banyak contoh masukan; laporan menunjuk contoh yang gagal |
| **Tes regresi** | Bug yang pernah ditemukan dikunci dengan satu tes bernama jelas |

---

## 4. Temuan nyata dari proses testing dan debugging

Bagian ini menunjukkan alat-alat tadi benar-benar menemukan masalah, bukan hanya mengesahkan yang sudah ada.

| # | Ditemukan oleh | Temuan | Perbaikan |
|---|---|---|---|
| 1 | `tes_keamanan` | Fungsi `samakan_waktu` dipanggil dengan nama salah di `data_store`, sehingga login dengan email tak terdaftar error | Nama diperbaiki |
| 2 | `tes_keamanan` | `periksa_email("a@b.com\n")` lolos karena `$` pada regex mengizinkan baris baru di akhir | Memakai `fullmatch` |
| 3 | `tes_unit_halaman` | **Memori mendahului database:** `handle_save` mengubah data user di memori sebelum database menyimpan. Kalau penyimpanan gagal, layar dan memori berisi nilai baru padahal database tidak | Mengubah salinan; memori berubah hanya setelah database berhasil |
| 4 | `tes_unit_halaman` | `bersihkan_teks` untuk teks multi-baris meninggalkan spasi di awal dan akhir baris | Spasi di tepi baris dibuang |
| 5 | `profil_cpu` + `tes_performa` | Skenario database error "no such table" setelah `teamup.db` tidak lagi di repo | Seeder dipanggil lebih dulu |
| 6 | `jalankan_semua_tes` | Dua tes lama gagal sejak commit UI/UX (tombol loading, skeleton 350 ms) padahal aplikasi normal | Tes disesuaikan dengan UI baru |
| 7 | `tes_performa` (ReDoS) | **Bukan masalah:** regex penyamaran log dan validasi tetap linear pada input jahat (100.000 karakter ≤ 13 ms) | tidak ada |

Metode yang berhasil: **ukur, jangan menebak.** Profiler menunjukkan 44% waktu enkripsi ada di `hmac_digest`; tes memori
membuktikan berkas 5 MB dan 20 MB sama-sama memakai 8,2 MB (streaming bekerja); tes cakupan menunjuk baris yang tak
pernah dijalankan.

---

## 5. Hasil profiler (`profil_cpu.py`)

| Skenario | Temuan |
|---|---|
| Hash password | 100% di `pbkdf2_hmac`, ±25 ms per hash; **sengaja lambat** (120.000 iterasi) untuk memperlambat penebakan password |
| Enkripsi | 44% di `hmac_digest` (±140.000 panggilan, satu per 32 byte keystream): kandidat optimasi, tetapi mengubah format data |
| Startup UI | 0,57 dtk dingin, 0,12 dtk hangat; ±35% di `QStackedWidget.addWidget` karena 23 halaman dibuat sekaligus (desain lifecycle Pertemuan 4) |
| Validasi | `bersihkan_teks` dipanggil 23.200 kali; murah per panggilan (±5 µs) |
| Database | 45% di eksekusi query SQLite, wajar |

Yang harus dipahami saat membaca profiler: `cProfile` mencatat tiap panggilan sehingga **memperlambat** program
(overhead 1x sampai 6x). Yang dibaca adalah **persentase antar-fungsi**, bukan waktu mutlak. Karena itu laporan memuat
juga waktu tanpa profiler, dan jalan pertama (dingin) dipisah dari jalan hangat.

---

## 6. Hasil cakupan (`ukur_cakupan.py`)

| | Sebelum unit test | Sesudah |
|---|---|---|
| **Total** | 89,7% (6.205 / 6.916 baris) | **94,2%** (6.514 / 6.917 baris) |
| `views/upload_dialog.py` | 42,9% | 100% |
| `views/biodata_page.py` | 49,5% | 100% |
| `views/edit_profile_page.py` | 68,0% | 99,4% |
| `views/reset_password_pages.py` | 76,1% | 100% |
| `main.py` | 70,2% | 91,6% |
| Berkas di bawah 70% | 3 | **0** |

Cara kerjanya: tiap tes berjalan di proses terpisah dengan pengumpul yang mencatat baris yang dieksekusi
(`sys.monitoring` di Python 3.12+, cadangan `sys.settrace`). Daftar semua baris yang bisa dijalankan diambil dari
bytecode, dan docstring serta baris `# pragma: no cover` dikecualikan. Alatnya divalidasi pada proyek tiruan yang
cakupannya dihitung tangan (10 dari 12 baris = 83,3%): kedua pengumpul memberi hasil yang identik. `--minimum 90`
menjadi gerbang mutu (kode keluar 1 kalau total di bawah angka itu).

---

## 7. Hasil tes performa (`tes_performa.py`)

| Kelompok | Yang dijaga | Hasil |
|---|---|---|
| Kalibrasi (1) dan anggaran CPU (8 skenario) | Waktu CPU tercepat dari 3 jalan hangat, anggaran diskalakan dengan kecepatan mesin | terpakai 17% sampai 29% dari anggaran |
| Operasi thread UI (5) | Verifikasi password 26 ms, buka halaman 5,5 ms, dan seterusnya, jauh di bawah ±100 ms | lulus |
| Skalabilitas dan ReDoS (15) | Data 8x lebih besar menjadi sekitar 8x waktu (bukan 64x); input jahat ≤ 13 ms | lulus |
| Memori puncak (13) | Enkripsi berkas 5 MB dan 20 MB sama-sama 8,2 MB; memuat utuh akan 21 MB dan 84 MB | lulus |
| Kebocoran memori (10) | 8 operasi berulang tumbuh 0 sampai 5 KB, navigasi UI 16 KB per 50 pembukaan halaman; pembatas login berhenti di 1.000 entri (273 KB) walau diserang 20.000 email | lulus |

Bukti tesnya sungguhan menangkap masalah (*mutation check*): lima kerusakan disuntikkan (`samarkan` kuadratik, kebocoran
memori, verifikasi password lambat, berkas dimuat utuh ke RAM, pembatas login tanpa batas), dan kelimanya terdeteksi.
Hal yang sama untuk unit test: dua perbaikan pada bagian 4 (#3 dan #4) dibatalkan, dan tiga tes langsung gagal.

---

## 8. Ringkasan suite lengkap

```
python3 jalankan_semua_tes.py
```
12 berkas tes, **591 pemeriksaan**, semua lulus, 95 detik, `teamup.db` asli tidak berubah.
Pelari tes juga bisa mengulang tiap tes: `--ulangi 3` menandai tes yang hasilnya berubah-ubah (FLAKY). Tes yang paling peka
waktu (`tes_performa`, `tes_thread`, `tes_paginasi`, `tes_responsif`, `tes_memori`) sudah dicoba 3 kali berturut-turut tanpa
ada yang berubah hasilnya.

| Berkas tes | Jumlah | Jenis |
|---|---|---|
| `tes_crud` | 8 | unittest |
| `tes_filesystem` | 111 | asersi |
| `tes_keamanan` | 206 | asersi |
| `tes_paginasi` | 21 | asersi |
| `tes_penanganan_error` | 82 | asersi |
| `tes_performa` | 52 | asersi + anggaran |
| `tes_thread` | 32 | asersi |
| `tes_unit_halaman` | 79 | unittest |
| `tes_memori`, `tes_responsif` | – | ambang batas (vonis AMAN / LANCAR) |
| `tes_database`, `tes_skala` | – | tanpa asersi (hanya diperiksa tidak crash) |

---

## 9. Demo untuk presentasi (± 4 menit)

1. **Satu perintah:** `python3 jalankan_semua_tes.py`. Tunjukkan tabel, `HASIL: SEMUA LULUS`, dan baris
   "teamup.db: asli TIDAK berubah".
2. **Profiler:** `python3 profil_cpu.py hash_password enkripsi`. Tunjukkan titik panas dan kalimat TEMUAN.
3. **Cakupan:** `python3 ukur_cakupan.py --html cakupan.html`, lalu `open cakupan.html`. Tunjukkan baris merah (belum
   dijalankan) dan hijau.
4. **Unit test:** `python3 tes_unit_halaman.py -v`. Tunjukkan nama tes yang menjelaskan dirinya sendiri.
5. **Bukti tes menangkap bug:** batalkan satu perbaikan (mis. kembalikan `user = data_store.current_user` di
   `biodata_page.py`), jalankan tes unit, lalu tunjukkan tes regresi gagal. Kembalikan perbaikannya.
6. **Performa:** `python3 tes_performa.py`. Tunjukkan baris "enkripsi berkas 20 MB: puncak memori jauh di bawah ukuran
   berkas".

---

## 10. Keterbatasan (disampaikan terus terang)

- **Cakupan BARIS, bukan CABANG.** `if x: a() else: b()` dalam satu baris dihitung tercakup walau cabang lainnya tidak
  diuji. Dan baris yang dijalankan belum tentu diperiksa hasilnya: cakupan tinggi bukan jaminan benar, cakupan rendah
  adalah jaminan ada bagian yang tidak terjaga.
- **Pengukur cakupan buatan sendiri** (bukan `coverage.py`) karena ketentuan proyek hanya mengizinkan pustaka bawaan
  Python. Hasilnya divalidasi pada proyek tiruan, tetapi untuk produksi gunakan `coverage.py`.
- **Tes UI berjalan tanpa jendela (offscreen).** Tampilan visual (warna, posisi piksel) tidak diuji, dan dialog sistem
  dipalsukan dengan mock, sehingga integrasi dengan dialog sungguhan tidak tercakup.
- **Anggaran performa diukur di satu komputer**, lalu diberi pengaman 4-5x untuk waktu dan 2-3x untuk memori, dengan
  skala kecepatan mesin dari langkah kalibrasi. Tujuannya menangkap kemunduran besar, bukan selisih 10%. Tes ini peka
  terhadap beban komputer; jangan menjalankan program berat lain bersamaan.
- **`tracemalloc` hanya memantau memori Python**; memori objek Qt/C++ tidak terhitung (itu urusan `tes_memori`).
- **`tes_database` dan `tes_skala` tidak punya asersi**; kode keluar 0 hanya berarti tidak crash.
- **`tes_skala` menjalankan proses anak sendiri**, sehingga cakupan di proses itu tidak terukur.
- **Blok `if __name__ == "__main__"` di `main.py`** (11 baris, memulai aplikasi sungguhan) belum tercakup.
- **Belum ada integrasi berkelanjutan (CI).** Semua dijalankan manual; `--minimum` pada `ukur_cakupan.py` siap dipakai
  sebagai gerbang mutu bila CI ditambahkan.

---

## 11. Contekan tanya-jawab untuk dosen

**Q1: "Apa bedanya unit test dan integration test?"**
Unit test memeriksa satu perilaku kecil dengan bagian luar ditiru (mock), cepat dan mudah menunjuk lokasi kesalahan.
Integration test menjalankan beberapa modul bersama (mis. halaman + database sementara). Keduanya dibutuhkan: unit
test menemukan kesalahan di satu tempat, integration test menemukan kesalahan di sambungan antar-modul.

**Q2: "Kenapa cakupan 94% tidak berarti bebas bug?"**
Cakupan hanya menghitung baris yang dijalankan, bukan yang diperiksa hasilnya, dan hanya baris (bukan cabang). Fungsi
yang dipanggil tanpa `assert` tetap dihitung tercakup. Cakupan berguna untuk sebaliknya: baris 0% pasti tidak terjaga.

**Q3: "Kalau tesnya lulus semua, bagaimana tahu tesnya sendiri bagus?"**
*Mutation check*: sengaja merusak kode, lalu memastikan tes gagal. Sudah dilakukan pada tes performa (5 kerusakan, 5
terdeteksi) dan pada unit test (3 tes gagal saat dua perbaikan dibatalkan).

**Q4: "Kenapa profiler memperlambat program? Apakah angkanya bisa dipercaya?"**
`cProfile` mencatat setiap panggilan fungsi sehingga ada overhead. Yang bisa dipercaya adalah perbandingan persentase
antar-fungsi (siapa yang dominan), bukan waktu mutlaknya. Karena itu laporan juga mencantumkan waktu tanpa profiler.

**Q5: "Kenapa anggaran performa tidak berupa angka pasti seperti 'harus di bawah 0,5 detik'?"**
Kecepatan komputer berbeda-beda, jadi angka mutlak akan gagal di komputer lambat. Anggaran dinyatakan di mesin referensi
lalu diskalakan dengan hasil kalibrasi mesin yang menjalankan tes.

**Q6: "Apa itu tes flaky dan bagaimana menanganinya?"**
Tes yang hasilnya berubah-ubah tanpa perubahan kode, biasanya karena waktu, urutan, atau beban komputer. `--ulangi N` pada
pelari tes menjalankan tiap tes N kali dan menandai yang tidak konsisten. Tes performa mengurangi risiko ini dengan
mengambil waktu tercepat dari beberapa jalan dan mengukur ulang sebelum dinyatakan gagal.

**Q7: "Bug apa yang ditemukan lewat testing?"**
Lihat bagian 4. Contoh paling jelas: memori yang diubah sebelum database berhasil menyimpan, ditemukan oleh unit test
dan sekarang dijaga tes regresi.
