import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../session/session_manager.dart';
import '../storage/token_storage.dart';
import 'api_exception.dart';

/// Klien HTTP tunggal untuk seluruh aplikasi.
///
/// - Semua respons sukses dikembalikan sebagai `Map` (amplop `{"data": ...}`).
/// - Semua kegagalan dilempar sebagai [ApiException] dengan pesan Indonesia.
/// - Permintaan yang gagal 401 diulang sekali setelah token diperbarui.
class ApiClient {
  static const Duration _timeout = Duration(seconds: 30);
  static const Duration _uploadTimeout = Duration(seconds: 90);

  // GET
  Future<Map<String, dynamic>> get(
    String endpoint, {
    bool requiresAuth = true,
  }) {
    return _sendJson(
      'GET',
      endpoint,
      requiresAuth: requiresAuth,
    );
  }

  // POST (JSON)
  Future<Map<String, dynamic>> post(
    String endpoint,
    Map<String, dynamic>? body, {
    bool requiresAuth = true,
  }) {
    return _sendJson(
      'POST',
      endpoint,
      body: body,
      requiresAuth: requiresAuth,
    );
  }

  // PATCH (JSON)
  Future<Map<String, dynamic>> patch(
    String endpoint,
    Map<String, dynamic> body, {
    bool requiresAuth = true,
  }) {
    return _sendJson(
      'PATCH',
      endpoint,
      body: body,
      requiresAuth: requiresAuth,
    );
  }

  // PUT (JSON)
  Future<Map<String, dynamic>> put(
    String endpoint,
    Map<String, dynamic> body, {
    bool requiresAuth = true,
  }) {
    return _sendJson(
      'PUT',
      endpoint,
      body: body,
      requiresAuth: requiresAuth,
    );
  }

  // DELETE
  Future<Map<String, dynamic>> delete(
    String endpoint, {
    bool requiresAuth = true,
  }) {
    return _sendJson(
      'DELETE',
      endpoint,
      requiresAuth: requiresAuth,
    );
  }

  // MULTIPART: satu berkas gambar ditambah field teks.
  //
  // Berkas dibuat ulang untuk setiap percobaan karena MultipartFile hanya
  // bisa dibaca sekali, sedangkan permintaan 401 perlu dikirim ulang.
  Future<Map<String, dynamic>> uploadFile({
    required String endpoint,
    required String fileField,
    required Uint8List bytes,
    required String fileName,
    Map<String, String>? fields,
    String method = 'POST',
    bool requiresAuth = true,
  }) {
    return _execute(
      requiresAuth: requiresAuth,
      timeout: _uploadTimeout,
      send: (headers) async {
        final request = http.MultipartRequest(method, Uri.parse(endpoint));

        request.headers.addAll(headers);

        if (fields != null) {
          request.fields.addAll(fields);
        }

        request.files.add(
          http.MultipartFile.fromBytes(
            fileField,
            bytes,
            filename: fileName,
          ),
        );

        final streamed = await request.send();

        return http.Response.fromStream(streamed);
      },
    );
  }

  // MULTIPART tanpa berkas (mis. create tanaman tanpa foto).
  Future<Map<String, dynamic>> postForm(
    String endpoint,
    Map<String, String> fields, {
    bool requiresAuth = true,
  }) {
    return _execute(
      requiresAuth: requiresAuth,
      timeout: _timeout,
      send: (headers) async {
        final request = http.MultipartRequest('POST', Uri.parse(endpoint));

        request.headers.addAll(headers);
        request.fields.addAll(fields);

        final streamed = await request.send();

        return http.Response.fromStream(streamed);
      },
    );
  }

  Future<Map<String, dynamic>> _sendJson(
    String method,
    String endpoint, {
    Map<String, dynamic>? body,
    required bool requiresAuth,
  }) {
    return _execute(
      requiresAuth: requiresAuth,
      timeout: _timeout,
      send: (headers) {
        final request = http.Request(method, Uri.parse(endpoint));

        request.headers.addAll(headers);
        request.headers['Content-Type'] = 'application/json';

        if (body != null) {
          request.body = jsonEncode(body);
        }

        return request.send().then(http.Response.fromStream);
      },
    );
  }

