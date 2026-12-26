
import 'dart:typed_data';

import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';
import '../../../core/storage/token_storage.dart';
import '../models/user_model.dart';

class UserService {
  final ApiClient _apiClient = ApiClient();

  Future<UserModel> getCurrentUser() async {
    return _parseUser(await _apiClient.get(ApiConfig.me));
  }

  Future<UserModel> updateFullName(String fullName) async {
    return _parseUser(
      await _apiClient.patch(ApiConfig.me, {'full_name': fullName}),
    );
  }

  /// Mengganti kata sandi. Backend mencabut semua sesi dan mengirim token
  /// baru, jadi token itu wajib disimpan agar pengguna tidak ikut keluar.
  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    final response = await _apiClient.patch(ApiConfig.me, {
      'current_password': currentPassword,
      'new_password': newPassword,
    });
    final data = response['data'];
    final tokens = data is Map ? data['tokens'] : null;

    if (tokens is! Map) {
      throw Exception('Token baru dari server tidak valid.');
    }

    await TokenStorage.saveTokens(
      accessToken: tokens['access_token'].toString(),
      refreshToken: tokens['refresh_token'].toString(),
    );
  }

  Future<UserModel> uploadAvatar({
    required Uint8List bytes,
    required String fileName,
  }) async {
    return _parseUser(
      await _apiClient.uploadFile(
        endpoint: ApiConfig.avatar,
        fileField: 'photo',
        bytes: bytes,
        fileName: fileName,
      ),
    );
  }

  /// Status tiap jenis notifikasi (`enabled` di notification-settings).
  Future<Map<String, bool>> getNotifications() async {
    return _parseEnabled(await _apiClient.get(ApiConfig.notificationSettings));
  }

  /// Menyalakan atau mematikan semua jenis di [types] sekaligus.
  Future<Map<String, bool>> setNotifications(
    Iterable<String> types,
    bool enabled,
  ) async {
    return _parseEnabled(
      await _apiClient.patch(ApiConfig.notificationSettings, {
        'enabled': {for (final type in types) type: enabled},
      }),
    );
  }

  Map<String, bool> _parseEnabled(Map<String, dynamic> response) {
    final data = response['data'];
    final enabled = data is Map ? data['enabled'] : null;

    if (enabled is! Map) {
      throw Exception('Format pengaturan notifikasi tidak valid.');
    }

    return enabled.map((key, value) => MapEntry('$key', value == true));
  }

  UserModel _parseUser(Map<String, dynamic> response) {
    final data = response['data'];

    if (data is! Map<String, dynamic>) {
      throw Exception('Format data profil pengguna tidak valid.');
    }

    return UserModel.fromJson(data);
  }
}
