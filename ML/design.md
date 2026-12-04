# Desain Sistem: Klasifikasi Penyakit Daun (Tomat, Mangga, Jeruk)

## 1. Ringkasan

Aplikasi menerima **foto satu daun** dan **jenis tanamannya** (tomat, mangga, atau jeruk), lalu menjawab dengan salah satu dari 4 status (detail di [bagian 8](#8-output-hasil-scan)):

| Status | Kondisi | Yang ditampilkan |
|---|---|---|
| `confident` | keyakinan ≥ 60% | sehat, atau nama penyakit + penanganan + rekomendasi obat |
| `uncertain` | keyakinan 40–60% | "kemungkinan" penyakit + kandidat lain, tanpa rekomendasi obat |
| `unknown` | keyakinan < 40%, atau model memilih kelas `_lainnya` | penyakit tidak dikenali |
| `invalid_image` | QC foto gagal | alasan + minta foto ulang |

Aturan dari dosen membentuk arsitekturnya: **deep learning hanya boleh dipakai untuk ekstraksi data** (sekarang: rembg untuk menghapus background). **Fitur dirumuskan sendiri** (93 fitur handmade: warna, lesi, tekstur, bentuk; yang dipakai model 60 di antaranya, lihat 3.3), dan **keputusan akhir dibuat oleh model ML klasik** (Random Forest / Gradient Boosting) yang dilatih sendiri, **satu model per tanaman**.

Selain diagnosis, hasil scan juga berisi **peringatan kualitas foto** (bagian 8.5) dan **penjelasan visual**: gejala yang terlihat ditandai kotak, plus alasan kenapa model memilih penyakit itu (bagian 3.6 dan 8.6).

**Status per tanaman:**

| Tanaman | Status | Versi |
|---|---|---|
| 🥭 Mangga | model + penjelasan visual selesai (versi sementara, YOLO menyusul) | `mangga-4.2` |
| 🍅 Tomat | belum dilatih ulang dengan pipeline terbaru | – |
| 🍋 Jeruk | belum dilatih ulang dengan pipeline terbaru | – |

---

## 2. Arsitektur

### 2.1 Alur training

```mermaid
flowchart TD
    A[Dataset mentah<br/>10 dataset, 3 tanaman] --> B[00_audit<br/>taksonomi, dedup, buang augmentasi,<br/>cek kebocoran dan label konflik]
    B --> C[labels_master.csv]
    C --> D[01_preprocess - leafprep.py<br/>rembg U2-Net, QC mask,<br/>cutout 512x512 background hitam]
    D --> E[02_features - features.py<br/>93 fitur handmade dari 512<br/>warna, lesi, tekstur, bentuk]
    D --> AU[02b_augment - augment.py<br/>3 versi foto per gambar:<br/>cahaya, warna, blur, JPEG, silau]
    E --> G[03_train per tanaman<br/>60 fitur ciri_penyakit,<br/>label cleaning, HGB / RF]
    AU --> G
    G --> H[Evaluasi<br/>leave-one-dataset-out + holdout 20%,<br/>temperature scaling]
    H --> I[Artefak per tanaman<br/>model.joblib + config.json]
    I --> J[07_explain<br/>explain_ref.json untuk penjelasan visual]
```

### 2.2 Alur inference (aplikasi)

```mermaid
flowchart TD
    U[Foto user + pilihan tanaman] --> P[leafprep.preprocess<br/>fungsi yang sama dengan training]
    P -->|QC gagal| R[invalid_image + alasan]
    P -->|QC lolos| W[photo_warnings<br/>peringatan kualitas foto]
    W --> X[features.handmade<br/>60 fitur ciri_penyakit]
    X --> M[Model tanaman terpilih<br/>probabilitas terkalibrasi]
    M --> T{Kelas teratas + confidence}
    T -->|_lainnya atau < 0.40| N[unknown]
    T -->|0.40 - 0.60| U2[uncertain]
    T -->|>= 0.60| C[confident]
    N --> K[disease_info.json<br/>nama, penanganan, obat + safety_notes]
    U2 --> K
    C --> K
    K --> O[Respons JSON hasil scan]
    X --> E2[Penjelasan visual<br/>kotak gejala + alasan model]
    E2 --> O
```

### 2.3 Komponen

| Komponen | Isi | Dipakai di |
|---|---|---|
| `leafprep.py` | load foto (EXIF, maks 1024 px), rembg, QC mask, cutout 512 | training **dan** backend |
| `features.py` | 93 fitur handmade | training **dan** backend |
| `augment.py` | augmentasi foto (cahaya, warna, blur, JPEG, silau) untuk data latih | training |
| `predict.py` | `Scanner.scan(foto, tanaman, with_explain=True)`: preprocess, peringatan foto, fitur, model, aturan status, penjelasan visual, lalu JSON hasil scan | backend |
| `models/<tanaman>/model.joblib` | classifier per tanaman | backend |
| `models/<tanaman>/config.json` | daftar kelas, daftar fitur, ambang status, versi preprocess/fitur, skor evaluasi | backend |
| `models/<tanaman>/explain_ref.json` | nilai tipikal (median) tiap fitur per kelas, untuk mencari alasan model | backend |
| `disease_info.json` | nama awam/ilmiah, ciri, penanganan, bahan aktif + safety_notes per kelas | backend |

Preprocess dan ekstraksi fitur **ditulis satu kali** lalu dipakai bersama. Kalau foto user diproses beda dari data latih, fiturnya bergeser dan akurasi di aplikasi turun jauh di bawah hasil evaluasi (*train/serve skew*). `config.json` mencatat `prep_version` dan `feature_version`, supaya model tidak diam-diam dipakai dengan preprocess yang berbeda.

---

## 3. Cara kerja tiap tahap

### 3.1 Audit data (`00_audit`)
- **Taksonomi:** nama folder asli dari tiap dataset (misal `Tomato___Late_blight`, `Tomato leaf late blight`) dipetakan ke satu nama kanonis (`late_blight`) di `taxonomy.yaml`.
- **Augmentasi dibuang:** folder bernama `aug*` tidak dipakai, karena salinan rotasi/zoom membuat skor validasi palsu.
- **Duplikat:** duplikat persis dideteksi dari md5. Duplikat mirip dideteksi dari perceptual hash (jarak Hamming ≤ 1) dan dikelompokkan ke `group`, yaitu satu daun asli. Grup ini dipakai saat split supaya salinan daun yang sama tidak ada di train dan validasi sekaligus.
- **Label konflik:** gambar identik/mirip yang labelnya berbeda dibuang semua (138 gambar).
- **Kebocoran test:** gambar test yang mirip gambar train dikeluarkan dari test.
- **Kelas final:** penyakit dengan ≥ 100 gambar train jadi kelas sendiri, sisanya masuk kolam *hard-negative*.

### 3.2 Preprocess (`01_preprocess`, `leafprep.py`)
1. Foto diputar sesuai EXIF, lalu sisi terpanjang dikecilkan ke maks 1024 px (supaya rembg lebih cepat).
2. **rembg (U2-Net)** menghasilkan mask daun. Yang diambil hanya komponen terbesar. Lubang di daun **tidak ditutup**, karena lubang bisa jadi gejala.
3. **QC mask.** Foto ditolak kalau: mask kosong, daun < 3% foto, background tidak terhapus (> 92%), banyak objek, daun terpotong di tepi, atau batas daun tidak tegas. Alasan ini juga yang dikirim ke user saat status `invalid_image`.
4. **Cutout:** dipotong ke kotak daun + margin 4%, background hitam, di-resize ke 512 dengan rasio dijaga lalu di-padding jadi persegi.

### 3.3 Ekstraksi fitur (`02_features`)
93 fitur handmade per gambar, semuanya dihitung hanya dari piksel daun:

| Kelompok | Dihitung dari | Contoh fitur | Menangkap |
|---|---|---|---|
| **Warna** | 512, di dalam mask | rata-rata/std/persentil HSV dan Lab, histogram hue | kuning (greening, virus), coklat, hitam (sooty mold) |
| **Bercak/lesi** | 512 | proporsi piksel yang menyimpang dari hijau dominan daun, jumlah dan ukuran bercak, warna bercak | bercak bakteri vs jamur, septoria, melanose |
| **Tekstur** | 512 | LBP, GLCM | bubuk putih (powdery mildew), beludru (leaf mold), kasar (scab) |
| **Bentuk** | mask 512 | solidity, rasio aspek, kekasaran tepi, jumlah dan luas lubang | daun terpotong (cutting weevil), menggulung (curl leaf, TYLCV) |

Fitur dihitung dari versi 512 supaya bercak kecil tidak hilang (tekstur di 256 supaya cepat).

**Varian fitur `ciri_penyakit` (60 dari 93, yang dipakai model).** Versi awal model mangga memakai ke-93 fitur dan salah menebak foto daun sehat dari internet. Penyebabnya, model ikut belajar **kondisi foto** tiap dataset (terang/gelapnya cahaya, rasio aspek daun dalam frame), bukan ciri penyakit. Karena itu dibuang:
- **warna absolut** (rata-rata L/a/b dan V, warna referensi daun, warna rata-rata bercak), karena sangat dipengaruhi cahaya dan kamera;
- **bentuk yang tergantung framing** (aspect, eccentricity, extent, circularity, fill_frac), karena berubah kalau daun difoto miring atau sebagian.

Yang dipertahankan: sebaran/variasi warna, proporsi warna (hijau/kuning/coklat), semua fitur bercak, tekstur, dan bentuk yang menandai kerusakan (solidity, convexity, lubang). Bedakan **daun yang memang terpotong** (cutting weevil, ditangkap solidity/convexity) dengan **daun yang terpotong frame foto** (ditangani peringatan foto, bagian 8.5). Dengan varian ini, 9 dari 9 foto daun sehat dari internet ditebak benar.

### 3.3b Augmentasi (`02b_augment`, `augment.py`)
Tiap gambar latih dibuat **3 versi tambahan** dengan perubahan fotometrik saja: kecerahan, kontras, saturasi, white balance sedikit, gamma, blur/sharpen, resolusi rendah, kompresi JPEG, dan silau. Bentuk daun tidak diubah, supaya fitur bentuk tetap jujur. Tujuannya membuat model tahan terhadap beda kamera HP dan cahaya. Hasil augmentasi **hanya masuk data latih**, tidak pernah ke data uji, dan seed-nya tetap per gambar (`zlib.crc32`) supaya hasilnya bisa diulang.

**Kenapa tanpa EfficientNet:** di `02_features`, embedding EfficientNet-B0 (beku) sempat dibandingkan dengan Random Forest cepat (3-fold per grup). Hasilnya, fitur handmade saja **sama atau lebih bagus** daripada gabungan, dan jauh di atas embedding saja (macro F1 mangga 0,990 vs 0,963, tomat 0,890 vs 0,780, jeruk 0,804 vs 0,725). Jadi EfficientNet dibuang: model lebih mudah dijelaskan, backend tidak butuh PyTorch, dan satu-satunya DL yang tersisa adalah rembg untuk hapus background.

### 3.4 Classifier (`03_train`)
- **Satu model per tanaman**, kandidatnya Random Forest dan HistGradientBoosting (HGB). SVM (RBF) dilewati kalau data latih > 25.000 baris (setelah augmentasi, mangga ~72.000 baris), karena terlalu lambat. Yang dipakai adalah yang macro F1 **lintas dataset**-nya terbaik (lihat 3.5). Untuk mangga: **HGB** (di `mangga-4.1`: 0,596 vs RF 0,564; sejak itu eksperimen hanya melatih HGB supaya cepat).
- **Parameter HGB mangga** (dari eksperimen `03d`): learning_rate 0,12, max_iter 300, max_leaf_nodes 15, min_samples_leaf 80, max_features 0,7.
- **Label cleaning (confident learning):** gambar yang probabilitas label aslinya < 0,2 di prediksi out-of-fold dianggap kemungkinan salah label dan **dibuang dari data latih saja** (data uji tetap utuh). Kelas `healthy` tidak pernah dibuang. Di `mangga-4.2`: 588 gambar (canker 176, powdery 132, anthracnose 125, gall midge 81, cutting weevil 53, sooty 11, die back 10).
- **Buang pasangan dataset × kelas yang labelnya tidak konsisten** (`DROP_LABELS`, sejak `mangga-4.2`). Label cleaning membuang foto satu per satu, tapi kalau satu dataset salah secara sistematis untuk satu kelas, cara itu tidak cukup. Detail temuan dan buktinya di 3.4b.
- **Model final dilatih di semua dataset** tanaman itu (termasuk yang dulunya hanya test), supaya variasi gejala dari beberapa kebun ikut dipelajari.
- **`class_weight="balanced"`**, karena kelasnya timpang (contoh: TYLCV 5.357 vs mosaic 373).
- **Split validasi:** leave-one-dataset-out (lihat 3.5). CV biasa per grup daun (`StratifiedGroupKFold`) di satu sumber terbukti terlalu optimis: mangga 0,993 di CV vs 0,800 di dataset lain.
- **Kelas `_lainnya`:** khusus jeruk, kolam hard-negative (`dry_leaf`, `citrus_pest`, `swallowtail_herbivory`) dilatih sebagai satu kelas tambahan. Kalau model memilih kelas ini, statusnya `unknown`.
- **Kalibrasi probabilitas:** probabilitas mentah Random Forest/HGB belum bisa dibaca sebagai "persen yakin". Untuk HGB yang dipakai adalah skor `decision_function` (logit), bukan log-proba yang terpotong, karena log-proba membuat keyakinan mentok di satu nilai. Probabilitas RF cenderung tersebar rendah kalau kelasnya banyak, sedangkan SVM tidak punya probabilitas asli. Karena itu skor model dikalibrasi dengan **temperature scaling** (satu parameter T, dibungkus `predict.TempScaledModel`). T dihitung dari **prediksi lintas dataset**, bukan dari CV satu sumber. Di percobaan pertama, kalibrasi dari CV satu sumber membuat 98% prediksi di dataset lain masuk "confident" padahal akurasinya cuma 82%. Tanpa langkah ini, ambang 70/40 di bagian 8 tidak bermakna.
- **Ambang status:** **0,60 dan 0,40**, sesuai rancangan awal (60–100% Yakin, 40–60% Ragu, < 40% Tidak dikenali), disimpan di `config.json`. Sebagai gambaran trade-off di model `mangga-4.2` (lintas dataset): ambang 0,60 → "Yakin" 42% foto, benar 84,4%; ambang 0,70 → 30% foto, benar 90,4%; ambang 0,80 → 21% foto, benar 95,3%. Ambang dicek ulang per tanaman. Dari validasi dicek berapa persen prediksi yang benar di tiap rentang, lalu ambang bisa digeser tanpa melatih ulang.
- **Feature importance** per tanaman dicatat untuk laporan: fitur mana yang paling menentukan.

### 3.4b Audit label sooty mold dan powdery mildew (`mangga-4.2`)
Di model `mangga-4.1`, dua kelas paling lemah adalah `sooty_mold` dan `powdery_mildew` (F1 lintas dataset 0,43), dan keduanya sering tertukar. Padahal secara teori bedanya jelas:
- **Powdery mildew** (*Oidium mangiferae*, jamur parasit): lapisan **putih keabuan seperti tepung**.
- **Sooty mold** (*Capnodium*, *Meliola*): lapisan **hitam seperti jelaga** yang tumbuh di atas embun madu dari hama pengisap. Tidak menyerang daun langsung.

**Cek visual** (8 foto per dataset × kelas, dari sampel YOLO `08_yolo_sampel`):

| Dataset | Powdery | Sooty |
|---|---|---|
| MangoLeafBD | ✅ tambalan putih | ⚠️ setengah: bintik hitam di daun pucat, sisanya bercak merah keunguan |
| Pabna | ✅ mayoritas | ⚠️ setengah, pola sama dengan MangoLeafBD (satu sumber) |
| MLD24 | ✅ bintik putih halus | ❌ bintik putih/kerak coklat, hampir tidak ada yang hitam |
| ext_cxt47j6y8j | ⚠️ campur, sebagian hampir sehat | ❌ abu-abu kusam dan tambalan putih (mirip powdery) |
| ext_4fpsnhtvp3 | ⚠️ kusam berkabut | – |
| ext_fn8dgf4hb5 | ❌ tidak ada lapisan putih, daun hijau berbintik kuning | – |

**Bukti statistik.** Setelah sooty `ext_cxt` dibuang, foto sooty yang dicurigai salah label oleh label cleaning turun dari 174 ke 12. Artinya hampir semua sooty "aneh" berasal dari dataset itu, dan sooty dari dataset lain konsisten satu sama lain.

**Eksperimen** (`03_train` dengan `DROP_LABELS`, dibandingkan di `03e_bandingkan` dengan **soal ujian yang sama** untuk semua versi, 19.293 foto, kalibrasi dihitung ulang dengan cara yang sama):

| Versi | Yang dibuang | LODO F1 | Akurasi | Yakin ≥ 0,70: porsi / akurasi | F1 sooty | F1 powdery |
|---|---|---:|---:|---:|---:|---:|
| 4.1 | – | 0,630 | 58,4% | 28,4% / 90,8% | 0,334 | 0,501 |
| 4.2a | powdery `ext_fn8`, sooty `ext_cxt` | 0,638 | 60,5% | 29,4% / 91,2% | 0,364 | 0,599 |
| **4.2b** | 4.2a + sooty `mld24` | **0,646** | **62,2%** | **30,4% / 91,8%** | **0,518** | **0,617** |

Kenapa soal ujian harus sama: kalau foto dibuang, foto itu juga hilang dari ujian, jadi skor bisa naik cuma karena soal susahnya hilang. Antara 4.2a dan 4.2b, ujian 5 dari 6 dataset memang identik, dan di situ pun 4.2b lebih baik (ext_cxt +0,034, ext_4fp dan MangoLeafBD +0,010).

Hasilnya, sooty naik **+0,18** dan powdery **+0,12**, gall midge dan canker ikut naik (+0,04, +0,03), dan kelas lain stabil (±0,01). **4.2b dipakai sebagai `mangga-4.2`.** Konsekuensinya, sooty tinggal 663 foto dari MangoLeafBD + Pabna (satu sumber).

### 3.5 Evaluasi (di `03_train`)
- **Leave-one-dataset-out (LODO):** model dilatih di dataset lain, lalu diuji di satu dataset yang ditahan, diputar untuk tiap dataset. Sebuah dataset hanya ditahan kalau dataset lain masih mencakup semua kelasnya. Mangga: keenam dataset. Tomat: hanya PlantDoc. Jeruk: hanya Rauf.
- **Anti-bocor di LODO:** foto latih yang satu grup (mirip) dengan foto di dataset yang ditahan ikut dikeluarkan dari data latih (mangga: 250–968 foto per putaran), karena dataset Bangladesh sering saling memakai foto yang sama.
- **Holdout 20%:** sebagai pembanding, 20% foto disisihkan dari **semua** dataset (dibagi per dataset × kelas, satu grup mirip tidak terpecah). Ini mengukur performa di foto yang kondisinya mirip data latih, sedangkan LODO mengukur foto dari sumber baru. Angka yang jujur untuk aplikasi ada di antara keduanya, lebih dekat ke LODO.
- **Foto internet:** foto daun dari internet di `own_photos/` dipakai sebagai uji independen terakhir (mangga: 9 foto daun sehat).
- **Metrik:** macro F1 dan balanced accuracy per dataset yang ditahan, confusion matrix gabungan, ECE sebelum/sesudah kalibrasi, dan tabel porsi + akurasi tiap status pada beberapa pilihan ambang.
- **Laju tolak:** berapa persen foto test yang jadi `invalid_image`, `unknown`, dan `uncertain`, serta akurasi di tiap status (akurasi `confident` harus jauh lebih tinggi dari `uncertain`).

### 3.6 Penjelasan visual (`07_explain`, `predict.py`)
Supaya user tahu **apa yang dilihat** dari daunnya, hasil scan bisa menyertakan:
1. **Ciri terdeteksi** (`ciri_terdeteksi`): bintik dan bercak dikotak, plus porsi area keputihan, gelap, coklat, kuning, dan jumlah lubang. Bercak dicari dari piksel yang warnanya jauh dari warna dominan daun (ΔE > 18), lalu disaring: yang terlalu kecil/besar, garis tipis panjang (tulang daun), yang menempel di tepi daun (bayangan/sisa background), dan yang **lebih terang tapi masih hijau/kuning** (pantulan cahaya, tulang daun) dibuang.
2. **Alasan model** (`alasan_model`): tiap kelompok fitur (sebaran warna, belang, tekstur, tepi rusak, bercak, dll.) satu per satu **dinetralkan** ke nilai tipikal daun sehat (`explain_ref.json`), lalu dilihat seberapa turun keyakinan model. Tiga kelompok dengan penurunan terbesar ditampilkan sebagai alasan, dengan persen kontribusinya.
3. **Gambar anotasi** (`gambar_anotasi`): cutout dengan kotak bintik (kuning) dan bercak (merah), plus area yang terkait alasan utama diwarnai.

Aturan tampilan: kalau hasilnya **sehat**, gambar ditampilkan polos dan ciri cukup "tidak ada gejala penyakit yang menonjol", supaya tidak membingungkan. Area tekstur dan tepi cekung tidak diwarnai di gambar karena terlalu ramai dan sering menyesatkan (daun melengkung/menggulung terbaca "tepi hilang"); keduanya tetap muncul sebagai alasan model kalau relevan.

Hasil uji di 20 foto mangga: alasan model masuk akal (die back → sebaran warna, cutting weevil → tepi terpotong, powdery/sooty → tekstur, sehat → tanpa alasan). Kotak gejala sudah rapi untuk bercak gelap/coklat, tapi **belum bisa** menangkap gejala yang menyebar halus (lapisan tepung, jelaga) atau bintil kecil. Rencana perbaikannya di bagian 9.

---

## 4. Daftar penyakit

Total **30 kelas penyakit/hama + 3 kelas sehat**. Sepuluh di antaranya sebenarnya **hama**, jadi di laporan disebut "penyakit dan hama".

### 🍅 Tomat (9 + sehat)
| Kelas | Penyebab | Ciri menonjol |
|---|---|---|
| `bacterial_spot` | bakteri | bercak kecil hitam berair, halo kuning |
| `early_blight` | jamur | bercak coklat bercincin seperti target, mulai dari daun bawah |
| `late_blight` | oomycete | bercak besar hijau gelap/coklat berair, cepat melebar |
| `leaf_mold` | jamur | kuning pucat di atas, beludru olive di bawah daun |
| `septoria_leaf_spot` | jamur | banyak bercak kecil bulat, tengah abu-abu, tepi gelap |
| `spider_mites` | hama tungau | bintik kuning halus, daun kusam, ada jaring |
| `target_spot` | jamur | bercak coklat bercincin, mirip early blight |
| `yellow_leaf_curl_virus` | virus | daun kecil menggulung ke atas, tepi kuning |
| `mosaic_virus` | virus | belang hijau tua-muda, daun keriput |

### 🥭 Mangga (7 + sehat)
| Kelas | Penyebab | Ciri menonjol |
|---|---|---|
| `anthracnose` | jamur | bercak coklat-hitam tidak beraturan, bisa menyatu |
| `bacterial_canker` | bakteri | bercak hitam bersudut, timbul, halo kuning |
| `cutting_weevil` | hama kumbang | daun muda terpotong rapi seperti digunting |
| `die_back` | jamur | daun mengering coklat dari ujung/tepi |
| `gall_midge` | hama lalat | bintil kecil menonjol (puru) |
| `powdery_mildew` | jamur | lapisan bubuk putih |
| `sooty_mold` | jamur | lapisan hitam seperti jelaga |

### 🍋 Jeruk (14 + sehat)
| Kelas | Penyebab | Ciri menonjol |
|---|---|---|
| `algal_leaf_spot` | alga | bercak bulat oranye-karat seperti beludru |
| `anthracnose` | jamur | bercak coklat kering di tepi/ujung |
| `bacterial_blight` | bakteri | bercak hitam berair, mulai dari pangkal |
| `black_spot` | jamur | bercak hitam bulat kecil |
| `canker` | bakteri | bercak gabus timbul, halo kuning |
| `curl_leaf` | hama/virus | daun menggulung, keriting |
| `greening` (HLB) | bakteri | belang kuning tidak simetris |
| `hindu_mite` | hama tungau | bercak kuning sepanjang tulang daun |
| `leafminer` | hama ulat | jalur berkelok keperakan |
| `melanose` | jamur | titik coklat kecil timbul, kasar seperti amplas |
| `scab` | jamur | benjolan gabus, daun berkerut |
| `sooty_mold` | jamur | lapisan jelaga hitam |
| `spider_mites` | hama tungau | bintik kuning halus, daun pucat keperakan |
| `yellow_spot` | jamur (kemungkinan *greasy spot*) | bercak kuning, lama-lama coklat |

Kolam hard-negative jeruk (bukan output, dilatih sebagai `_lainnya`): `dry_leaf`, `citrus_pest`, `swallowtail_herbivory`.

Pasangan yang diperkirakan sering tertukar: `early_blight` ↔ `target_spot`, `spider_mites` ↔ `hindu_mite`, `anthracnose` ↔ `die_back`.

---

## 5. Dataset

### 5.1 Sumber dan jumlah mentah

| Dataset | Tanaman | Peran | Gambar mentah | Sumber |
|---|---|---|---:|---|
| PlantVillage (bagian tomat) | tomat | train | 18.204 | [HF mirror](https://huggingface.co/datasets/GVJahnavi/PlantVillage_dataset) · [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC5032846) |
| PlantDoc (semua tanaman, dipakai bagian tomat) | tomat | test | 2.579 | [GitHub](https://github.com/pratikkayal/PlantDoc-Dataset) · [paper](https://arxiv.org/pdf/1911.10317v1.pdf) |
| MangoLeafBD | mangga | train | 4.000 | [Mendeley](https://data.mendeley.com/datasets/hxsnvwty3r/1) · [HF mirror](https://huggingface.co/datasets/Project-AgML/MangoLeafBD_disease_classification) |
| MLD24 | mangga | train | 6.400 | [Mendeley](https://data.mendeley.com/datasets/6dvpywm2m2/1) |
| Mango Leaf Disease (Pabna/Savar) | mangga | test | 15.857 | [Mendeley](https://data.mendeley.com/datasets/7ghdbftp54) |
| Lemon Leaf Disease and Pest | jeruk | train | 17.586 | [Mendeley](https://data.mendeley.com/datasets/8d9fv6kpt3) |
| Rauf et al. (bagian daun) | jeruk | test | 609 | [Mendeley](https://data.mendeley.com/datasets/3f83gxmv57/2) · [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC6731382) |
| **Total 7 dataset awal** | | | **65.235** | |
| `ext_cxt47j6y8j` | mangga | train | lihat 5.3 | [Mendeley](https://data.mendeley.com/datasets/cxt47j6y8j/1) |
| `ext_4fpsnhtvp3` | mangga | train | lihat 5.3 | [Mendeley](https://data.mendeley.com/datasets/4fpsnhtvp3) |
| `ext_fn8dgf4hb5` | mangga | train | lihat 5.3 | [Mendeley](https://data.mendeley.com/datasets/fn8dgf4hb5/1) |

Tiga dataset mangga terakhir ditambahkan di model `mangga-4.x` supaya variasi kebun, kamera, dan cahaya lebih banyak. Sejak versi ini **semua dataset mangga dipakai untuk latih** dan dievaluasi bergantian lewat LODO (tidak ada lagi dataset yang khusus test). Semua data mangga berasal dari **Bangladesh** (MLD24 dari kebun di Kushtia dan Dhaka; Pabna satu sumber dengan MangoLeafBD). Dataset penyakit daun mangga dari Indonesia yang terbuka belum ditemukan.

PlantWild ([HF](https://huggingface.co/datasets/uqtwei2/PlantWild)) disiapkan sebagai test tomat tambahan, tapi belum dipakai.

### 5.2 Dari mentah ke data terpakai (hasil `00_audit`)

| Tanaman | Dibuang | Train (kelas + sehat) | Hard-negative | Test |
|---|---|---:|---:|---:|
| Tomat | 248 duplikat PlantVillage, sisa PlantDoc non-tomat, 12 label konflik | 17.956 | 0 | 732 |
| Mangga | 13.504 augmentasi Pabna, 184 duplikat, 21 label konflik | 10.284 | 0 | 2.273 |
| Jeruk | 2.645 duplikat lemon, 105 label konflik | 13.148 | 1.738 | 609 |
| **Total** | | **41.388** | **1.738** | **3.614** |

Angka ini sebelum QC mask di `01_preprocess`, dan baris mangga masih 3 dataset awal. Jumlah mangga final (6 dataset, setelah QC) ada di 5.3.

### 5.3 Jumlah per kelas

**Tomat** (train: PlantVillage, test: PlantDoc)

| Kelas | Train | Test |
|---|---:|---:|
| bacterial_spot | 2.127 | 107 |
| early_blight | 1.000 | 86 |
| late_blight | 1.901 | 110 |
| leaf_mold | 762 | 90 |
| mosaic_virus | 373 | 54 |
| septoria_leaf_spot | 1.771 | 146 |
| spider_mites | 1.676 | 2 |
| target_spot | 1.404 | 0 |
| yellow_leaf_curl_virus | 5.357 | 74 |
| healthy | 1.585 | 63 |

**Mangga** (6 dataset, semuanya latih + LODO; jumlah setelah audit dan QC, sebelum augmentasi)

| Kelas | MangoLeafBD | MLD24 | Pabna | cxt47j6y8j | 4fpsnhtvp3 | fn8dgf4hb5 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| anthracnose | 474 | 779 | 312 | 919 | 553 | 283 | 3.320 |
| bacterial_canker | 459 | 745 | 303 | 906 | – | – | 2.413 |
| cutting_weevil | 344 | 552 | 260 | – | 545 | – | 1.701 |
| die_back | 492 | 783 | 307 | – | 454 | 214 | 2.250 |
| gall_midge | 491 | 740 | 306 | 912 | 541 | 230 | 3.220 |
| powdery_mildew | 479 | 733 | 157 | 828 | 482 | ~~290~~ | 2.679 |
| sooty_mold | 445 | ~~778~~ | 218 | ~~801~~ | – | – | 663 |
| healthy | 500 | 657 | 248 | 862 | 534 | 246 | 3.047 |
| **Total** | 3.684 | 4.989 | 2.111 | 4.427 | 3.109 | 973 | **19.293** |

Angka dicoret = dibuang di `mangga-4.2` karena labelnya tidak konsisten (lihat 3.4b); totalnya sudah tanpa angka itu (sebelumnya 21.162). Ditambah augmentasi: 57.879 baris (3 per gambar), hanya untuk data latih.

**Jeruk** (train: Lemon, test: Rauf)

| Kelas | Train | Test |
|---|---:|---:|
| algal_leaf_spot | 839 | – |
| anthracnose | 843 | – |
| bacterial_blight | 122 | – |
| black_spot | 695 | 171 |
| canker | 1.490 | 163 |
| curl_leaf | 1.557 | – |
| greening | 1.741 | 204 |
| hindu_mite | 543 | – |
| leafminer | 774 | – |
| melanose | 188 | 13 |
| scab | 333 | – |
| sooty_mold | 1.592 | – |
| spider_mites | 124 | – |
| yellow_spot | 670 | – |
| healthy | 1.637 | 58 |
| *dry_leaf (hard-neg)* | 192 | – |
| *citrus_pest (hard-neg)* | 542 | – |
| *swallowtail_herbivory (hard-neg)* | 1.004 | – |

---

## 6. Hasil model mangga (`mangga-4.2`)

**Ringkasan:** sekitar **93%** benar di foto yang kondisinya mirip data latih, sekitar **62%** di foto dari sumber yang benar-benar baru. Kalau model bilang **Yakin** (≥ 60%), ia benar 84% di foto dari sumber baru.

### 6.1 Lintas dataset (LODO), macro F1

| Dataset ditahan | n | Macro F1 | Balanced acc |
|---|---:|---:|---:|
| ext_4fpsnhtvp3 | 3.109 | 0,492 | 0,450 |
| ext_cxt47j6y8j | 4.427 | 0,547 | 0,533 |
| ext_fn8dgf4hb5 | 973 | 0,614 | 0,611 |
| mango_pabna | 2.111 | 0,824 | 0,846 |
| mangoleafbd | 3.684 | 0,832 | 0,842 |
| mld24 | 4.989 | 0,567 | 0,552 |
| **Rata-rata** | | **0,646** | |

Akurasi gabungan lintas dataset 62,2% (`mangga-4.1`: 0,596 dan 56,3%, tapi di soal ujian yang lebih banyak; perbandingan adil di 3.4b).

### 6.2 Kalibrasi dan status
- Temperature T = 2,75 (model mentah terlalu percaya diri). ECE turun dari 0,209 ke **0,036**.
- Status di lintas dataset (ambang 0,60/0,40):

| Status | Porsi foto | Akurasi |
|---|---:|---:|
| Yakin | 42,2% | 84,4% |
| Ragu | 35,0% | 49,8% |
| Tidak dikenali | 22,8% | 40,1% |

### 6.3 Holdout 20%
Akurasi **92,9%**, macro F1 0,934 (n = 3.852). Per dataset: 82,7% (`ext_cxt47j6y8j`) sampai 98,9% (MangoLeafBD). Status dengan ambang lama 0,70: Yakin 57,1% foto dengan akurasi 99,8%, Ragu 35,2% (88,6%), Tidak dikenali 7,8% (61,3%). Angka untuk ambang 0,60 muncul di run `03_train` berikutnya.

### 6.4 Per penyakit (F1)

| Penyakit | Lintas dataset | Holdout 20% |
|---|---:|---:|
| die_back | 0,91 | 0,99 |
| healthy | 0,78 | 0,95 |
| gall_midge | 0,62 | 0,93 |
| powdery_mildew | 0,62 | 0,90 |
| cutting_weevil | 0,56 | 0,95 |
| anthracnose | 0,53 | 0,91 |
| sooty_mold | 0,52 | 0,98 |
| bacterial_canker | 0,40 | 0,87 |

`bacterial_canker` masih jadi "tempat buangan" tebakan salah (presisi lintas dataset 0,34). `cutting_weevil` presisinya tinggi (0,72) tapi banyak yang terlewat (recall 0,45).

### 6.5 Uji lain
- **Foto internet:** 9/9 daun sehat benar, semuanya status Yakin (75–91%).
- **Fitur paling berpengaruh** (permutation importance): bentuk (solidity, convexity), sebaran warna (lab_a_std, lab_b_std, hue), dan tekstur (LBP). Kelompok lesi tetap paling kecil, artinya deteksi bercak berbasis aturan warna masih terlalu kasar. Ini dasar rencana YOLO di bagian 9.
- **Penjelasan visual** (`07_explain`) dicek ulang dengan model 4.2: daun sehat polos, alasan model masuk akal (powdery/sooty → tekstur, cutting weevil → tepi terpotong).
- Ukuran model: 1,9 MB.

---

## 7. Keterbatasan yang diketahui

- **Celah di test tomat:** `target_spot` tidak punya data test, `spider_mites` cuma 2. Dua kelas ini hanya teruji lewat validasi.
- **Jeruk:** cuma 4 dari 14 penyakit yang punya test lintas dataset. Datanya juga mayoritas **daun lemon**.
- **Mangga dan jeruk berasal dari Bangladesh/Pakistan.** Bisa jadi kurang cocok untuk varietas atau kondisi foto lokal, jadi foto lokal penting sebagai uji akhir.
- **Mangga: selisih besar antara holdout (93%) dan lintas dataset (~62%).** Model masih ikut belajar "gaya foto" tiap dataset. Di aplikasi, foto HP user lebih mirip kondisi lintas dataset, jadi status Ragu akan sering muncul.
- **Label dataset publik tidak konsisten.** Sooty dan powdery sudah diaudit dan dibersihkan (3.4b), tapi kelas lain (terutama canker di `ext_cxt47j6y8j`) belum diaudit dengan cara yang sama.
- **Sooty mangga sekarang hanya dari MangoLeafBD + Pabna** (satu sumber, 663 foto), dan bentuknya bintik/gumpalan hitam, bukan lapisan jelaga tebal. Foto sooty dengan jelaga tebal kemungkinan belum dikenali dengan baik.
- **Kotak gejala masih berbasis aturan warna.** Belum bisa membedakan gejala halus (lapisan tepung/jelaga, bintil) dan kadang masih mengotaki tulang daun.
- **rembg** kadang gagal untuk daun keputihan di atas background putih, dan kadang menyisakan sedikit background putih di tepi daun.
- **MangoLeafBD** punya salinan zoom/rotasi yang tidak tertangkap perceptual hash, jadi skor holdout mangga bisa sedikit optimis.
- **PlantVillage** difoto di lab dengan background seragam, jadi selisih skor ke PlantDoc (foto lapangan) diperkirakan besar.
- **Kelas tipis** (< 200 gambar train): `bacterial_blight`, `spider_mites`, `melanose` (jeruk).
- **QC foto lebih sering menolak `cutting_weevil`** (~28% vs 1–11% kelas mangga lain), karena daun yang terpotong-potong menghasilkan mask yang pecah atau kecil. Di aplikasi, foto daun yang kena kumbang pemotong lebih mungkin jadi `invalid_image`.
- **Test tomat makin tipis setelah QC**, karena hanya ~50% foto PlantDoc yang lolos (foto lapangan).

---

## 8. Output hasil scan

### 8.1 Aturan status

`confidence` adalah probabilitas terkalibrasi kelas teratas (0–1). Di layar ditampilkan sebagai persen, yaitu `round(confidence × 100)`.

| Status | Kondisi | Label di layar | Nama penyakit | Penanganan | Rekomendasi obat |
|---|---|---|---|---|---|
| `confident` | `confidence ≥ 0.60` | **Yakin** | ditampilkan (atau "Sehat") | ✅ | ✅ (kecuali sehat dan penyakit virus) |
| `uncertain` | `0.40 ≤ confidence < 0.60` | **Ragu** | "Kemungkinan: …" + 2 kandidat lain | ✅ non-kimia saja | ❌ disembunyikan |
| `unknown` | `confidence < 0.40` **atau** kelas teratas `_lainnya` | **Tidak dikenali** | "Penyakit Tidak Dikenali" | ✅ umum | ❌ |
| `invalid_image` | QC foto gagal (model tidak dijalankan) | **Foto tidak valid** | – | tips foto ulang | ❌ |

Beberapa aturan tambahan:
- **Hasil sehat:** nama penyakit dan nama ilmiah **tidak ditampilkan**, cukup tulis **"Sehat"**. Kalau statusnya `uncertain`, tampilkan **"Kemungkinan sehat"**.
- **Obat disembunyikan saat `uncertain`,** karena salah tebak penyakit bisa berujung salah semprot bahan kimia. User tetap dapat penanganan budidaya (buang daun sakit, sirkulasi, dll.), saran foto ulang, dan anjuran konsultasi.
- **Penyakit virus** (`yellow_leaf_curl_virus`, `mosaic_virus`) tidak punya obat. Bahan aktif yang tampil hanya untuk serangga penularnya, dan selalu ditandai di `catatan`.

### 8.2 Tampilan hasil scan

| # | Elemen | Sumber data |
|---|---|---|
| 1 | Foto scan | foto asli dari user (cutout 512 boleh disimpan untuk debug) |
| 2 | Nama penyakit: nama awam + nama ilmiah (sembunyikan kalau sehat) | `disease_info.json` |
| 3 | Tanggal scan | server, zona waktu Asia/Jakarta |
| 4 | Penanganan | `disease_info.json` → `penanganan` |
| 5 | Rekomendasi obat: bahan aktif + golongan + **safety_notes**, **tanpa dosis**, plus catatan keamanan umum dan anjuran konsultasi | `disease_info.json` → `rekomendasi_obat`, `umum` |
| 6 | Tingkat keyakinan: persen + label status (Yakin / Ragu / Tidak dikenali) | model |
| 7 | Peringatan foto + saran foto ulang | `predict.photo_warnings` (bagian 8.5) |
| 8 | Penjelasan visual: gambar anotasi, ciri terdeteksi, alasan model | `predict.py` (bagian 8.6) |

Template kalimat keterangan di bawah persentase:

| Status | Template |
|---|---|
| `confident` (penyakit) | "Ciri {ciri} pada daun {tanaman} cocok dengan {nama_awam}." |
| `confident` (sehat) | "Tidak ditemukan gejala penyakit pada daun {tanaman}." |
| `uncertain` | "Gejala mirip {nama_awam}, tapi belum cukup yakin. Coba foto ulang dengan cahaya terang atau konsultasikan ke penyuluh." |
| `unknown` | "Daun tampak bermasalah, tapi polanya tidak cocok dengan penyakit {tanaman} yang dikenali sistem." |
| `invalid_image` | "{alasan}. Foto ulang satu daun di atas kertas/background polos." |

### 8.3 Kontrak respons API

Contoh `confident`:

```json
{
  "scan_id": "a1b2c3",
  "tanggal_scan": "2026-11-24T13:33:00+07:00",
  "tanaman": "tomat",
  "foto_url": "/scans/a1b2c3.jpg",
  "status": "confident",
  "status_label": "Yakin",
  "confidence": 0.96,
  "confidence_pct": 96,
  "hasil": {
    "label": "bacterial_spot",
    "is_healthy": false,
    "nama_awam": "Bercak Daun Bakteri",
    "nama_ilmiah": "Xanthomonas spp. (X. euvesicatoria, X. perforans, dll.)",
    "penyebab": "bakteri",
    "keterangan": "Ciri bercak kecil hitam berair dengan halo kuning pada daun tomat cocok dengan Bercak Daun Bakteri."
  },
  "kandidat": [
    {"label": "bacterial_spot", "nama_awam": "Bercak Daun Bakteri", "confidence_pct": 96},
    {"label": "septoria_leaf_spot", "nama_awam": "Bercak Daun Septoria", "confidence_pct": 2},
    {"label": "target_spot", "nama_awam": "Bercak Target", "confidence_pct": 1}
  ],
  "penanganan": ["Buang dan musnahkan daun bergejala (jangan dijadikan kompos)", "..."],
  "rekomendasi_obat": [
    {
      "bahan_aktif": "tembaga (tembaga hidroksida / tembaga oksiklorida)",
      "golongan": "fungisida & bakterisida kontak",
      "safety_notes": ["Iritasi mata dan kulit: pakai sarung tangan, masker, kacamata", "..."]
    }
  ],
  "catatan_keamanan_umum": ["Gunakan hanya produk yang terdaftar resmi (Kementan) untuk tanaman ini", "..."],
  "anjuran_konsultasi": "Hasil ini adalah perkiraan dari foto. Sebelum memakai bahan kimia, konsultasikan dengan penyuluh pertanian ...",
  "model": {"versi": "tomat-1.0", "prep_version": "1.1", "feature_version": "1.0"}
}
```

Bedanya untuk status lain:

| Field | `uncertain` | `unknown` | `invalid_image` |
|---|---|---|---|
| `hasil.label` | kelas teratas | `"tak_terdeteksi"` | `null` |
| `hasil.nama_awam` | "Kemungkinan: {nama_awam}" | "Penyakit Tidak Dikenali" | `null` |
| `kandidat` | top-3 | top-3 (informasi saja) | `[]` |
| `rekomendasi_obat` | `[]` | `[]` | `[]` |
| `confidence` | 0.40–0.69 | < 0.40 | `null` |
| tambahan | – | – | `"alasan": ["daun_terpotong_tepi"]`, `"alasan_teks": ["daun terpotong di tepi foto ..."]` |

### 8.4 Knowledge base (`disease_info.json`)

Satu entri per kelas (30 penyakit + 3 sehat) plus bagian `umum` (entri `tak_terdeteksi`, catatan keamanan umum, anjuran konsultasi). Isi tiap entri: `nama_awam`, `nama_ilmiah`, `penyebab`, `ciri`, `penanganan[]`, `rekomendasi_obat[]`.

Aturan isinya:
- **Tanpa dosis atau takaran.** User diarahkan ke label kemasan dan penyuluh.
- **Setiap bahan aktif wajib punya `safety_notes`.**
- Yang ditulis **nama bahan aktif, bukan merek dagang.**
- Isinya **perlu direview penyuluh/ahli proteksi tanaman** sebelum aplikasi dirilis, terutama `yellow_spot` (identitas penyakitnya belum pasti).

### 8.5 Peringatan kualitas foto

Selain `invalid_image` (foto **ditolak**), ada **peringatan halus**: hasil scan tetap keluar, tapi user disarankan foto ulang. Field-nya ada di semua respons:

```json
"peringatan": [
  {"kode": "daun_terpotong", "pesan": "Sebagian daun terpotong di tepi foto. Usahakan seluruh daun masuk ke dalam frame."}
],
"saran_foto_ulang": true
```

| Kode | Kondisi (ambang di `predict.WARN`) | Pesan singkat |
|---|---|---|
| `daun_terpotong` | > 5% keliling foto tertutup daun (di atas 30% → ditolak) | seluruh daun harus masuk frame |
| `daun_terlalu_jauh` | daun < 8% luas foto | dekatkan kamera |
| `terlalu_dekat` | daun > 80% luas foto | mundurkan kamera, sisakan background polos |
| `background_ramai` | batas daun kurang tegas (`soft` > 0,12) | pakai kertas / background polos |
| `foto_buram` | variansi Laplacian di dalam daun < 25 | pegang kamera stabil, fokus ke daun |
| `terlalu_gelap` | kecerahan rata-rata daun < 0,22 | foto di tempat lebih terang |
| `silau` | > 12% piksel daun hampir putih | hindari cahaya langsung / flash |

`saran_foto_ulang` bernilai `true` kalau ada peringatan, atau kalau statusnya `uncertain` / `unknown`. Ambang peringatan **belum disetel dengan data nyata**, terutama `foto_buram`, jadi perlu dicek dengan foto HP sungguhan lalu digeser kalau terlalu sering atau terlalu jarang muncul.

### 8.6 Penjelasan visual

Kalau `scan(..., with_explain=True)`, respons ditambah tiga field (cara kerjanya di bagian 3.6):

```json
"ciri_terdeteksi": [
  {"kode": "bercak", "teks": "14 bintik kecil dan 9 bercak, dominan warna gelap", "jumlah": 23},
  {"kode": "coklat", "teks": "area coklat/kering sekitar 92% permukaan daun", "porsi": 0.92},
  {"kode": "lubang", "teks": "1 lubang pada daun", "jumlah": 1}
],
"alasan_model": [
  {"kode": "sebaran_warna", "teks": "sebaran warna daun", "kontribusi_pct": 54},
  {"kode": "tekstur", "teks": "tekstur permukaan (kasar/berbubuk/berbintil)", "kontribusi_pct": 49},
  {"kode": "hijau", "teks": "proporsi warna hijau daun", "kontribusi_pct": 19}
],
"gambar_anotasi": "iVBORw0KGgo... (PNG base64)"
```

| Field | Isi | Kalau hasilnya sehat |
|---|---|---|
| `ciri_terdeteksi` | daftar gejala yang terlihat (kode: `bercak`, `putih`, `gelap`, `coklat`, `kuning`, `lubang`) | `[{"kode": "tidak_ada", "teks": "tidak ada gejala penyakit yang menonjol"}]` |
| `alasan_model` | maks 3 kelompok fitur yang paling mendorong keputusan, dengan `kontribusi_pct` | `[]` |
| `gambar_anotasi` | PNG base64 512×512: kotak kuning = bintik, merah = bercak | cutout polos tanpa kotak |

Frontend cukup menampilkan `gambar_anotasi` di bawah foto asli, lalu `ciri_terdeteksi[].teks` dan `alasan_model[].teks` sebagai daftar. `kontribusi_pct` boleh ditampilkan sebagai bar kecil.

---

## 9. Rencana berikutnya

### 9.1 YOLO untuk deteksi gejala (ekstraksi, bukan diagnosis)
YOLO dilatih mengotaki **gejala umum**, bukan nama penyakit, supaya keputusan akhir tetap di ML klasik sesuai aturan dosen. Kelas rencana:

| Kelas YOLO | Ciri | Biasanya terkait |
|---|---|---|
| `bercak` | noda coklat/hitam tidak beraturan, agak besar | anthracnose |
| `bintik` | noda kecil gelap, kadang bersudut atau berhalo kuning | canker |
| `bintil` | benjolan kecil menonjol | gall midge |
| `lapisan_putih` | seperti tepung | powdery mildew |
| `lapisan_hitam` | seperti jelaga | sooty mold |
| `area_kering` | bagian coklat kering, biasanya dari ujung | die back |
| `potongan` | daun terpotong atau bolong | cutting weevil |

Hasil YOLO diubah jadi fitur per kelas (jumlah kotak, total luas, ukuran rata-rata/terbesar, confidence, posisi, warna di dalam kotak dari piksel) lalu digabung dengan 60 fitur lama untuk HGB. Kotak YOLO juga menggantikan kotak berbasis aturan di `gambar_anotasi`. Labeling bertahap di Roboflow: batch 1 = 300 foto cutout (40 per penyakit + 20 sehat, notebook `08_yolo_sampel`), lalu batch berikutnya untuk kelas yang lemah dengan bantuan pre-label dari YOLO batch sebelumnya.
### 9.2 Lainnya
- **Data tambahan mangga** (cek duplikat dulu di `00_audit`): Mendeley `7ncn6p98g6` (ada foto smartphone) dan MLDID. Dataset Roboflow lain lebih cocok sebagai uji independen.
- **Tomat dan jeruk** dilatih ulang dengan pipeline yang sama (`02b` lalu `03_train`).
- **Ambang peringatan foto** disetel ulang dengan foto HP sungguhan.
