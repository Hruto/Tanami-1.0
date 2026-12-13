import 'package:flutter/foundation.dart';

/// Alamat API Tanami.
///
/// Urutan penentuan:
/// 1. `--dart-define=API_BASE_URL=...` (paling diutamakan).
/// 2. Android: `http://127.0.0.1:8000/api/v1`, dipakai bersama
///    `adb reverse tcp:8000 tcp:8000` (HP fisik lewat USB maupun emulator).
/// 3. Desktop/web: `http://127.0.0.1:8000/api/v1`.
///
/// Contoh untuk emulator Android tanpa `adb reverse`:
///
/// ```bash
/// flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1
/// ```
///
/// Contoh untuk HP lewat Wi-Fi (ganti dengan IP laptop):
///
/// ```bash
/// flutter run --dart-define=API_BASE_URL=http://192.168.1.10:8000/api/v1
/// ```
class ApiConfig {
  ApiConfig._();

  static const String _override = String.fromEnvironment('API_BASE_URL');

  static String get baseUrl {
    if (_override.isNotEmpty) {
      return _override;
    }

    return 'http://127.0.0.1:8000/api/v1';
  }

  /// Alamat server tanpa `/api/v1` dan tanpa tanda `?` / `/` di belakang.
  /// Dipakai untuk melengkapi URL gambar relatif (mis. `/media/...`).
  ///
  /// Catatan: `Uri.replace(query: '')` menghasilkan `http://host:8000?`
  /// (query kosong tetap dicetak sebagai `?`), sehingga URL gambar menjadi
  /// `http://host:8000?/media/foto.jpg` dan tidak pernah termuat. Karena itu
  /// alamat dibangun langsung dari scheme, host, dan port.
  static String get origin {
    final uri = Uri.parse(baseUrl);

    return Uri(
      scheme: uri.scheme,
      host: uri.host,
      port: uri.hasPort ? uri.port : null,
    ).toString();
  }

  static const Set<String> _loopbackHosts = {
    'localhost',
    '127.0.0.1',
    '10.0.2.2',
    '0.0.0.0',
  };

  /// Mengubah URL gambar dari backend menjadi URL absolut yang bisa dijangkau
  /// perangkat. URL absolut dikembalikan apa adanya, kecuali bila host-nya
  /// alamat lokal (`localhost`, `127.0.0.1`, ...) yang berbeda dari host API:
  /// hostnya disamakan dengan `baseUrl` agar foto tetap bisa dimuat.
  static String? resolveMediaUrl(String? url) {
    if (url == null || url.trim().isEmpty) return null;

    final value = url.trim();

    if (value.startsWith('http://') || value.startsWith('https://')) {
      final parsed = Uri.tryParse(value);
      final api = Uri.parse(baseUrl);

      if (parsed != null &&
          _loopbackHosts.contains(parsed.host) &&
          parsed.host != api.host) {
        return Uri(
          scheme: api.scheme,
          host: api.host,
          port: api.hasPort ? api.port : null,
          path: parsed.path,
          query: parsed.hasQuery ? parsed.query : null,
        ).toString();
      }

      return value;
    }

    return value.startsWith('/') ? '$origin$value' : '$origin/$value';
  }

  // Auth
  static String get register => '$baseUrl/auth/register';
  static String get login => '$baseUrl/auth/login';
  static String get refresh => '$baseUrl/auth/refresh';
  static String get logout => '$baseUrl/auth/logout';

  // Pengguna
  static String get me => '$baseUrl/users/me';
  static String get avatar => '$baseUrl/users/me/avatar';
  static String get notificationSettings =>
      '$baseUrl/users/me/notification-settings';

  // Beranda
  static String get home => '$baseUrl/home';

  // Kebun dan tanaman
  static String get farms => '$baseUrl/farms';
  static String get plants => '$baseUrl/plants';
  static String get regionSearch => '$baseUrl/regions/search';
  static String farmPlants(String farmId) => '$baseUrl/farms/$farmId/plants';
  static String farmPlantsWithPhoto(String farmId) =>
      '$baseUrl/farms/$farmId/plants/with-photo';
  static String farmWeather(String farmId) =>
      '$baseUrl/farms/$farmId/weather';
  static String plant(String plantId) => '$baseUrl/plants/$plantId';

  // Scan penyakit
  static String get scans => '$baseUrl/scans';
  static String scan(String scanId) => '$baseUrl/scans/$scanId';

  // Pengingat
  static String get reminders => '$baseUrl/reminders';
}
