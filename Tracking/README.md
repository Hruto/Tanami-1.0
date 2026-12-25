# Tanami — Fitur Tracking (Estimasi Panen)

Modul perhitungan **umur tanaman, fase, dan perkiraan rentang panen** untuk mangga, jeruk, dan tomat di aplikasi Tanami.

Intinya **rumus** (rule engine R1–R17), bukan ML. Lapisan ML (Bayesian + survival) sifatnya opsional dan hanya mengganti *rentang dasar* kalau data panen nyata sudah cukup. Input yang dipakai **persis sama dengan `design.md`**, tanpa field input tambahan.

> Spesifikasi lengkap (rumus, arsitektur, pengaruh tiap input, sumber angka) ada di **[`design-tracking.md`](design-tracking.md)**.

---

## Cara kerja singkat

```
rentang akhir = rentang dasar  ->  x faktor suhu  ->  + hari penyakit  ->  potong di akhir masa produktif
                profil | bayes      BMKG harian /      (maks 60 hari)
                | survival          normal iklim
```

| Input user (design.md) | Output sistem |
|---|---|
| Varietas, jenis bibit | Jenis tanaman (otomatis), profil tumbuh, kode `MGA-001` / `JRK-001` / `TMT-001` |
| Tanggal tanam | Umur, fase (belum berbuah / berbuah), akhir masa produktif |
| Kebun (kelurahan) | Suhu BMKG → faktor suhu yang menggeser dan melebarkan rentang |
| Catat panen (tanggal, kg, kualitas) | Panen ke-n, `success_pct`, siklus baru, data latih ML |
| Konfirmasi penyakit dari scan | Keterlambatan panen (maks 60 hari/siklus) |
| Akhiri tracking | Status akhir (selesai / dihentikan / gagal panen) |
| *(otomatis)* | Notifikasi kalau rentang bergeser ≥ 2 hari |

Tanpa data cuaca dan tanpa data panen, hasilnya **sama persis** dengan design.md bagian 8.4.

---

## Isi folder

| File | Isi |
|---|---|
| `design-tracking.md` | Dokumen desain fitur tracking (v1.3) |
| `tracking_erd.mermaid` | ERD tabel-tabel tracking |
| `tracking_schema.sql` | DDL prototipe (SQLite) |
| `tracking_seed.sql` | Data referensi: profil tanaman, alias varietas, penyakit, settings |
| `harvest_estimate.py` | Rule engine R1–R17. Murni, tanpa dependensi |
| `harvest_ml.py` | Tahap 2 Bayesian hierarkis + fitur untuk model survival |
| `train_survival.py` | Training/evaluasi/ekspor XGBoost AFT (ada progress bar + checkpoint) |
| `tracking_job.py` | Job harian (`run`), data demo (`build`), skenario cuaca, `show` JSON |
| `test_harvest_estimate.py` | 20 uji rumus |
| `test_harvest_ml.py` | 9 uji lapisan ML |
| `requirements.txt` | Hanya untuk `train_survival.py` |

---

## Menjalankan

Butuh **Python 3.9+**. Semua modul kecuali `train_survival.py` cuma pakai pustaka standar.

### Tes

```bash
python test_harvest_estimate.py   # 20/20 uji lulus
python test_harvest_ml.py         # 9/9 uji lulus
```

### Database demo

```bash
python tracking_job.py build                       # bikin tanami_tracking.db + data demo (tanggal demo: 24 Nov 2026)
python tracking_job.py run                         # hitung estimasi semua tanaman
python tracking_job.py scenario --name cold_week   # simulasi cuaca dingin (atau: heat_wave)
python tracking_job.py run                         # hitung ulang -> muncul notifikasi pergeseran
python tracking_job.py show                        # tampilkan hasil sebagai JSON
```

Opsi: `--db <path>` (default `tanami_tracking.db`), `--today YYYY-MM-DD`.

### Training model survival (opsional)

```bash
pip install -r requirements.txt

# uji pipeline pakai data karangan
python train_survival.py --synthetic 3000 --out models/survival_test

# data asli (ditolak otomatis kalau panen < 300)
python train_survival.py --db tanami_tracking.db --out models/survival --today 2026-11-24
```

Training menyimpan checkpoint tiap 50 ronde dan otomatis lanjut dari checkpoint kalau terputus. Pakai `--fresh` untuk mulai dari nol. Model hasil data asli masuk status `shadow` dulu, belum langsung dipakai.

---

## Integrasi ke backend

- `harvest_estimate.py` dan `harvest_ml.py` bisa disalin apa adanya ke `app/services/`.
- `tracking_job.py` adalah **acuan logika** untuk `jobs/` dan `services/tracking.py`. Versi ini masih pakai SQLite, jadi perlu disesuaikan ke SQLAlchemy/Postgres.
- Migrasi baru yang disarankan, **`0011_tracking`**:
  - kolom suhu di `crop_profiles`
  - tabel `variety_aliases`, `weather_daily`, `harvest_estimates`, `ml_models`, `tracking_settings`
  - enum reminder `harvest_estimate_changed`
  - **tidak ada kolom input baru**

---

## Yang perlu diputuskan tim

Lihat `design-tracking.md`:
- **Bagian 2**: perbedaan dengan design.md (P1–P7). Semuanya cara hitung/output, bukan input.
- **Bagian 16**: keputusan terbuka. Yang paling penting: rumus `success_pct` untuk tanaman kelompok (contoh: bedengan 50 tomat panen 6 kg → 6000%).

---

## Catatan

- File `.py` saling import dan membaca `.sql` dari folder yang sama, jadi **jangan dipisah ke subfolder** tanpa menyesuaikan path.
- `tanami_tracking.db` dan hasil training (`models/`, `ckpt*.json`) tidak di-commit. Bikin ulang pakai perintah di atas.
