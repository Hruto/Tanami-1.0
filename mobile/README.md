# Tanami mobile

Aplikasi Flutter untuk petani. Backend: [`../tanami-backend`](../tanami-backend/README.md).

## Menjalankan di HP lewat USB

```powershell
adb reverse tcp:8000 tcp:8000
flutter run
```

Alamat backend lain (mis. lewat Wi-Fi): lihat komentar di `lib/core/api/api_config.dart`.

## Notifikasi push (Firebase)

Tanpa langkah ini aplikasi tetap jalan, hanya notifikasinya mati.

1. Di [Firebase Console](https://console.firebase.google.com), buat proyek dan tambahkan aplikasi Android dengan nama paket `com.example.mobile`.
2. Unduh `google-services.json` ke `mobile/android/app/`. Berkas ini diabaikan git; bagikan langsung ke anggota tim.
3. Project settings -> Service accounts -> **Generate new private key**. Simpan di luar repo. Berkas ini rahasia: jangan di-commit, dikirim ke grup, atau dilampirkan ke Trello.
4. Jalankan backend dengan kunci itu, dari **proyek Firebase yang sama**:

   ```powershell
   cd tanami-backend
   $env:TANAMI_FCM_CREDENTIALS_FILE = "C:\kunci\tanami-firebase.json"
   .venv\Scripts\python scripts\dev_server.py
   ```

   Harus tercetak `Push: FcmV1PushProvider`.
5. Jalankan aplikasi di HP, masuk, lalu pilih **Nyalakan** saat ditanya soal pengingat.

Menguji pengiriman:

- Lewat seluruh alur: kirim pengumuman dari `tanami-admin` (akun `admin`). `dev_server.py` mengirimnya dalam sekitar 10 detik, kecuali pada jam tenang 21.00-05.00.
- Langsung ke satu HP: `python scripts/send_test_push.py <token>`; tokennya tercetak sebagai `Token FCM:` di log `flutter run`.

Coba tiga keadaan: aplikasi terbuka, di latar belakang, dan ditutup dari daftar aplikasi terbaru. Aplikasi yang dimatikan lewat **Paksa berhenti** memang tidak menerima push sampai dibuka lagi.

Kodenya ada di `lib/features/notification/services/`.
