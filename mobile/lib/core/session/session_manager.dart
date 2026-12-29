import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

import '../api/api_config.dart';
import '../storage/token_storage.dart';
/// Mengurus sesi login: pembaruan token otomatis dan keluar paksa saat sesi
/// sudah tidak bisa dipulihkan.
class SessionManager {
  SessionManager._();

  /// Dipasang ke `MaterialApp.navigatorKey` agar sesi yang berakhir bisa
  /// mengarahkan pengguna ke halaman awal dari mana saja.
  static final GlobalKey<NavigatorState> navigatorKey =
      GlobalKey<NavigatorState>();

  static Future<bool>? _refreshing;
  static bool _redirecting = false;

  /// Dipanggil setelah sesi habis, mis. untuk mematikan notifikasi HP ini.
  static Future<void> Function()? onSessionExpired;

  /// Memperbarui token memakai refresh token yang tersimpan.
  ///
  /// Beberapa permintaan yang gagal 401 bersamaan hanya memicu satu
  /// pembaruan: semuanya menunggu hasil yang sama.
  static Future<bool> refreshTokens() {
    return _refreshing ??= _doRefresh().whenComplete(() {
      _refreshing = null;
    });
  }

  static Future<bool> _doRefresh() async {
    final refreshToken = await TokenStorage.getRefreshToken();

    if (refreshToken == null || refreshToken.isEmpty) {
      return false;
    }

    try {
      final response = await http
          .post(
            Uri.parse(ApiConfig.refresh),
            headers: const {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
            },
            body: jsonEncode({'refresh_token': refreshToken}),
          )
          .timeout(const Duration(seconds: 20));

      if (response.statusCode < 200 || response.statusCode >= 300) {
        return false;
      }

      final decoded = jsonDecode(response.body);
      final data = decoded is Map<String, dynamic> ? decoded['data'] : null;

      if (data is! Map<String, dynamic>) {
        return false;
      }

      final newAccess = data['access_token']?.toString();
      final newRefresh = data['refresh_token']?.toString();

      if (newAccess == null || newRefresh == null) {
        return false;
      }

      await TokenStorage.saveTokens(
        accessToken: newAccess,
        refreshToken: newRefresh,
      );

      return true;
    } catch (_) {
      // Jaringan putus bukan berarti sesi habis. Token lama dibiarkan dan
      // permintaan asal akan gagal dengan pesan jaringan.
      return false;
    }
  }

  /// Menghapus token dan membawa pengguna kembali ke halaman awal.
  static Future<void> expireSession() async {
    await TokenStorage.clearTokens();

    if (_redirecting) return;
    _redirecting = true;

    final navigator = navigatorKey.currentState;

    navigator?.pushNamedAndRemoveUntil('/', (route) => false);

    final context = navigatorKey.currentContext;

    if (context != null && context.mounted) {
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        const SnackBar(
          content: Text('Sesi kamu berakhir. Silakan masuk kembali.'),
        ),
      );
    }

    _redirecting = false;

    // Tidak ditunggu: pengguna tidak perlu menahan layar demi urusan ini.
    final onExpired = onSessionExpired;

    if (onExpired != null) unawaited(onExpired());
  }
}
