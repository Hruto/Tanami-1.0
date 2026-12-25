# Tanami - design-tracking.md (Fitur Tracking Tanaman, R1/R2)

Lampiran kontrak untuk satu fitur: **Tracking Tanaman**. Isinya input, output, arsitektur, rumus lengkap, pengaruh tiap input ke hasil, model data, API, pengingat, lapisan ML, dan pengujian untuk **mangga (`mango`), jeruk (`citrus`), tomat (`tomato`)**.

| | |
|---|---|
| Versi | **1.3** (pendamping `design.md` v2.5, termasuk migrasi `0010` yang menghapus `placement`) |
| Tanggal | 17 Desember 2026 |
| Prinsip versi ini | **Input persis sama dengan design.md.** Tidak ada bidang input baru. Semua yang ditambahkan dokumen ini adalah cara menghitung dan keluaran |
| Berkas | `harvest_estimate.py` (rumus R1-R17), `harvest_ml.py` (lapisan pembelajaran), `train_survival.py` (model Tahap 3), `tracking_job.py` (job harian + demo), `test_harvest_estimate.py` (20 uji), `test_harvest_ml.py` (9 uji), `tracking_schema.sql`, `tracking_seed.sql`, `tracking_erd.mermaid`, `tanami_tracking.db`, `requirements.txt` |
| Status nilai | **[USULAN]** titik awal, boleh diubah lewat PR. **[PERLU SUMBER]** wajib diberi rujukan sebelum rilis. **[ASUMSI]** belum bisa diverifikasi. **[PENYIMPANGAN]** berbeda dari design.md, perlu persetujuan (bagian 2) |

**Cara memakai dokumen ini**
- Bagian 9 (rumus), 11 (API), dan 20 (ML) adalah sumber kebenaran fitur tracking setelah disetujui satu orang frontend dan satu orang backend.
- Kode rumus **R1-R17** sama dengan komentar di `harvest_estimate.py`. Bila kode dan dokumen beda, perbaiki salah satunya; **29 uji** (bagian 14, 20.8) wajib lulus.
- Rujukan ke design.md ditulis "design 8.4".

---

## 0. Ringkasan satu halaman

| Pengguna memasukkan (design 10.5) | Sistem mengeluarkan |
|---|---|
| **Varietas** (teks bebas, mis. "Harum Manis") | **Jenis tanaman** diturunkan otomatis + kode `MGA-001` / `JRK-001` / `TMT-001` |
| **Jenis bibit** (okulasi/biji/lainnya) | Profil: kapan mulai berbuah, siklus panen, lama masa produktif |
| **Tanggal tanam** (+ tanggal mulai pembibitan) | **Umur**, **fase** (belum berbuah / masa berbuah), **akhir masa produktif** |
| **Kebun** (kelurahan) | Suhu BMKG harian -> **faktor suhu** yang menggeser dan melebarkan perkiraan |
| **Catat panen** (tanggal, kg, kualitas opsional) | **Panen ke-n**, **persen capaian**, **kualitas**; siklus baru dimulai; **data latih ML** |
| **Konfirmasi penyakit** dari scan | **Keterlambatan panen** (mis. +14 hari), maks 60 hari per siklus |
| **Jumlah**, jadwal irigasi, perawatan, foto | Pengingat; saran irigasi dari cuaca; fitur model survival |
| **Akhiri tracking** + alasan | **Status akhir** (Selesai / Dihentikan / Gagal panen) |
| (otomatis) cuaca atau data panen berubah | **Notifikasi** bila rentang bergeser >= 2 hari dari baseline |

**Metode dalam satu kalimat:** rentang dasar diambil dari **profil tanaman** atau **dipelajari dari panen nyata pengguna**, lalu digeser dan dilebarkan oleh **suhu**, lalu ditambah **keterlambatan penyakit**, lalu dipotong di akhir masa produktif.

```
rentang akhir = rentang dasar            ->  x faktor suhu                  ->  + hari penyakit  ->  potong productive_until
                profil | bayes | survival      BMKG / normal iklim kelurahan       (design 8.5)
                (8.4 | bagian 20)              (bagian 9.6-9.9)
```

Tanpa data cuaca dan tanpa data panen, hasilnya **sama persis** dengan design 8.4.

---

## 1. Tujuan, cakupan, prinsip

### 1.1 Tujuan
1. **"Kapan kira-kira panen?"** sebagai rentang tanggal dan "X-Y hari lagi".
2. **"Kenapa perkiraannya berubah?"** (cuaca, penyakit, data panen baru).
3. **"Bagaimana hasil panen saya?"** (persen capaian dan kualitas per catatan panen; status akhir per tanaman).

### 1.2 Cakupan
Umur, fase, perkiraan panen pertama dan berikutnya, faktor suhu, keterlambatan penyakit, lapisan ML untuk rentang dasar, panen bertahap, kualitas panen, irigasi dan saran irigasi, pengingat, notifikasi perubahan perkiraan, mengakhiri tracking, Riwayat Tanaman.

