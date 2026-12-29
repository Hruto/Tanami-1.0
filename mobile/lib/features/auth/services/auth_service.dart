import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';
import '../../../core/storage/token_storage.dart';
import '../../notification/services/push_service.dart';

import '../models/auth_response.dart';
import '../models/login_request.dart';
import '../models/register_request.dart';

class AuthService {
  final ApiClient _apiClient = ApiClient();

  // Register
  Future<AuthResponse> register(
    RegisterRequest request,
  ) async {
    final response = await _apiClient.post(
      ApiConfig.register,
      request.toJson(),
      requiresAuth: false,
    );

    // Setelah daftar, pengguna diarahkan ke halaman masuk (lihat RegisterPage).
    // Token tidak disimpan di sini supaya aplikasi tidak terlihat "sudah masuk"
    // bila pengguna menutup aplikasi sebelum login.
    final data = response['data'];

    if (data is! Map<String, dynamic>) {
      throw Exception('Respons pendaftaran dari server tidak valid.');
    }

    return AuthResponse.fromJson(data);
  }

  // Login
  Future<AuthResponse> login(
    LoginRequest request,
  ) async {
    final response = await _apiClient.post(
      ApiConfig.login,
      request.toJson(),
      requiresAuth: false,
    );

    return _saveSession(response);
  }

  // Logout: cabut sesi di server, lalu hapus token di perangkat.
  //
  // Token lokal selalu dihapus, bahkan bila server tidak terjangkau, agar
  // pengguna tidak terjebak di akun yang sudah ingin ditinggalkan.
  Future<void> logout() async {
    // Lebih dulu, karena butuh token akses yang masih berlaku.
    await PushService.instance.stop();

    final refreshToken = await TokenStorage.getRefreshToken();

    try {
      if (refreshToken != null && refreshToken.isNotEmpty) {
        await _apiClient.post(
          ApiConfig.logout,
          {'refresh_token': refreshToken},
          // Tanpa token akses: token kedaluwarsa akan memicu refresh, dan
          // refresh token yang hendak dicabut keburu diganti.
          requiresAuth: false,
        );
      }
    } catch (_) {
      // Diabaikan: sesi di server akan kedaluwarsa sendiri.
    } finally {
      await TokenStorage.clearTokens();
    }
  }

  // Apakah ada token tersimpan di perangkat.
  Future<bool> hasStoredSession() async {
    final token = await TokenStorage.getRefreshToken();

    return token != null && token.isNotEmpty;
  }

  Future<AuthResponse> _saveSession(Map<String, dynamic> response) async {
    final data = response['data'];

    if (data is! Map<String, dynamic>) {
      throw Exception('Respons autentikasi dari server tidak valid.');
    }

    final authResponse = AuthResponse.fromJson(data);

    await TokenStorage.saveTokens(
      accessToken: authResponse.accessToken,
      refreshToken: authResponse.refreshToken,
    );

    return authResponse;
  }
}