  Future<Map<String, dynamic>> _execute({
    required bool requiresAuth,
    required Duration timeout,
    required Future<http.Response> Function(Map<String, String> headers) send,
  }) async {
    var response = await _attempt(
      requiresAuth: requiresAuth,
      timeout: timeout,
      send: send,
    );

    if (response.statusCode == 401 && requiresAuth) {
      final refreshed = await SessionManager.refreshTokens();

      if (refreshed) {
        response = await _attempt(
          requiresAuth: requiresAuth,
          timeout: timeout,
          send: send,
        );
      }

      if (response.statusCode == 401) {
        await SessionManager.expireSession();

        throw const ApiException(
          'Sesi kamu berakhir. Silakan masuk kembali.',
          statusCode: 401,
          code: 'session_expired',
        );
      }
    }

    return _handleResponse(response);
  }

  Future<http.Response> _attempt({
    required bool requiresAuth,
    required Duration timeout,
    required Future<http.Response> Function(Map<String, String> headers) send,
  }) async {
    final headers = await _buildHeaders(requiresAuth: requiresAuth);

    try {
      return await send(headers).timeout(timeout);
    } on TimeoutException {
      throw const ApiException(
        'Server terlalu lama merespons. Periksa koneksi lalu coba lagi.',
      );
    } catch (e) {
      debugPrint('Permintaan gagal: $e');

      throw const ApiException(
        'Tidak dapat terhubung ke server. Periksa koneksi internet kamu.',
      );
    }
  }

  Future<Map<String, String>> _buildHeaders({
    required bool requiresAuth,
  }) async {
    final headers = <String, String>{
      'Accept': 'application/json',
    };

    if (requiresAuth) {
      final accessToken = await TokenStorage.getAccessToken();

      if (accessToken == null || accessToken.isEmpty) {
        await SessionManager.expireSession();

        throw const ApiException(
          'Sesi kamu berakhir. Silakan masuk kembali.',
          statusCode: 401,
          code: 'session_expired',
        );
      }

      headers['Authorization'] = 'Bearer $accessToken';
    }

    return headers;
  }

  Map<String, dynamic> _handleResponse(http.Response response) {
    dynamic responseBody;

    if (response.body.isNotEmpty) {
      try {
        responseBody = jsonDecode(utf8.decode(response.bodyBytes));
      } catch (_) {
        if (response.statusCode >= 200 && response.statusCode < 300) {
          throw ApiException(
            'Respons server bukan JSON yang valid.',
            statusCode: response.statusCode,
          );
        }
      }
    }

    if (response.statusCode >= 200 && response.statusCode < 300) {
      if (response.statusCode == 204 || response.body.isEmpty) {
        return {};
      }

      if (responseBody is Map<String, dynamic>) {
        return responseBody;
      }

      throw ApiException(
        'Format respons server tidak valid.',
        statusCode: response.statusCode,
      );
    }

    throw _toException(response.statusCode, responseBody);
  }

  ApiException _toException(int statusCode, dynamic body) {
    String message = 'Terjadi kesalahan pada server.';
    String? code;
    Map<String, dynamic>? details;

    if (body is Map<String, dynamic>) {
      final error = body['error'];

      if (error is Map<String, dynamic>) {
        if (error['message'] is String) {
          message = error['message'] as String;
        }

        code = error['code']?.toString();

        if (error['details'] is Map<String, dynamic>) {
          details = error['details'] as Map<String, dynamic>;
        }
      } else if (body['detail'] is String) {
        message = body['detail'] as String;
      } else if (body['detail'] is List) {
        message = (body['detail'] as List).map((item) {
          if (item is Map<String, dynamic>) {
            return item['msg']?.toString() ?? item.toString();
          }

          return item.toString();
        }).join(', ');
      } else if (body['message'] is String) {
        message = body['message'] as String;
      }
    } else if (statusCode >= 500) {
      message = 'Server sedang bermasalah. Coba lagi beberapa saat lagi.';
    }

    return ApiException(
      message,
      statusCode: statusCode,
      code: code,
      details: details,
    );
  }
}
