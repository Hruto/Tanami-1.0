# Runbook backend Tanami

Panduan menjalankan, memantau, mencadangkan, dan memulihkan backend. Semua perintah dijalankan dari folder `tanami-backend`. Supaya ringkas, `dc` di bawah berarti:

```bash
alias dc='docker compose --env-file deploy.env'
```

## 1. Menjalankan

```bash
cp deploy.env.example deploy.env    # isi rahasianya, jangan di-commit
dc up -d --build
dc ps                               # api, jobs, vision, postgres, redis, minio: healthy
curl http://127.0.0.1:8000/readyz
```

Kalau `pip install` saat build gagal dengan galat sertifikat, biasanya antivirus di laptop (misalnya AVG) memeriksa HTTPS. Matikan pemeriksaan HTTPS-nya sementara, atau build di server.

| Container | Tugas |
|---|---|
| `api` | API, 4 worker (`WEB_CONCURRENCY`) |
| `jobs` | Penjadwal cuaca, pengingat, dan notifikasi. **Harus tepat satu**; kalau dua, pengingat bisa terkirim dobel |
| `migrate` | Migrasi database, berjalan sekali lalu selesai |
| `backup` | Backup database setiap 24 jam |
| `postgres`, `redis`, `minio`, `vision` | Data, sesi login dan cache, foto, model penyakit |

Untuk server publik:

* Pasang reverse proxy HTTPS (Caddy atau Nginx) di depan port 8000, lalu isi `TANAMI_TRUST_FORWARDED_FOR=true`. Tanpa itu semua pengguna terlihat sebagai satu IP dan berbagi batas login.
* **Tutup `/metrics` di proxy.** Rute itu tidak memakai login.
* Isi `TANAMI_S3_*` dengan bucket sungguhan. Tautan foto dari MinIO bawaan tidak bisa dibuka dari HP.
* Isi `TANAMI_APP_ENV=production`.

## 2. Memantau

| Yang dilihat | Di mana |
|---|---|
| Hidup atau tidak | `GET /health` (tidak menyentuh database) |
| Siap melayani | `GET /readyz` (database, Redis, vision). 503 berarti database atau Redis bermasalah |
| Angka | `GET /metrics` di `api` **dan** `jobs`, dibaca Prometheus dengan nama job `tanami-backend` |
| Log | `dc logs -f api jobs`, satu baris JSON per kejadian |
| Galat tak terduga | Sentry, bila `TANAMI_SENTRY_DSN` diisi. Yang dikirim hanya jenis galat, lokasi kode, dan `request_id`; pesan galat dan data pengguna tidak ikut |

Kalau pengguna melapor galat, minta `request_id` dari respons, lalu:

```bash
dc logs api | grep <request_id>
```

### Alert

Aturannya ada di `ops/prometheus-alerts.yml`. Prometheus dan Alertmanager sendiri belum termasuk di compose.

| Alert | Artinya | Langkah pertama |
|---|---|---|
| `TanamiDown` | Backend tidak menjawab 2 menit | `dc ps`, `dc logs --tail 50 api` |
| `TanamiApiErrors` | Lebih dari 2% permintaan gagal selama 10 menit | Buka `/readyz`, lalu cari `unhandled_error` di log |
| `TanamiApiSlow` | API p95 di atas 500 ms | `docker stats`; tambah `WEB_CONCURRENCY` bila CPU `api` penuh |
| `TanamiScanSlow` | Scan p95 di atas 3 detik | Hampir selalu vision kewalahan, lihat 5.3 |
| `TanamiVisionFailing` | Vision tidak menjawab | 5.3 |
| `TanamiWeatherJobFailing` | BMKG gagal 2 kali dalam sehari | 5.4 |
| `TanamiJobFailing` | Pekerjaan terjadwal gagal | `dc logs jobs`, cari `job_failed` |
| `TanamiPushFailing` | FCM menolak notifikasi | 5.5 |

## 3. Backup

Container `backup` membuat `tanami-<waktu UTC>.dump` di `TANAMI_BACKUP_DIR` setiap 24 jam, memeriksa isinya, dan menghapus yang lebih tua dari 7 hari. Berkas dengan nama lain tidak disentuh.

```bash
dc logs backup                      # backup terakhir berhasil?
dc exec backup python3 /usr/local/bin/db_backup.py --dir /backups backup    # sekarang juga
dc exec backup python3 /usr/local/bin/db_backup.py --dir /backups verify    # buktikan bisa dipulihkan
```

`verify` memulihkan backup terbaru ke database sementara, membandingkan jumlah baris tiap tabel dan versi migrasi, lalu menghapus database sementara itu. Jalankan **minimal sebulan sekali dan sebelum setiap rilis**.

Yang perlu diingat:

* Salin folder backup ke mesin lain. Backup di disk yang sama ikut hilang kalau disknya rusak.
* Isinya data pribadi pengguna. Batasi aksesnya dan jangan pernah di-commit.
* **Foto tidak ikut.** Aktifkan versioning di bucket S3, atau salin volume `minio`.
* Data yang hilang paling banyak satu hari. Buat backup manual sebelum migrasi atau rilis.

## 4. Memulihkan database

### 4.1 Data rusak atau terhapus, server masih jalan

Data dipulihkan ke database baru, lalu namanya ditukar. Yang rusak tetap disimpan sampai semuanya beres.

