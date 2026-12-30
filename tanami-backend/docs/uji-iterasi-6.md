# Hasil uji backend, iterasi 6 (M032)

| | |
|---|---|
| Tanggal | 30 Desember 2026 |
| Tempat uji | Semua layanan di Docker pada satu laptop (Intel Core Ultra 5 125U), memakai baterai (1,3 GHz) dan sambil menjalankan program lain |
| Kesimpulan | Keamanan, pemantauan, backup, dan pemulihan **lulus**. API 2-4 kali lebih cepat, tetapi target beban 20 pengguna **belum lulus** di laptop ini dan harus diukur ulang di server |

## 1. Beban dan kecepatan

20 pengguna bersamaan, foto daun asli 298 KB, model vision tiruan. Kode lama dan baru diuji bergantian di mesin, database, dan jam yang sama. Angka = p95 dalam milidetik.

| Yang diukur | Target | Lama, jeda 1 dtk | **Baru, jeda 1 dtk** | Lama, tanpa jeda | **Baru, tanpa jeda** |
|---|---|---|---|---|---|
| API biasa | 500 | 1287 | **503** | 1496 | **564** |
| API saat scan berjalan | 500 | 3841 | **948** | 3302 | **1731** |
| Daftar dan masuk | 500 | 2148 | **818** | 1835 | **1019** |
| Scan | 3000 | 6238 | **4339** | 6242 | **4769** |
| Permintaan gagal | 0 | 0 | **0** | 0 | **0** |

* Kode lama dijalankan dengan 1 proses, kode baru dengan 4 worker, sesuai cara menjalankannya masing-masing.
* "Jeda 1 detik" meniru orang yang membaca layar. "Tanpa jeda" adalah uji tekanan.
* Dengan jeda, semua layar baca (Beranda, Kebun, Detail Tanaman, Riwayat, Forum) ada di **28-95 ms**. Yang mengangkat p95 adalah 20 orang yang menyimpan data di detik yang sama.
* Login sengaja berat: Argon2 memakai 64 MB dan sekitar 150 ms CPU supaya kata sandi sulit ditebak.

### Dengan model mangga asli

| Foto bersamaan | Waktu (vision 2 CPU) |
|---|---|
| 1 | 3,4-4,3 detik |
| 2 | 7,3 detik |
| 4 | 19,1 detik |

Model asli hanya sanggup sekitar 12-18 foto per menit di laptop ini. Akibatnya 20 scan serentak **tidak bisa** selesai dalam 3 detik, dan perbaikan di backend tidak mengubah itu. Dalam uji 20 scan serentak, 2 berhasil dan 18 mendapat pesan "sedang sibuk" setelah sekitar 18 detik. Sebelum perbaikan, semuanya gagal setelah sekitar 48 detik.

Pilihannya ada di sisi model dan server: model pemisah latar yang lebih ringan, CPU lebih banyak, atau beberapa salinan vision. Pada 2 CPU, isi `VISION_MAX_CONCURRENT_INFERENCE=1`, karena mengerjakan 4 foto sekaligus lebih lambat daripada bergantian.

## 2. Keamanan dan hak akses

| Yang diperiksa | Hasil |
|---|---|
| Semua rute API tanpa token | Ditolak 401, kecuali 12 rute yang memang publik |
| Data petani lain: kebun, tanaman, scan, foto, panen, pengingat, perangkat, episode | Selalu 404, dan data pemiliknya tidak berubah |
| Rute admin, moderasi, dan review dengan akun petani | 403 |
| Rute admin dengan akun moderator | 403, kecuali membaca ringkasan (sesuai `design.md`) |
| Token palsu: tanpa tanda tangan, kunci lain, kedaluwarsa, penerbit lain, sesi tidak ada | Ditolak 401 |
| Pustaka dengan celah keamanan | `pyjwt` dinaikkan ke 2.15.1 (sebelumnya 22 celah). Tersisa 1 di Pillow (`CVE-2026-137940`), belum ada perbaikannya dan modulnya (`ImageMath`) tidak kita pakai |

Daftar rute diambil otomatis dari OpenAPI. Rute baru yang lupa diberi pengaman akan menggagalkan tes.

## 3. Gangguan, backup, dan pemulihan

| Percobaan | Hasil |
|---|---|
| Postgres dimatikan saat dipakai | Hanya 200 dan 503, pulih sendiri |
| Redis dimatikan saat dipakai | Sama, dan pengguna tidak ter-logout |
| BMKG mati | Satu permintaan per desa yang menunggu, sisanya langsung memakai data terakhir |
| Database dihapus lalu dipulihkan | Akun, tanaman, dan scan kembali |
| 482 scan dihapus, dipulihkan dengan langkah runbook 4.1 | Semua kembali dalam 33 detik |
| Aturan alert | 8 aturan sah menurut `promtool`, dan semua metriknya ada |

## 4. Masalah yang ditemukan dan sudah diperbaiki

| Masalah | Perbaikan |
|---|---|
| Hash kata sandi dan kompres foto menghentikan semua permintaan lain | Dikerjakan di thread terpisah |
| Satu scan menahan koneksi database selama model bekerja | Koneksi dilepas sebelum memanggil model |
| Foto yang lama diproses dikirim ulang ke vision, antreannya jadi dobel | Hanya diulang bila gagalnya cepat |
| 20 pengguna sedesa memicu 20 permintaan ke BMKG | Satu yang mengambil, sisanya memakai hasilnya |
| Foto tidak bisa disimpan ke MinIO | Opsi enkripsi yang tidak didukung dihapus; S3 dan R2 tetap mengenkripsi sendiri |
| Foto portrait dari HP tersimpan miring | Diputar sesuai data kamera sebelum disimpan |
| Database atau Redis mati menghasilkan 500 | 503 dengan `Retry-After` |
| Galat 500 tidak membawa `X-Request-ID` dan header CORS | Sekarang membawa |
| Galat database bisa menulis email dan hash ke log | Nilai parameter disembunyikan |

## 5. Mengulang pengujian

```bash
pytest -q
python scripts/load_test.py --base-url <staging> --allow-remote --pause 1 --photo daun.jpg
```

Dijalankan dari Windows ke container, hasilnya jauh lebih lambat karena jaringan Docker Desktop. Jalankan dari mesin yang sama dengan server, atau dari dalam jaringan container.

## 6. Yang belum

1. Ukur ulang beban di server staging, tersambung listrik dan tanpa program lain.
2. Uji scan 20 pengguna dengan model final.
3. Isi `TANAMI_SENTRY_DSN` dan pasang Prometheus. Kodenya siap, tetapi belum pernah mengirim ke Sentry sungguhan.
4. Uji notifikasi lewat proyek Firebase tim.
