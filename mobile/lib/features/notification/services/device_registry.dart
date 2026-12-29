import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';

/// Mendaftarkan dan melepas HP ini sebagai penerima notifikasi di backend.
class DeviceRegistry {
  static const String _deviceIdKey = 'push_device_id';

  final ApiClient _api = ApiClient();

  /// Aman dipanggil berulang: backend memindahkan token yang sama ke akun
  /// yang sedang masuk, bukan membuat baris baru.
  Future<void> register(String fcmToken) async {
    final response = await _api.post(ApiConfig.devices, {
      'fcm_token': fcmToken,
      'platform': 'android',
    });
    final data = response['data'];
    final id = data is Map<String, dynamic> ? data['id']?.toString() : null;

    if (id == null) return;

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_deviceIdKey, id);
  }

  Future<void> unregister() async {
    final prefs = await SharedPreferences.getInstance();
    final id = prefs.getString(_deviceIdKey);

    if (id == null) return;

    await prefs.remove(_deviceIdKey);
    await _api.delete(ApiConfig.device(id));
  }

  /// Melupakan pendaftaran tanpa memanggil backend (sesi sudah berakhir).
  Future<void> forget() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_deviceIdKey);
  }
}