```bash
dc stop api jobs
dc exec backup ls /backups
dc exec backup python3 /usr/local/bin/db_backup.py --dir /backups restore /backups/<berkas>.dump --into tanami_pulih
dc exec postgres psql -U tanami -d postgres -c "ALTER DATABASE tanami RENAME TO tanami_rusak"
dc exec postgres psql -U tanami -d postgres -c "ALTER DATABASE tanami_pulih RENAME TO tanami"
dc up -d
curl http://127.0.0.1:8000/readyz
```

Coba login dan buka Beranda. Setelah yakin, hapus yang lama: `dc exec postgres dropdb -U tanami tanami_rusak`.

### 4.2 Database hilang atau pindah server

```bash
dc up -d --no-deps postgres backup      # di server baru, salin dulu berkas backup ke TANAMI_BACKUP_DIR
dc exec postgres dropdb -U tanami --if-exists tanami    # database kosong bawaan
dc exec backup python3 /usr/local/bin/db_backup.py --dir /backups restore /backups/<berkas>.dump --into tanami
dc up -d
```

`migrate` berjalan otomatis dan melengkapi skema bila backup berasal dari versi lama.

### 4.3 Membatalkan rilis (target ≤ 30 menit)

Migrasi wajib cocok dengan satu versi sebelumnya (TQA 11), jadi yang dikembalikan cukup kodenya:

```bash
git checkout <tag atau commit rilis sebelumnya>
dc build api && dc up -d --no-deps api jobs
```

Jangan jalankan `alembic downgrade` di produksi, karena kolom yang dihapus membawa datanya. Kalau migrasinya yang merusak data, pakai 4.1.

## 5. Kalau ada yang mati

Saat database atau Redis mati, API menjawab `503` dengan `Retry-After`, lalu pulih sendiri begitu keduanya hidup lagi. API tidak perlu di-restart.

| # | Yang mati | Yang dirasakan pengguna | Langkah |
|---|---|---|---|
| 5.1 | Postgres | Semua fitur 503 | `dc logs postgres`, periksa sisa disk (`df -h`), `dc restart postgres`. Data rusak: bagian 4 |
| 5.2 | Redis | Login dan semua fitur berakun 503 | `dc restart redis`. Sesi tersimpan di disk. Kalau volumenya hilang, semua orang cukup login ulang |
| 5.3 | Vision | Hanya scan yang 503, fitur lain normal | `dc logs vision`, `dc restart vision`. Kalau kewalahan: tambah CPU, turunkan `VISION_MAX_CONCURRENT_INFERENCE`, atau kembali ke versi model sebelumnya |
| 5.4 | BMKG | Cuaca memakai data terakhir bertanda lama; kebun yang belum pernah punya data mendapat 503 | Tunggu. Backend mencoba lagi tiap 5 menit per desa. Lebih dari sehari: periksa apakah alamat API BMKG berubah |
| 5.5 | FCM | Pengingat tetap ada di aplikasi, notifikasi tertunda | Dicoba ulang tiap jam selama 24 jam. Periksa kunci dengan `scripts/send_test_push.py` |
| 5.6 | S3/MinIO | Scan dan unggah foto 503 | `dc logs minio`, periksa kunci dan sisa kuota |
| 5.7 | Disk penuh | Postgres berhenti menulis | `docker system df`, bersihkan log dan image lama. Jangan hapus volume |

## 6. Kalau rahasia bocor

Ganti nilainya di `deploy.env`, lalu `dc up -d`.

| Rahasia | Cara mengganti | Akibatnya |
|---|---|---|
| `TANAMI_JWT_SECRET` | Buat nilai baru | Token lama langsung ditolak; aplikasi memperbaruinya sendiri lewat refresh token |
| Refresh token atau Redis | `dc exec redis redis-cli FLUSHDB` | Semua orang login ulang |
| `POSTGRES_PASSWORD` | `dc exec postgres psql -U tanami -c "ALTER USER tanami PASSWORD '...'"`, baru ganti `deploy.env` | Terputus beberapa detik |
| Kunci Firebase | Buat kunci baru di Firebase, **hapus yang lama** | Tidak terasa |
| Kunci S3 | Buat kunci baru di penyedia, hapus yang lama | Tautan foto lama mati; aplikasi mengambil yang baru |
| Akun staf | Turunkan perannya lewat dashboard admin | Berlaku di permintaan berikutnya |

Setelah itu cari jejak pemakaiannya di log, dan catat kejadiannya.

## 7. Catatan latihan

Hasil uji lengkap: [`uji-iterasi-6.md`](uji-iterasi-6.md).

| Tanggal | Latihan | Hasil |
|---|---|---|
| 30-12-2026 | `verify` pada backup di container | Semua tabel cocok, 6,7 detik |
| 30-12-2026 | Database dihapus, dipulihkan dari backup | Akun, tanaman, dan scan lama kembali. Pemulihan datanya 4,4 detik |
| 30-12-2026 | Langkah 4.1: 482 scan sengaja dihapus, lalu dipulihkan | Semua kembali, 33 detik dari API berhenti sampai siap |
| 30-12-2026 | Postgres lalu Redis dimatikan saat dipakai | Hanya 200 dan 503, pulih tanpa restart API |