**Di luar cakupan:** model scan penyakit (R3, hanya antarmukanya), forum, prediksi berat panen, dosis, sensor IoT, pencocokan bulan musim per daerah (design #13).

### 1.3 Prinsip
1. **Input = design.md.** Tidak ada bidang input baru; data tambahan hanya diturunkan dari data yang sudah ada.
2. **Rentang, bukan tanggal.** Selalu dengan kata "perkiraan".
3. **Backend menghitung, frontend menampilkan** (design 1 prinsip 6).
4. **Hanya suhu yang menggeser tanggal.** Hujan, kelembapan, dan irigasi dipakai untuk pengingat dan saran; belum ada data yang mendukung angka pengaruhnya ke tanggal.
5. **Belajar hanya dari panen yang benar-benar terjadi.** Perkiraan sistem tidak pernah dipakai sebagai label.
6. **Pengguna mengonfirmasi, sistem tidak memvonis** (design 1 prinsip 8).
7. **Setiap perubahan bisa dijelaskan**: rentang selalu dipecah jadi dasar (+ metodenya) + geser cuaca + hari penyakit.
8. **Angka ada di tabel, bukan di kode**, kecuali konstanta yang memang ditulis sebagai konstanta di design.md (`EXPECTED_YIELD_KG`).

---

## 2. Perbedaan dengan design.md v2.5 [PENYIMPANGAN]

Semua perbedaan ada di **cara menghitung dan keluaran**. Input tidak berubah.

| # | Di design.md | Di dokumen ini | Alasan | Pemilik keputusan |
|---|---|---|---|---|
| P1 | 8.4 perkiraan murni profil; 12.2/12.5 cuaca hanya pengingat, rule engine bukan ML | **Faktor suhu** BMKG menggeser dan melebarkan rentang (9.6-9.9). Hari tanpa BMKG memakai **rata-rata cuaca kelurahan yang tersimpan** (R7b) | Perkiraan ikut berubah saat cuaca berubah | PM + Backend |
| P2 | 8.4 rentang dasar selalu dari profil | Rentang dasar bisa **dipelajari dari panen nyata**: Bayesian hierarkis, lalu model survival (bagian 20) | Perkiraan makin akurat seiring data | PM + Backend + ML |
| P3 | 8.2 `reminder_type` | Nilai baru `harvest_estimate_changed` | Notifikasi perubahan perkiraan | Frontend + Backend |
| P4 | 9.2 tidak ada riwayat perkiraan | Tabel `harvest_estimates` (snapshot + baseline) dan `ml_models` (registry model Tahap 3) | Pembanding notifikasi; grafik perkiraan vs realisasi (`/stats`); aktivasi model | Backend |
| P5 | 9.2 `crop_profiles` | Kolom parameter suhu: `tbase_c`, `tupper_c`, `tmax_ref_c`, `tmin_ref_c`, `thermal_sensitivity` | Parameter rumus harus bisa disunting ahli | Backend + Ahli |
| P6 | 10.5 "`commodity_code` diturunkan dari `variety`", caranya tidak ditulis | Tabel `variety_aliases` + urutan pencocokan (R2); gagal -> `400 unknown_variety` | Aturan turunan harus tertulis | Backend |
| P7 | 10.5 `next_harvest` | Kunci lama tetap; kunci baru `weather{}`, `status`, `window_method`, `progress_pct`, `notes[]`. Endpoint baca baru `GET /plants/{id}/harvest-estimates`; endpoint admin `ml-models` | Kompatibel mundur | Frontend + Backend |

**Hal yang tidak konsisten di dalam design.md sendiri, dan pilihan dokumen ini:**

| Hal | Isi design.md | Dipakai di sini | Alasan |
|---|---|---|---|
| Umur | 8.2: dari `planted_at`; 9.2: `nursery_started_at` "dasar umur" | **`planted_at`** (8.2, 8.4) | Bagian 8 adalah sumber kebenaran |
| Jenis tanaman | 5.2: pengguna memilih jenis; 10.5: `commodity_code` ditolak, diturunkan dari `variety` | **Diturunkan dari `variety`** (10.5) | Bagian 10 adalah sumber kebenaran |
| `success_pct` untuk kelompok | 9.2: `kg / EXPECTED_YIELD_KG[commodity]`, tanpa `quantity` | **Persis design 9.2** | Mengikuti design. Catatan: untuk tanaman kelompok (bedengan 50 tomat) persen jadi sangat besar; perlu keputusan tim (bagian 16 #2) |

---

## 3. Istilah dan notasi

| Simbol | Arti |
|---|---|
| `T` | Hari ini, tanggal lokal `Asia/Jakarta` |
| `m'` | Bibit efektif: `other` diganti default jenisnya (mangga/jeruk `grafted`, tomat `seed`) |
| `cycle_start` | Panen terakhir; bila belum pernah panen = `planted_at` (design 8.4) |
| `A`, `B` | Hari-standar dari `cycle_start` ke awal/akhir jendela panen |
| Hari-standar | Satu hari dengan suhu sama dengan hari acuan profil. Hari lebih hangat = lebih dari 1 hari-standar |
| `g` | Derajat-hari (GDD) satu hari |
| `Tbase`, `Tupper` | Suhu dasar dan batas atas perkembangan |
| `Tmax_ref`, `Tmin_ref` | Hari acuan profil, default 32/23 °C [USULAN] |
| `q_d`, `r_d` | Laju mentah dan laju setelah kepekaan suhu `k` |
| `E` | Perkembangan yang sudah dilalui (Σ `r_d`) |
| `r̄`, `δ` | Laju rata-rata 28 hari (dijepit 0,75-1,25) dan toleransi (0-30%) |
| `D` | Hari keterlambatan penyakit di siklus ini, maks 60 |
| Normal iklim | Rata-rata Tmax/Tmin semua hari BMKG valid yang tersimpan untuk kelurahan itu |
| Baseline | Snapshot perkiraan pembanding untuk notifikasi |
| `window_method` | Sumber `A`, `B`: `profile`, `bayes`, `survival` |

---

## 4. Input (persis design.md)

### 4.1 Peta input per layar

| Layar | Input (design 10.5) | Endpoint | Offline? |
|---|---|---|---|
| S03 Tambah Kebun | `name`, `adm4_code`, `lat`?, `lon`?, `area_m2`? | `POST /farms` | Tidak |
| S06 Tambah/Ubah Tanaman | `label`, `variety`, `nursery_started_at`, `planted_at`?, `planting_material`?, `quantity`?, `irrigation_schedule`?, `photo`? | `POST /farms/{id}/plants[/with-photo]`, `PATCH /plants/{id}` | Tidak (design 14) |
| S10 Catat Panen | `harvested_at`?, `quantity_kg`?, `quality`?, `note`? | `POST /plants/{id}/harvests`, `PATCH/DELETE .../harvests/{id}` | Ya, diantre |
| S15 Hasil Scan | Konfirmasi penyakit | `POST /scans/{id}/confirm-disease` | Tidak |
| S11 Penyakit Tanaman Ini | `{ "status": "resolved" }` | `PATCH /disease-episodes/{id}` | Tidak |
| S08 Perawatan dan Irigasi | `action`, `note`?, `performed_at`?; `schedule`, `reason`? | `POST /plants/{id}/care-logs`, `PATCH /plants/{id}/irrigation` | Perawatan ya |
| S12 Akhiri Tracking | `reason`, `disease_codes`?, `cause_note`?, `note`? | `POST /plants/{id}/end` | Tidak |
| S22 Pengaturan | `photo_reminder_days`, `monitoring_reminder_days`, jam tenang | `PATCH /users/me/notification-settings` | Tidak |

### 4.2 Tambah tanaman: validasi dan pemakaian

| Bidang | Wajib | Default | Validasi | Dipakai di |
|---|---|---|---|---|
| `variety` | ya | - | 1-60 karakter; harus bisa dipetakan (R2) | R2 (jenis) |
| `label` | ya | - | 1-60 karakter | Tampilan |
| `nursery_started_at` | ya | - | tidak di masa depan | Disimpan dan ditampilkan; tidak dipakai rumus (design 8.2 memakai `planted_at`) |
| `planted_at` | tidak | `= nursery_started_at` | tidak di masa depan, `>= nursery_started_at` | R4 umur, R6 titik nol, `productive_until` |
| `planting_material` | tidak | default jenis | `grafted`, `seed`, `other` | R3 |
| `quantity` | tidak | 1 | `>= 1` | Tampilan; fitur model survival |
| `irrigation_schedule` | tidak | `every_3_5_days` | enum design 8.2 | R16 |
| `photo` | tidak | - | JPEG/PNG/WebP, dicek dari isi | `cover_photo_url` |

Setelah tersimpan: (1) jenis dari varietas (R2), (2) kode (R1), (3) profil (R3), (4) `productive_until` disimpan (R4), (5) ditolak bila `T >= productive_until`, (6) perkiraan pertama dihitung dan disimpan sebagai baseline.

**Pohon yang sudah pernah panen** (design 5.2 langkah 6): layar berikutnya menawarkan "Sudah pernah panen? Catat panen terakhir". Ini memakai `POST /plants/{id}/harvests` biasa.

### 4.3 Catat panen
`harvested_at` default hari ini; `planted_at <= harvested_at <= T`, dan tidak sebelum panen sebelumnya (R14). `quality` diisi pengguna menang; bila kosong dihitung dari `success_pct`. Setelah tersimpan: `sequence` = panen ke-n, `cycle_start` pindah, perkiraan dihitung ulang dan jadi baseline baru (tanpa notifikasi). Tomat dianjurkan satu catatan per minggu (design 8.3).

### 4.4 Data turunan (bukan input pengguna)

| Data | Sumber | Dipakai di |
|---|---|---|
| Prakiraan BMKG 3 hari per 3 jam (`t`, `hu`, `tp`, `analysis_date`) | BMKG Prakiraan Cuaca Terbuka per `adm4_code` | R17 -> R7-R9, R16, pengingat cuaca |
| Normal iklim kelurahan | Rata-rata hari BMKG yang tersimpan (R7b) | Hari tanpa BMKG; data latih ML |
| Tanggal daftar tanaman | `plants.created_at` | Menentukan apakah panen ke-1 adalah panen pertama pohon itu (20.2) |
| Profil, varietas, penyakit, pengaturan | Tabel referensi | Semua rumus |

BMKG hanya memberi prakiraan, bukan pengamatan. Riwayat dibangun dari prakiraan yang tersimpan (analysis_date terbaru menang). Satuan `tp` dianggap mm per 3 jam [ASUMSI].

---

## 5. Output

### 5.1 Daftar output

| Output | Tampil di | Rumus | Kapan dihitung |
|---|---|---|---|
| Kode tanaman | Semua kartu | R1 | Saat dibuat |
| Jenis tanaman | S06, Kartu Tanaman | R2 | Saat dibuat/diubah |
| Umur (`age_days`) | S07, Kartu Tanaman | R4 | Saat dibaca |
| Fase | S07, Timeline Fase | R5 | Saat dibaca |
| Akhir masa produktif | S07 | R4 | Saat dibuat/diubah |
| **Perkiraan panen** (`next_harvest`) | S07, Kartu Perkiraan Panen, Beranda | R6-R11 + bagian 20 | Saat dibaca + job |
| Persen menuju panen | S07, `/progress` | R12 | Saat dibaca |
| Notifikasi perubahan | Beranda, push | R13 | Job |
| Panen ke-n, persen capaian, kualitas | S10, S17 | R14 | Saat panen dicatat/diubah |
| Status akhir | Riwayat Tanaman | R15 | Saat diakhiri |
| Siram berikutnya, saran irigasi | S07, S08 | R16 | Saat dibaca |
| Riwayat perkiraan | S09 grafik | `harvest_estimates` | Saat berubah |

### 5.2 Objek `next_harvest`

| Kunci | Arti | Baru? |
|---|---|---|
| `base_start`, `base_end` | Rentang dasar (profil, bayes, atau survival) | lama |
| `window_method` | `profile` / `bayes` / `survival` | baru |
| `weather.used` | Faktor suhu dari BMKG dipakai? (`false` bila data < 7 hari) | baru |
| `weather.shift_start_days`, `shift_end_days` | Geser karena suhu (+ mundur, - maju) | baru |
| `weather.rate`, `weather.tolerance` | `r̄` dan `δ` | baru |
| `weather.days_used`, `forecast_days_used` | Jumlah hari cuaca yang dipakai | baru |
| `delay_days`, `delays[]` | Keterlambatan penyakit (design 8.5) | lama |
| `start`, `end` | Rentang akhir yang ditampilkan | lama |
| `is_overdue`, `is_estimate` | Seperti design 8.4 | lama |
| `status` | `estimated`, `harvest_window`, `overdue`, `productive_ending` | baru |
| `progress_pct` | 0-100, menuju awal jendela | baru |
| `notes[]` | Penjelasan siap tampil | baru |

`next_harvest = null` bila tanaman diakhiri atau `start > productive_until`.

| `status` | Syarat | Teks UI |
|---|---|---|
| `estimated` | `T < start` | "Perkiraan panen **19 Nov - 28 Jan**, sekitar 11-81 hari lagi" |
| `harvest_window` | `start <= T <= end` | "Sudah masuk perkiraan masa panen (sampai 28 Jan). Sudah panen? Catat panen" |
| `overdue` | `T > end` | "Perkiraan sudah lewat. Sudah panen? Catat panen Anda" |
| `productive_ending` | `start > productive_until` | "Masa produktif hampir habis" |

---

## 6. Arsitektur

### 6.1 Komponen

```mermaid
flowchart LR
  subgraph Mobile["mobile/ (Flutter)"]
    UI[Layar S06/S07/S10/S12/S16] --> Cache[(Cache lokal + antrean)]
  end
  UI -- REST /api/v1 --> API
  subgraph Backend["tanami-backend"]
    API[api/v1/farms.py<br/>plants, harvests, episodes] --> TS[services/tracking.py]
    TS --> HE[services/harvest_estimate.py<br/>R1-R17 murni]
    TS --> HM[services/harvest_ml.py<br/>Tahap 2-3]
    TS --> DE[services/disease_episode.py<br/>design 8.5]
    TS --> DB[(Postgres)]
    JOBS[jobs/scheduler.py] --> WX[services/weather.py]
    WX --> BMKG[providers/bmkg.py]
    JOBS --> TJ[jobs/tracking_job.py<br/>fit_ml, estimate_and_notify,<br/>care_reminders, complete_productive_period]
    TJ --> HE
    TJ --> HM
    TJ --> DB
    TJ --> PUSH[providers/push.py FCM]
    TRAIN[train_survival.py<br/>offline / terjadwal] --> DB
    TRAIN --> MS[(models/survival)]
    HM --> MS
  end
  BMKG -. HTTPS 2x sehari .-> EXT[api.bmkg.go.id]
  ADMIN[tanami-admin] -- crop-profiles, diseases, ml-models --> API
```

| Lapisan | Tanggung jawab | Tidak boleh |
|---|---|---|
| `harvest_estimate.py` | Rumus R1-R17 | Menyentuh DB, jam sistem, jaringan |
| `harvest_ml.py` | Observasi, Bayesian, fitur survival | Menyentuh DB |
| `services/tracking.py` | Baca data, panggil rumus/ML, tulis hasil, validasi | Menulis rumus sendiri |
| `jobs/tracking_job.py` | Hitung semua tanaman aktif, snapshot, pengingat | Mengubah data pengguna selain auto-end |
| `train_survival.py` | Latih/evaluasi/ekspor model Tahap 3 | Mengaktifkan model sendiri |
| Frontend | Menampilkan `next_harvest`, `notes`, warna status | Menghitung umur, fase, rentang, kualitas |

`today` selalu parameter (zona `Asia/Jakarta`), tidak dibaca di dalam rumus.

### 6.2 Alur: tambah tanaman

```mermaid
sequenceDiagram
  participant U as Pengguna
  participant A as API
  participant S as tracking service
  participant H as harvest_estimate + harvest_ml
  participant DB
  U->>A: POST /farms/{id}/plants {label, variety, nursery_started_at, planted_at, ...}
  A->>S: create_plant
  S->>DB: baca variety_aliases, crop_profiles
  S->>H: R2 jenis, R3 profil, R4 productive_until
  alt T >= productive_until
    S-->>A: 400 validation_error {code: past_productive_period}
  else
    S->>DB: INSERT plants (kode R1)
    S->>H: rentang dasar (bayes bila ada data kelompok) + R6-R12
    S->>DB: INSERT harvest_estimates (is_baseline=1, trigger=first)
    A-->>U: 201 {data: plant + next_harvest}
  end
```

### 6.3 Alur: catat panen

```mermaid
sequenceDiagram
  participant U as Pengguna
  participant A as API
  participant S as tracking service
  participant H as harvest_estimate + harvest_ml
  participant DB
  U->>A: POST /plants/{id}/harvests {harvested_at, quantity_kg, quality?}
  A->>S: record_harvest
  S->>H: validate_harvest_date, success_pct, quality_from_pct (R14)
  S->>DB: INSERT harvest_records (sequence = n)
  S->>H: estimate (cycle_start = harvested_at)
  S->>DB: INSERT harvest_estimates (baseline, trigger=user_action)
  A-->>U: 201 {sequence, success_pct, quality_label, next_harvest}
  Note over DB: catatan ini ikut jadi data latih pada fit_ml berikutnya
```

### 6.4 Alur: job harian

```mermaid
sequenceDiagram
  participant J as Scheduler
  participant W as weather service
  participant T as tracking_job
  participant H as harvest_estimate + harvest_ml
  participant DB
  participant P as FCM
  J->>W: 06:00 & 18:00 fetch_weather (per adm4 yang punya tanaman)
  W->>DB: upsert weather_snapshots, lalu R17 -> weather_daily
  J->>T: 00:20 complete_productive_period
  J->>T: 06:20 & 18:20 fit_ml + estimate_and_notify
  T->>H: fit_ml: observasi dari SEMUA tanaman -> posterior kelompok
  loop tiap tanaman aktif
    T->>H: rentang dasar + estimate
    T->>DB: bandingkan baseline (R13)
    opt geser >= 2 hari
      T->>DB: harvest_estimates (baseline) + reminders(harvest_estimate_changed)
    end
  end
  J->>T: 06:30 care_reminders
  J->>P: :05 tiap jam dispatch_pushes
```

`estimate_and_notify` (06:20, 18:20) ditambahkan ke design 12.3; job lain tidak berubah.

### 6.5 Kapan perkiraan dihitung ulang

| Pemicu | Snapshot? | Baseline baru? | Notifikasi? |
|---|---|---|---|
| `GET /plants/{id}` | tidak | - | tidak |
| Tanaman dibuat | ya | ya (`first`) | tidak |
| Panen dicatat/diubah/dihapus | ya | ya (`user_action`) | tidak |
| Episode dibuka/ditutup | ya | ya (`user_action`) | tidak |
| `planted_at` atau bibit diubah | ya | ya (`user_action`) | tidak |
| Profil/penyakit disunting ahli | bila berubah | bila geser >= 2 | ya |
| Cuaca baru atau data panen tanaman lain (job) | bila berubah | bila geser >= 2 | ya |

---

## 7. Alur data cuaca

```
BMKG JSON (per adm4, 3 hari x 8 slot)
  -> weather_snapshots  (arsip design 12.2; 1 baris per slot; analysis_date terbaru menang)
  -> R17 weather_daily  (tmax, tmin, tmean, rain_mm, hu_mean, slot_count, is_valid)
  -> R7b normal iklim kelurahan (rata-rata semua hari valid)
  -> R7 laju harian r_d -> R8 r̄ & δ -> R9 rentang
```

| Field BMKG | Dipakai untuk |
|---|---|
| `t` | Rumus tanggal (R7), normal iklim |
| `hu` | Pengingat `fungal_risk` |
| `tp` | Saran irigasi (R16), `heavy_rain_harvest` |
| `tcc`, `ws`, `weather_desc` | Panel cuaca, `heavy_rain_harvest` |
| `local_datetime`, `utc_datetime`, `analysis_date` | Tanggal lokal dan versi prakiraan |

---

## 8. Model data (ringkas)

DDL di `tracking_schema.sql` (SQLite, nama kolom sama dengan backend). Diagram di `tracking_erd.mermaid`.

| Tabel | Satu baris = | Catatan |
|---|---|---|
| `users`, `farms`, `plants`, `harvest_records`, `care_logs`, `irrigation_changes`, `plant_photos`, `scans`, `disease_episodes`, `diseases`, `reminders` | sama dengan design 9.2 | `farms` dan `plants` **tanpa `placement`** (migrasi 0010) |
| `crop_profiles` | Satu (jenis, bibit) | design 9.2 + kolom suhu (P5) |
| `variety_aliases` | Satu alias varietas | **baru** (P6) |
| `weather_snapshots` | Satu slot 3 jam per kelurahan | arsip BMKG (design 12.2) |
| `weather_daily` | Satu hari per kelurahan | turunan `weather_snapshots` |
| `harvest_estimates` | Satu snapshot perkiraan | **baru** (P4), termasuk `window_method` |
| `ml_models` | Satu model Tahap 3 | **baru** (P4) |
| `tracking_settings` | Satu ambang | **baru** (bisa jadi konfigurasi) |

Nilai turunan (`lifecycle_phase`, `next_harvest`, `harvest_count`, `age_days`) tidak disimpan (design 9.2).

**Seed profil** (design 8.3 + parameter suhu):

| Jenis | Bibit | Mulai berbuah | Siklus | Produktif | Tbase | Tupper | `k` |
|---|---|---|---|---|---|---|---|
| mango | grafted | 1095-1460 | 330-400 | 40 th | 13 | 32 | 0,3 |
| mango | seed | 1825-2920 | 330-400 | 40 th | 13 | 32 | 0,3 |
| citrus | grafted | 730-1095 | 150-210 | 20 th | 13 | - | 1,0 |
| citrus | seed | 1825-2555 | 150-210 | 20 th | 13 | - | 1,0 |
| tomato | seed | 90-120 | 7-10 | 1 th | 10 | 30 | 1,0 |
| tomato | grafted | 80-110 | 7-10 | 1 th | 10 | 30 | 1,0 |

**`EXPECTED_YIELD_KG`** (konstanta design 9.2, di `harvest_estimate.py`): mangga **30**, jeruk **45**, tomat **0,1** kg per catatan panen.

**Status sumber angka** (rujukan lengkap di bagian 19):

| Angka | Nilai | Status | Dasar |
|---|---|---|---|
| Suhu mangga | Tbase 13 °C, Tupper 32 °C | Bersumber | Studi mangga tropis (Pará, Brasil): 13/32 °C, bunga-panen 110-112 hari [S1]; pembanding Australia 12/32 °C [S2] |
| `k` mangga | 0,3 | Diturunkan | 111 hari bunga-panen [S1] / sekitar 365 hari siklus |
| Suhu dasar jeruk | 13 °C | Bersumber | Pertumbuhan jeruk sangat kecil di bawah 13 °C [S3] |
| `k` jeruk | 1,0 | Diturunkan | Tunas-panen 200-226 hari [S4] > jeda panen 150-210 hari |
| Suhu tomat | 10/30 °C | Bersumber | Derajat-hari >10 °C; melambat bila Tmax > 30 °C [S5] |
| `EXPECTED_YIELD_KG` mangga | 30 kg | Bersumber (data daerah) | NTT 2022-2024: 25,1 / 25,5 / 41,4 kg/pohon [S6] |
| `EXPECTED_YIELD_KG` jeruk | 45 kg | Diturunkan | 95 kg/pohon/tahun (BPS-ATAP 2021) [S7] / sekitar 2 panen |
| `EXPECTED_YIELD_KG` tomat | 0,1 kg | Diturunkan, ada [ASUMSI] | 18,5 t/ha [S8], 7 kali petik [S9], kepadatan 25.000 tanaman/ha [ASUMSI] |
| Mulai berbuah jeruk okulasi | 730-1095 hari | Cocok | Siam mulai berproduksi sekitar 3 tahun [S10] |
| Mulai berbuah tomat | 90-120 hari dari tanam | Sebagian | Jurnal: panen mulai 70-90 HST [S9]; angka design 8.3 dipakai apa adanya |
| Mulai berbuah mangga okulasi, siklus, masa produktif | design 8.3 | [PERLU SUMBER] | Belum ada sumber primer |
| Hari mundur penyakit | design 11.5 | [PERLU SUMBER] | Tidak ada jurnal yang memetakannya; tugas ahli |
| Hari acuan 32/23 °C; batas kualitas 20/70/100% | | [USULAN] | Keputusan desain |

---

## 9. Rumus

### 9.1 R1 - Kode tanaman
```
code = PREFIX[commodity] + "-" + zero_pad(seq, 3)       PREFIX = {mango: MGA, citrus: JRK, tomato: TMT}
seq  = users.plant_code_seq[commodity] + 1               (per pengguna, tidak pernah dipakai ulang)
```

### 9.2 R2 - Jenis tanaman dari varietas (design 10.5)
```
n = normalize(variety)                                   # huruf kecil, tanpa tanda baca
1. n ada persis di variety_aliases                       -> jenis
2. alias TERPANJANG yang muncul sebagai kata utuh di n   -> jenis
3. tepat satu kata kunci jenis ("mangga", "jeruk", "lemon", "tomat", ...) -> jenis
4. selain itu -> 400 validation_error {code: "unknown_variety"}
```
"Harum Manis" -> mangga; "Jeruk Siam Pontianak super" -> jeruk; "tomat cherry" -> tomat; "durian" -> 400. Varietas hanya menentukan jenis; semua varietas satu jenis memakai profil yang sama.

### 9.3 R3 - Pilih profil
`profile = crop_profiles[commodity, m']`, dengan `other` -> default jenis.

### 9.4 R4 - Umur dan akhir masa produktif (design 8.2)
```
age_days         = min(T, ended_on) - planted_at
productive_until = planted_at + productive_years   (tahun kalender; 29 Feb -> 28 Feb)
```
`productive_until` disimpan; perubahan `productive_years` oleh ahli tidak mengubah tanaman lama (design 10.10).

### 9.5 R5 - Fase (design 8.4)
```
productive bila harvest_count > 0  ATAU  (T - planted_at) >= first_harvest_min_days
juvenile   selain itu
```

### 9.6 R6 - Rentang dasar (design 8.4)
```
belum pernah panen:  cycle_start = planted_at,    A = first_harvest_min_days,  B = first_harvest_max_days
sudah pernah panen:  cycle_start = last_harvest,  A = harvest_cycle_min_days,  B = harvest_cycle_max_days
base_start = cycle_start + A,   base_end = cycle_start + B
```
Bila lapisan ML punya data (bagian 20), `A` dan `B` diganti rentang hasil belajar dan `window_method` berubah.

Contoh design 8.5: mangga okulasi, panen terakhir 10 Des 2025 -> **5 Nov 2026 - 14 Jan 2027**.

### 9.7 R7 - Laju suhu harian
```
g(Tmax, Tmin) = max(0, (min(Tmax, Tupper) + Tmin) / 2 - Tbase)       # Tupper kosong = tanpa batas
g_ref         = g(Tmax_ref, Tmin_ref)                               # 32/23 C [USULAN]
q_d           = g(Tmax_d, Tmin_d) / g_ref
r_d           = 1 + k (q_d - 1)
```

| Jenis | g_ref | Contoh hari | g | q | r |
|---|---|---|---|---|---|
| Mangga (13/32, k 0,3) | **14,5** | 28/19 (kebun sejuk) | 10,5 | 0,724 | **0,917** |
| Jeruk (13/-, k 1) | **14,5** | 27/18 | 9,5 | 0,655 | **0,655** (dijepit di R8) |
| Tomat (10/30, k 1) | **16,5** | 35/26 (panas) | 18 | 1,091 | **1,091** |

**Kenapa `k`?** Mangga berbunga mengikuti kemarau, bukan akumulasi panas. Dari siklus sekitar 365 hari, hanya 110-112 hari (bunga sampai panen) yang jelas digerakkan suhu [S1], jadi `k = min(1, hari perkembangan buah / panjang siklus)`: mangga 111/365 ≈ 0,3; jeruk 200-226/180 > 1 -> 1; tomat 1.

**Kenapa `Tupper`?** Di atas suhu itu tanaman tidak tumbuh lebih cepat. Stres panas tidak dimodelkan; hanya memicu `heat_stress`.

### 9.8 R7b - Normal iklim kelurahan
```
normal = rata-rata Tmax dan Tmin semua hari weather_daily yang valid untuk adm4 kebun
         (dibuat bila hari valid >= 14 [USULAN]; bila kurang, normal = tidak ada)
r_normal = clamp(r(normal), 0,75, 1,25)
```
Dipakai untuk hari tanpa data BMKG: hari sebelum aplikasi mulai menyimpan prakiraan, dan masa depan bila data 28 hari terakhir < 7 hari. Tanpa normal, hari itu dianggap hari acuan (`r = 1`). Tidak butuh input baru.

### 9.9 R8 - Laju rata-rata dan toleransi
```
r28 = rata-rata r_d hari valid di [T-28, T-1],  n28 = jumlahnya
r7  = rata-rata r_d hari valid di [T-7,  T-1]
bila n28 >= 7:  r̄ = clamp(r28, 0,75, 1,25);  δ = clamp(|r7 - r28| / r28, 0, 0,30)
selain itu:     r̄ = r_normal (atau 1);  δ = 0
```

### 9.10 R9 - Rentang setelah cuaca
```
E        = Σ r_d dari cycle_start sampai T-1      (r_d: BMKG valid > normal > 1)
r_fut(d) = r_d prakiraan BMKG untuk T, T+1, T+2; selanjutnya r̄
n_start  = n terkecil dengan Σ_{i<n} r_fut(T+i)(1+δ) >= A - E
n_end    = n terkecil dengan Σ_{i<n} r_fut(T+i)(1-δ) >= B - E
w_start  = T + n_start   (bila E sudah >= A: tanggal saat Σ r_d melewati A)
w_end    = T + n_end     (bila E sudah >= B: tanggal saat Σ r_d melewati B)
weather.shift_start_days = w_start - base_start,  weather.shift_end_days = w_end - base_end
```
Cuaca labil melebarkan rentang ke dua arah; pelebaran mengecil saat mendekati panen. Bila semua `r_d = 1`, hasil = rentang dasar (uji T01, T05).

### 9.11 R10 - Keterlambatan penyakit (design 8.5)
```
episode dihitung bila opened_at <= T dan (resolved_at kosong atau resolved_at >= cycle_start)
D = min(Σ delay_days episode yang dihitung, 60)
pratinjau = 0 bila penyakit itu sudah dihitung; selain itu min(harvest_delay_days, 60 - D)
```

### 9.12 R11 - Rentang akhir
```
start = w_start + D,   end = w_end + D
start > productive_until -> next_harvest = null (productive_ending)
end   > productive_until -> end = productive_until
status: overdue bila T > end; harvest_window bila start <= T <= end; estimated bila T < start
```

### 9.13 R12 - Persen menuju panen
`progress_pct = floor(min(100, 100 · E / (A + D)))`

### 9.14 R13 - Deteksi perubahan dan notifikasi
```
baseline = snapshot terakhir is_baseline = 1;  baru = (cycle_start, start, end)
1. belum ada baseline, cycle_start berubah, atau aksi pengguna -> baseline baru, tanpa notifikasi
2. |Δstart| >= 2 atau |Δend| >= 2 dibanding baseline          -> baseline baru + harvest_estimate_changed
3. selain itu                                                 -> tanpa notifikasi
```
Pembanding = baseline, jadi geser 1 hari berturut-turut tetap terdeteksi (uji T13). Sebab di pesan: "cuaca", "penyakit", atau "data panen baru". Dedupe `harvest_estimate_changed:<plant>:<tanggal>`.

### 9.15 R14 - Panen: nomor, persen capaian, kualitas (design 9.2)
```
validasi:     planted_at <= harvested_at <= T, dan >= panen sebelumnya
sequence:     urutan tanggal; dihitung ulang bila catatan diubah/dihapus
success_pct = round(100 · quantity_kg / EXPECTED_YIELD_KG[commodity], 1)     (kosong bila kg kosong)
quality (bila tidak diisi): < 20 gagal | 20-<70 kurang_optimal | 70-100 normal | > 100 panen_raya
```

| Contoh | Harapan | kg | % | Kualitas |
|---|---|---|---|---|
| Pohon mangga | 30 | 26 | 86,7 | Panen Normal |
| Pohon jeruk | 45 | 40 | 88,9 | Panen Normal |
| Tomat, satu catatan mingguan | 0,1 | 0,08 | 80,0 | Panen Normal |

Pohon muda dan tanaman kelompok akan terlihat ekstrem karena harapan tidak memperhitungkan umur dan `quantity` (sesuai rumus design 9.2; lihat bagian 16 #2). Pilihan kualitas dari pengguna selalu menang.

### 9.16 R15 - Status akhir (design 8.6)
```
completed   bila end_reason = productive_period_over
ended_early bila alasan lain dan harvest_count >= 1
failed      bila alasan lain dan harvest_count = 0
```
Validasi `POST /plants/{id}/end`: `system_only_reason`, `disease_not_for_commodity`, `disease_or_note_required`, `note_required`, `plant_ended`. Efek: episode open ditutup (`tracking_ended`), pengingat unread -> dismissed, `next_harvest = null`. Auto-end job 00:20 saat `T >= productive_until`.

### 9.17 R16 - Irigasi
```
interval         = {daily: 1, every_3_5_days: 3, weekly: 7, never: -}
next_watering_on = watering terakhir (atau tanggal dibuat) + interval;  pengingat bila <= T
```
Saran (`GET /plants/{id}/irrigation-advice`):

| Kondisi | `action` | `weather_used` |
|---|---|---|
| Tidak ada data cuaca | `keep` | false |
| Hujan 24 jam >= 5 mm | `skip_today` | true |
| Tmax 24 jam >= 33 °C dan hujan < 1 mm | `increase` (naik satu tingkat jadwal) | true |
| Selain itu | `keep` | true |

Irigasi tidak menggeser tanggal panen: belum ada data yang mengaitkan frekuensi siram dengan jumlah hari panen.

### 9.18 R17 - Ringkasan BMKG harian
```
per (adm4, tanggal lokal), dari slot analysis_date terbaru:
tmax = max(t), tmin = min(t), tmean = rata-rata(t), rain_mm = Σ tp, hu_mean = rata-rata(hu)
is_valid = slot_count >= 6
```

### 9.19 Contoh lengkap (tomat)
Bedengan tomat Servo F1, bibit `seed`, **tanam 5 Agt 2026**. Hari ini **20 Okt 2026**. Cuaca 32/23 °C (acuan), kecuali **7 hari terakhir dan 3 hari prakiraan 27/21 °C**. Busuk daun dikonfirmasi 15 Okt (7 hari). Belum ada data panen tomat lain (`window_method = profile`).

| Langkah | Hitungan | Hasil |
|---|---|---|
| R3 profil | tomato/seed | A = 90, B = 120 |
| R6 dasar | 5 Agt + 90 / + 120 | **3 Nov - 3 Des** |
| R7 | hari mendung: g = (27+21)/2 - 10 = 14; q = 14/16,5 | r = **0,848** |
| R8 | r28 = (21 + 7 x 0,848)/28 = 0,962; r7 = 0,848 | r̄ = **0,962**, δ = **0,118** |
| R9 | E = 69 + 7 x 0,848 = **74,94**; awal: n = 15 -> **4 Nov**; akhir: n = 54 -> **13 Des** | geser **+1 / +10** |
| R10 | busuk daun | D = 7 |
| R11 | | **11 Nov - 20 Des 2026** (22-61 hari lagi) |
| R12 | 74,94 / 97 | **77%** |

---

## 10. Pengaruh tiap input ke hasil

| Input | Masuk ke | Pengaruh | Contoh (dari kode) |
|---|---|---|---|
| **Varietas** | R2 | Menentukan jenis -> seluruh profil | Mangga siklus 330-400 vs tomat 7-10 hari |
| **Jenis bibit** | R3 -> R6 | Biji jauh lebih lama mulai berbuah | Mangga tanam 1 Mar 2024: okulasi **1 Mar 2027 - 29 Feb 2028**; biji **28 Feb 2029 - 28 Feb 2032** |
| **Tanggal tanam** | R4, R5, R6 | Titik nol umur, fase, panen pertama, masa produktif | Linear 1:1 |
| **Tanggal mulai pembibitan** | - | Disimpan dan ditampilkan; tidak dipakai rumus | 0 hari |
| **Kebun (kelurahan)** | R7-R9, R7b | Lebih hangat -> lebih cepat; lebih sejuk -> lebih lambat; labil -> lebih lebar | Lihat 10.2 |
| **Catat panen** | R6, R14, bagian 20 | Mengatur ulang siklus; persen dan kualitas; menjadi data latih | Mangga panen 10 Des 2025 -> 5 Nov 2026 - 14 Jan 2027 (profil) |
| **Berat panen** | R14 | Persen capaian dan kualitas | 26 kg mangga -> 86,7% Normal |
| **Konfirmasi penyakit** | R10 | Mundur `harvest_delay_days`, maks 60/siklus | Antraknosa +14; tiga penyakit 65 -> **60** |
| **Tandai sembuh** | R10 | Tidak mengembalikan hari di siklus ini | 0 |
| **Jumlah** | Fitur survival | Tidak mengubah tanggal atau persen (design 9.2) | 0 hari |
| **Jadwal irigasi** | R16; fitur survival | Pengingat dan saran; tidak menggeser tanggal | 0 hari |
| **Perawatan, foto** | Pengingat; fitur survival (pupuk, hama) | Mengatur ulang hitungan "belum diperiksa" | 0 hari |
| **Akhiri tracking** | R15 | Status akhir; perkiraan berhenti | - |

### 10.2 Sensitivitas suhu (cuaca diketahui sepanjang siklus)

**Mangga okulasi**, panen terakhir 10 Jan 2026, hari ini 1 Jun 2026. Dasar **6 Des 2026 - 14 Feb 2027**.

| Cuaca | r̄ | Rentang akhir | Geser |
|---|---|---|---|
| 32/23 (acuan) | 1,000 | 6 Des - 14 Feb | 0 / 0 |
| 34/25 | 1,021 | 30 Nov - 6 Feb | -6 / -8 |
| 30/21 | 0,959 | 21 Des - 4 Mar | +15 / +18 |
| 28/19 (kebun sejuk) | 0,917 | 5 Jan - 23 Mar | +30 / +37 |
| 32/23, 7 hari terakhir 28/20 | 0,982, δ 0,06 | 30 Nov - 7 Mar | -6 / +21 (melebar) |

**Tomat**, tanam 5 Agt 2026, hari ini 20 Okt 2026. Dasar **3 Nov - 3 Des**.

| Cuaca | r̄ | Rentang akhir | Hari lagi |
|---|---|---|---|
| 32/23 | 1,000 | 3 Nov - 3 Des | 14-44 |
| 35/26 | 1,091 | 27 Okt - 23 Nov | 7-34 |
| 27/18 | 0,758 | 2 Des - 11 Jan | 43-83 |

**Jeruk okulasi**, panen terakhir 1 Mar 2026, hari ini 1 Jun 2026, dasar 29 Jul - 27 Sep. Pada 27/18 °C, `r̄` dijepit **0,75** -> 30 Sep - 19 Des (+63/+83).

Prakiraan 3 hari saja pengaruhnya kecil (tomat 25 Okt: 3 hari panas -> tidak berubah; 3 hari sejuk -> +1/+1). Yang menggerakkan perkiraan adalah 4 minggu terakhir (`r̄`) dan kelabilan seminggu (`δ`): seminggu mendung mengubah tomat 25 Okt dari **9-39** menjadi **10-48 hari lagi**.

---

## 11. API (tambahan pada design 10.5; tidak ada bidang input baru)

| Metode | Path | Perubahan |
|---|---|---|
| POST | `/farms/{farm_id}/plants[/with-photo]` | Galat baru `unknown_variety`, `past_productive_period`. Respons berisi `next_harvest` |
| GET | `/plants/{plant_id}`, `/plants?status=active` | `next_harvest` diperluas (5.2) |
| GET | `/plants/{plant_id}/progress` | `{ age_days, lifecycle_phase, progress_pct, cycle_kind, delay_days, window_method, weather: {...} }` |
| POST | `/plants/{plant_id}/harvests` | Respons: `{ id, sequence, harvested_at, quantity_kg, success_pct, quality, quality_label, next_harvest }` |
| PATCH/DELETE | `/plants/{plant_id}/harvests/{id}` | `sequence` dihitung ulang; baseline baru |
| GET | `/plants/{plant_id}/irrigation-advice` | `{ action, suggested_schedule, weather_used, reason }` |
| GET | **`/plants/{plant_id}/harvest-estimates?cursor=`** | **Baru (baca).** Riwayat snapshot untuk grafik dan penjelasan perubahan |
| GET/PATCH | **`/admin/ml-models`**, **`/admin/ml-models/{id}`** | **Baru (admin).** Daftar model Tahap 3 + metrik; ubah status `shadow -> active -> retired` |
| PATCH | `/admin/crop-profiles/{commodity}/{material}` | Menerima kolom suhu (P5); `source` wajib |

**Potongan `GET /plants/{id}`** (demo `MGA-001`, hari ini 24 Nov 2026, setelah `build`):
```json
{ "data": {
  "id": "p-mga1", "code": "MGA-001", "label": "Mangga Depan Rumah",
  "commodity_code": "mango", "variety": "Harum Manis", "planting_material": "grafted", "quantity": 1,
  "nursery_started_at": "2021-06-01", "planted_at": "2021-08-01", "age_days": 1941,
  "lifecycle_phase": "productive", "productive_until": "2061-08-01",
  "harvest_count": 2, "last_harvest_at": "2025-12-10",
  "next_harvest": {
    "base_start": "2026-12-06", "base_end": "2027-01-21", "window_method": "bayes",
    "weather": { "used": true, "shift_start_days": -5, "shift_end_days": -5, "rate": 1.016,
                 "tolerance": 0.0, "days_used": 28, "forecast_days_used": 3 },
    "delay_days": 14,
    "delays": [ { "episode_id": "e-1", "disease_code": "mango_anthracnose", "label": "Antraknosa",
                  "days": 14, "status": "open" } ],
    "start": "2026-12-15", "end": "2027-01-30",
    "is_overdue": false, "is_estimate": true, "status": "estimated", "progress_pct": 94, "notes": []
  },
  "status": "active", "ended_at": null, "end_reason": null, "outcome": null
} }
```
Cuaca demo sintetis; angka nyata akan berbeda. `bayes`: dipelajari dari 3 pohon mangga okulasi (8 siklus tercatat).

---

## 12. Pengingat dan notifikasi

| `reminder_type` | Syarat | Prioritas | Dedupe |
|---|---|---|---|
| `watering` | `next_watering_on <= T` | normal | per hari |
| `photo` | Hari sejak foto terakhir >= `photo_reminder_days` | low | per hari |
| `monitoring` | Hari tanpa aktivitas >= `monitoring_reminder_days`; tidak di hari yang sama dengan `photo` | low | per hari |
| `scan_followup` | Episode `open` dan scan terakhir >= 7 hari lalu | normal | per hari |
| `harvest_due` | `start <= T + 3` dan `T <= end` | normal | per `cycle_start` |
| `harvest_check` | `status = overdue` | low | per `cycle_start` |
| **`harvest_estimate_changed`** | R13 | normal | per hari |
| `productive_ending` | `productive_until - T <= 30` | low | sekali |
| `tracking_completed` | Auto-end | normal | sekali |
| `fungal_risk`, `heavy_rain_harvest`, `heat_stress` | design 12.2; `heavy_rain_harvest` memakai `start` dari R11 | normal/high | design 12.4 |

Jam tenang, maks 3 push/hari, kedaluwarsa: design 12.4.

---

## 13. Teks UI

| Situasi | Teks |
|---|---|
| Kartu Perkiraan Panen | "**Perkiraan** panen **15 Des 2026 - 30 Jan 2027**" + "sekitar 21-67 hari lagi" |
| Keterlambatan | "Mundur 14 hari karena Antraknosa" |
| Geser cuaca >= 2 | "Mundur 5 hari karena cuaca lebih sejuk dari biasanya" / "Maju 5 hari karena cuaca hangat" |
| `δ >= 0,10` | "Cuaca seminggu terakhir tidak menentu, jadi rentangnya lebih lebar" |
| `window_method = profile` | "Perkiraan berdasarkan umur tanaman." |
| `window_method = bayes` | "Perkiraan dari riwayat panen N tanaman sejenis" (+ "termasuk riwayat tanaman ini") |
| `window_method = survival` | "Perkiraan dari model yang belajar dari panen pengguna Tanami." |
| `weather.used = false` | "Perkiraan akan menyesuaikan cuaca setelah data cuaca 7 hari terkumpul." |
| Kualitas otomatis | "Panen ke-2: 26 kg, **Panen Normal** (87% dari rata-rata)" |
| Varietas tidak dikenal | "Kami belum mengenal varietas ini. Coba tulis jenisnya, mis. 'Mangga Arumanis'." |

Dilarang (design 7.6): "Panen tanggal 19", "Pasti panen minggu depan".

---

## 14. Pengujian

`python test_harvest_estimate.py` -> **20/20**, `python test_harvest_ml.py` -> **9/9** (daftar 20.8).

| Uji | Yang diperiksa |
|---|---|
| T01 | Contoh design 8.5 tanpa cuaca: 5 Nov 2026 - 14 Jan 2027 |
| T02 | Antraknosa +14 -> 19 Nov 2026 - 28 Jan 2027 |
| T03 | Tiga penyakit 65 hari -> 60 |
| T04 | Episode yang sembuh sebelum siklus berjalan tidak dihitung |
| T05 | Cuaca = acuan -> geser 0, toleransi 0 |
| T06 | Mangga di kebun sejuk: `r = 1 + 0,3 (8,5/14,5 - 1)`, mundur |
| T06b | Jeruk sangat dingin -> laju dijepit 0,75 |
| T07 | Tomat dari tanggal tanam: 3 Nov - 3 Des; fase `juvenile` |
| T08 | Tomat setelah panen: siklus 7-10 hari |
| T09 | Lewat masa produktif -> `next_harvest = null` |
| T10 | `overdue` |
| T11 | Batas kualitas 20/70/100; `success_pct` = kg / `EXPECTED_YIELD_KG[jenis]` |
| T12 | Status akhir dan validasi alasan |
| T13 | Notifikasi memakai baseline |
| T14 | Varietas -> jenis |
| T15 | `delay_preview_days` |
| T16 | Jadwal siram dan saran irigasi |
| T17 | Ringkasan BMKG harian |
| T18 | Toleransi melebarkan rentang |
| T19 | Kode tanaman; 29 Feb |

**Uji integrasi** (`tracking_job.py`):
- `build` + `run`: 6 tanaman aktif, 6 baseline, 0 notifikasi, 10 pengingat. 4 dari 6 memakai rentang `bayes`.
- `scenario --name cold_week` + `run`: 3 notifikasi `harvest_estimate_changed`; kebun lain tidak berubah.
- `run` ulang tanpa perubahan: tidak ada data/notifikasi ganda.
- `train_survival.py --db`: menolak melatih (15 panen < 300).

**Evaluasi setelah rilis:** bandingkan baseline pertama per siklus dengan tanggal panen nyata; laporkan per jenis persen panen di dalam rentang dan selisih ke titik tengah, terpisah per `window_method`.

---

## 15. Batasan dan asumsi

1. Angka profil belum bersumber lengkap; sebagian sumber dari luar Indonesia.
2. Cara menggabungkan faktor suhu (`k`, hari acuan, jepit) adalah rancangan dan perlu dikalibrasi.
3. BMKG tidak punya data historis; normal iklim kelurahan baru terbentuk setelah 14 hari data tersimpan.
4. Suhu BMKG per 3 jam dan bilangan bulat sedikit meremehkan ekstrem.
5. Musim (mangga berbunga saat kemarau) belum dimodelkan.
6. Stres panas, kekeringan, dan hujan saat berbunga tidak memundurkan tanggal.
7. `EXPECTED_YIELD_KG` satu angka per jenis, tanpa umur pohon dan tanpa `quantity` (design 9.2).
8. Panen yang tidak dicatat pengguna bisa membuat jeda siklus terlalu panjang; jeda > 1,6 x maks profil dibuang.

---

## 16. Keputusan terbuka

| # | Pertanyaan | Usulan | Pemilik |
|---|---|---|---|
| 1 | Setujui P1-P7? | Ya; tanpa data hasilnya sama dengan design 8.4 | PM + Backend + Frontend |
| 2 | `success_pct` untuk tanaman kelompok: tetap design 9.2 atau dikali `quantity`? | Dikali `quantity` (bedengan 50 tomat panen 6 kg = 120%, bukan 6000%) | PM + Backend |
| 3 | Rapikan design.md: 8.2 vs 9.2 (umur), 5.2 vs 10.5 (jenis) | Ikuti 8.2 dan 10.5, ubah teks 9.2 dan 5.2 | PM |
| 4 | Angka [PERLU SUMBER] dan kalibrasi `k` | Ahli memeriksa bagian 19; kalibrasi setelah 1 musim | Ahli + ML |
| 5 | Notifikasi karena profil disunting ahli? | Ya, sebab "data profil diperbarui" | PM |
| 6 | Bolehkah data panen semua pengguna dipakai melatih model? | Ya (data tanggal, bukan foto), dijelaskan di kebijakan privasi | PM |
| 7 | Kriteria aktivasi model Tahap 3 (20.6) | Setujui angka usulan | PM + ML |

---

## 17. Berkas dan cara menjalankan

| Berkas | Isi |
|---|---|
| `harvest_estimate.py` | Rumus R1-R17, murni, tanpa dependensi |
| `harvest_ml.py` | Tahap 2 (Bayesian hierarkis), observasi, fitur Tahap 3 |
| `train_survival.py` | Latih/evaluasi/ekspor model Tahap 3 (progress bar + checkpoint) |
| `tracking_job.py` | Job harian (`run`), demo (`build`), skenario cuaca, `show` JSON |
| `test_harvest_estimate.py`, `test_harvest_ml.py` | 20 + 9 uji |
| `tracking_schema.sql`, `tracking_seed.sql` | DDL prototipe SQLite + data referensi |
| `tracking_erd.mermaid` | Diagram relasi |
| `tanami_tracking.db` | Hasil `build` + `run` + `scenario cold_week` + `run` |
| `requirements.txt` | Hanya untuk `train_survival.py` (numpy, xgboost); modul lain pustaka standar |

```bash
python test_harvest_estimate.py
python test_harvest_ml.py
python tracking_job.py build                       # tanggal demo tetap: 24 Nov 2026
python tracking_job.py run
python tracking_job.py scenario --name cold_week   # atau heat_wave
python tracking_job.py run
python tracking_job.py show
pip install -r requirements.txt
python train_survival.py --db tanami_tracking.db --out models/survival --today 2026-11-24   # menolak bila < 300 panen
python train_survival.py --synthetic 3000 --out /tmp/surv_test                              # uji pipeline (data karangan)
```

**Ke backend:** `harvest_estimate.py` dan `harvest_ml.py` bisa disalin apa adanya ke `app/services/`. `tracking_job.py` adalah acuan logika untuk `jobs/` dan `services/tracking.py` (ia memakai SQLite). Migrasi baru `0011_tracking`: kolom suhu `crop_profiles`, tabel `variety_aliases`, `weather_daily`, `harvest_estimates`, `ml_models`, `tracking_settings`, enum `harvest_estimate_changed`. Tidak ada kolom input baru.

---

## 18. Riwayat perubahan

| Versi | Tanggal | Perubahan |
|---|---|---|
| 1.3 | 2026-12-17 | Input diselaraskan persis dengan design.md v2.5: `placement`/indoor dihapus (migrasi 0010); umur dan titik nol dari `planted_at` (8.2, 8.4), jangkar semai dihapus; `success_pct` = kg / `EXPECTED_YIELD_KG[commodity]` (9.2); riwayat panen lama, `date_precision`, `is_first_harvest`, ketinggian kebun dihapus. Normal iklim kini dari rata-rata BMKG tersimpan per kelurahan. Panen pertama diturunkan dari tanggal daftar. Kelompok Bayesian tanpa pita ketinggian. Fitur survival tanpa ketinggian/indoor. `weather_forecast_3h` -> `weather_snapshots`. |
| 1.2 | 2026-12-17 | Lapisan pembelajaran: Bayesian hierarkis + survival XGBoost AFT. |
| 1.1 | 2026-11-25 | Angka dicari dari jurnal/data resmi; tabel status sumber; daftar sumber. |
| 1.0 | 2026-11-24 | Dokumen pertama: metode hybrid profil + suhu + penyakit. |

---

## 19. Daftar sumber

| Kode | Sumber | Dipakai untuk |
|---|---|---|
| S1 | *Estimativa de temperaturas basais e exigência térmica em mangueiras no nordeste do estado do Pará*, Revista Brasileira de Fruticultura, Mar 2013. https://doaj.org/article/b7b359eeb55548d29f6d594640da3e42 | Tbase/Tupper mangga 13/32 °C; bunga-panen 110-112 hari |
| S2 | Amaral, McConchie, Dickinson, Walsh (2023). *Growing Degree Day Targets for Fruit Development of Australian Mango Cultivars*. Horticulturae 9(4):489. https://www.mdpi.com/2311-7524/9/4/489 | Pembanding mangga 12/32 °C; cara hitung GDD dengan batas atas |
| S3 | Goldschmidt, E.E. *Effect of Climate on Fruit Development and Maturation* (UF/IFAS Citrus Flowering short course). https://irrec.ifas.ufl.edu/postharvest/pdfs/short_course_and_workshop/citrus_flowering_97/Goldschmidt-Effect_of_Climate_on_Fruit_Development.pdf | Tbase jeruk 13 °C |
| S4 | *Exigências térmicas de frutos de espécies cítricas sobre dois porta-enxertos no Submédio São Francisco* (Embrapa). https://www.alice.cnptia.embrapa.br/alice/bitstream/doc/1091109/1/Debora.pdf | Lama tunas-panen jeruk tropis (dasar `k` jeruk) |
| S5 | Hartz dkk. ISHS Acta Horticulturae 487. https://ishs.org/ishs-article/487_2/ | Tomat: derajat-hari >10 °C, melambat di atas 30 °C |
| S6 | Dinas Pertanian dan Ketahanan Pangan Prov. NTT, *Produktivitas Mangga* (kg/pohon) 2022-2024. https://sasando.nttprov.go.id/dataset-sektoral/4bf41bd8-0f02-408a-8d36-9dd38c873b9c/download/pdf | Hasil harapan mangga |
| S7 | Kementan, buku lapang budidaya jeruk siam/keprok (mengutip BPS-ATAP 2021: 38 t/ha, sekitar 400 pohon/ha, 95 kg/pohon/tahun). https://epublikasi.pertanian.go.id/pertanianpress/catalog/download/14/12/400?inline=1 | Hasil harapan jeruk |
| S8 | Repositori Unhas (G011211056), mengutip produktivitas tomat nasional 18,43-18,67 t/ha. https://repository.unhas.ac.id/50970/2/G011211056-1-2.pdf | Hasil harapan tomat |
| S9 | Uji daya hasil genotipe tomat F8, Bul. Agrohorti IPB (panen 70-90 HST, 7 kali). https://journal.ipb.ac.id/index.php/bulagron/article/download/15003/11039 | Umur panen dan jumlah petik tomat |
| S10 | Agrimeta, Universitas Mahasaraswati Denpasar (jeruk siam mulai berproduksi umur 3 tahun). https://e-journal.unmas.ac.id/index.php/agrimeta/article/download/9586/7310/23554 | Umur mulai berbuah jeruk |

Data hasil per pohon sangat bervariasi antar daerah dan umur pohon. Contohnya, data NTT naik-turun dari 25 sampai 41 kg/pohon, sedangkan pohon Arumanis berumur 15-20 tahun di Rembang dilaporkan bisa mencapai 5 kuintal (sumber berita industry.co.id). Karena itu angka hasil harapan adalah **titik awal**, dan pengguna tetap boleh memilih kualitas sendiri.

---

## 20. Lapisan pembelajaran (ML) untuk rentang dasar

### 20.1 Ide
Rumus tetap fondasi. Yang dipelajari hanya **rentang dasar** (A, B): berapa hari-standar yang dibutuhkan tanaman sejenis sampai panen. Lapisan suhu (R7-R9) dan penyakit (R10) tetap berjalan di atasnya.

| Tahap | Metode | Aktif bila | `window_method` |
|---|---|---|---|
| 1 | Profil (design 8.3) | Belum ada data | `profile` |
| 2 | Bayesian hierarkis (partial pooling) | Ada observasi panen di kelompok, atau riwayat tanaman itu sendiri | `bayes` |
| 3 | Survival XGBoost AFT dengan sensor | Ada model `active` di `ml_models` (20.6) | `survival` |

Tanpa data, hasilnya **sama persis** dengan profil. Makin banyak data, makin percaya data.

### 20.2 Data latih: input design.md yang sudah ada
Label = **tanggal panen yang sudah terjadi**. Tidak ada input tambahan.

| Data | Asal (design 10.5) | Jadi observasi |
|---|---|---|
| `planted_at` | Tambah Tanaman | Titik nol panen pertama |
| `harvested_at` | Catat Panen | Panen pertama (bila memenuhi aturan di bawah) dan jeda antar panen |
| Tanaman yang belum panen | Semua tanaman aktif | Data tersensor kanan (Tahap 3) |
| `plants.created_at` | Otomatis | Penentu "panen pertama" |

**Aturan observasi:**
- **Panen pertama** = panen ke-1 dianggap panen pertama pohon itu hanya bila tanaman **didaftarkan saat masih juvenile** (`created_at - planted_at < first_harvest_min_days`) dan panen itu dicatat setelah didaftarkan. Pohon tua yang didaftarkan sudah berbuah tidak memberi data panen pertama, hanya jeda antar panen.
- **Jeda antar panen** dipakai untuk mangga dan jeruk. Tomat dicatat per minggu, jadi jedanya mencerminkan kebiasaan mencatat, bukan biologi.
- Durasi di bawah 0,5 x minimum profil (salah input) atau di atas 1,6 x maksimum profil (ada panen yang tidak dicatat) dibuang.
- Durasi diubah ke **hari-standar** (`dev_between`: BMKG > normal iklim kelurahan > 1), supaya efek suhu tidak dihitung dua kali.
- **Bukan label:** perkiraan sistem.

### 20.3 Tahap 2 - Bayesian hierarkis
**Kelompok** = (jenis, bibit efektif, jenis durasi). Semua dihitung pada `y = ln(hari-standar)`.

**Prior dari profil.** Rentang [A, B] dianggap interval 90%:
```
mu0 = (ln A + ln B) / 2
V   = ((ln B - ln A) / (2 x 1,6449))^2
tau^2 = 0,50 V (antar-kelompok)    omega^2 = 0,25 V (antar-tanaman)    sigma^2 = 0,25 V (antar-siklus)
```
Karena `tau^2 + omega^2 + sigma^2 = V`, tanpa data rentang prediksi = rentang profil persis (uji M01).

**Langkah 1, kelompok.** Untuk tiap tanaman p: rata-rata log `m_p` dari n_p observasinya, variansi `v_p = sigma^2 / n_p`.
```
presisi = 1/tau^2 + Σ_p 1/(v_p + omega^2)
mean_g  = (mu0/tau^2 + Σ_p m_p/(v_p + omega^2)) / presisi,   var_g = 1/presisi
```
**Langkah 2, tanaman ini.** Prior `N(mean_g, var_g + omega^2)`. Untuk jeda panen diperbarui dengan riwayat tanaman itu sendiri (normal-normal). Panen pertama hanya terjadi sekali, jadi hanya memakai kelompok.

**Langkah 3, rentang.** `A' = exp(m - 1,6449 s)`, `B' = exp(m + 1,6449 s)`, `s^2 = var_tanaman + sigma^2`. Nilai ini masuk ke `estimate(window=...)`.

**Contoh demo:** 3 pohon mangga okulasi dengan 8 jeda panen tercatat; rata-rata kelompok sekitar **373 hari-standar**. Rentang dasar MGA-001 berubah dari 330-400 menjadi **361-407 hari-standar**. Tomat: 2 tanaman didaftarkan saat baru tanam dan panen pertama di hari ke-101 dan 102; TMT-001 mendapat **94-118** (profil 90-120).

**Batasan:** tanaman yang belum panen belum dipakai di Tahap 2, jadi saat data sedikit bisa condong ke durasi pendek. Tahap 3 menangani ini dengan sensor.

### 20.4 Tahap 3 - Model survival (XGBoost AFT)
"Kapan panen" adalah pertanyaan *time-to-event*. Model AFT menerima:
- **event**: panen tercatat, `lower = upper = hari-standar`;
- **sensor kanan**: tanaman yang belum panen, `lower = hari-standar sejauh ini`, `upper = tak hingga`.

**Target:** hari-standar sampai panen; distribusi normal pada log waktu.

**Fitur** (`harvest_ml.FEATURES`, semuanya dari input design.md atau data turunan): jenis (one-hot), biji/okulasi, panen pertama/siklus, suhu rata-rata normal kelurahan, ln(`quantity`), ln(A) dan ln(B) profil, interval `irrigation_schedule`, pemupukan dan pengendalian hama per 30 hari (dari `care_logs`), hari keterlambatan penyakit, bulan mulai (sin/cos, untuk musim mangga).

**Pelatihan** (`train_survival.py`):
1. Split **per tanaman** (70/10/20, crc32 id), supaya siklus pohon yang sama tidak bocor.
2. Pilih skala AFT {0,03; 0,05; 0,08; 0,12} dengan NLL validasi.
3. Latih sampai 600 ronde, learning rate 0,05, kedalaman 4, **checkpoint tiap 50 ronde**; dijalankan ulang = lanjut.
4. Kalibrasi `sigma` rentang dari galat log di data validasi.
5. Evaluasi data uji: cakupan interval 90%, galat median persen, konsistensi data tersensor, C-index.
6. Simpan `model.json` + `meta.json`.

**Prediksi:** rentang `exp(mu +- 1,6449 sigma)`. Fitur penyakit diisi 0 saat prediksi karena R10 tetap menambahkan keterlambatan.

**Uji pipeline dengan 3.000 tanaman sintetis** (hanya membuktikan kode berjalan, bukan akurasi nyata): cakupan interval 90% = 0,93; galat median 2,0%; C-index 0,97; checkpoint 300 -> 400 ronde berhasil. Model sintetis berstatus `test` dan tidak bisa diaktifkan.

### 20.5 Rumus ringkas per tahap
```
profile : A, B = crop_profiles
bayes   : A, B = exp(m_tanaman +- 1,6449 sqrt(var_tanaman + sigma^2))
survival: A, B = exp(mu_model +- 1,6449 sigma_kalibrasi)
lalu    : R7-R11 seperti bagian 9
```

### 20.6 Registry dan aktivasi model
`ml_models`: `kind`, `version`, `status` (`test`, `shadow`, `active`, `retired`), `path`, `n_events`, `metrics`, `trained_at`, `activated_at`. Satu `active` per jenis model.

| Tahap | Syarat [USULAN] |
|---|---|
| Latih | Panen teramati >= 300 (`survival_min_events`); bila kurang, skrip berhenti dan Tahap 2 dipakai |
| `shadow` | Dihitung paralel, tidak ditampilkan |
| `active` | Setelah >= 1 bulan shadow: cakupan 90% di 0,85-0,95 **dan** galat median lebih kecil dari Tahap 2 |
| `retired` | Cakupan < 0,80 pada evaluasi bulanan |

### 20.7 Dampak ke DB, API, UI, job
- **DB:** `harvest_estimates.window_method`; tabel `ml_models`; pengaturan `normal_min_days`, `survival_min_events`. Tidak ada kolom input baru.
- **API:** `next_harvest.window_method`; endpoint admin `ml-models`.
- **UI:** teks per `window_method` (bagian 13).
- **Job:** `fit_ml` sekali per job (observasi dari semua tanaman, termasuk yang sudah diakhiri) sebelum `estimate_and_notify`. Perubahan rentang karena data baru memicu notifikasi dengan sebab "data panen baru".

### 20.8 Uji lapisan ML (`test_harvest_ml.py`, 9/9)
| Uji | Yang diperiksa |
|---|---|
| M01 | Tanpa data: `None` (profil); prior persis = rentang profil |
| M02 | 20 pohon konsisten 350 hari: median sekitar 350, rentang lebih sempit |
| M03 | Riwayat pohon sendiri menarik prediksinya |
| M04 | Panen pertama hanya diakui bila tanaman didaftarkan saat juvenile |
| M05 | Jeda tidak masuk akal dibuang |
| M06 | Tomat: panen pertama dipelajari, jeda tidak |
| M07 | Normal iklim kelurahan dari data BMKG tersimpan (butuh >= 14 hari) |
| M08 | Durasi di kebun sejuk dinormalkan ke hari-standar |
| M09 | Rentang ML dipakai oleh `estimate()` |

### 20.9 Batasan
- Kualitas model bergantung pada ketelitian pengguna mencatat panen.
- Pembagian variansi 50/25/25 adalah usulan; diperkirakan ulang dari data setelah >= 30 tanaman per kelompok.
- Deep learning (mis. LSTM atas deret cuaca) baru masuk akal setelah ribuan panen teramati.
