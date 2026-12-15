
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';
import '../../../core/storage/token_storage.dart';
import '../models/scan_result.dart';

class DiseaseApiService {
  final ApiClient _apiClient = ApiClient();

  String get _scansEndpoint => '${ApiConfig.baseUrl}/scans';

  /// Mengirim foto daun ke POST /scans.
  Future<ScanResult> scanLeaf({
    required String plantId,
    required Uint8List imageBytes,
    required String fileName,
  }) async {
    final file = http.MultipartFile.fromBytes(
      'image',
      imageBytes,
      filename: fileName,
    );

    final response = await _apiClient.uploadFile(
      endpoint: _scansEndpoint,
      file: file,
      fields: {
        'type': 'disease',
        'plant_id': plantId,
        'captured_at': DateTime.now().toUtc().toIso8601String(),
      },
    );

    final data = response['data'];

    if (data is! Map) {
      throw Exception('Hasil scan dari server tidak valid.');
    }

    return ScanResult.fromJson(
      Map<String, dynamic>.from(data),
    );
  }

  /// Mengirim feedback hasil scan menggunakan PUT.
  Future<void> sendFeedback({
    required String scanId,
    required bool correct,
    String? comment,
  }) async {
    final token = await TokenStorage.getAccessToken();

    if (token == null || token.isEmpty) {
      throw Exception(
        'Access token tidak ditemukan. Silakan login kembali.',
      );
    }

    final response = await http.put(
      Uri.parse('$_scansEndpoint/$scanId/feedback'),
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'Authorization': 'Bearer $token',
      },
      body: jsonEncode({
        'value': correct ? 'correct' : 'incorrect',
        if (comment != null && comment.trim().isNotEmpty)
          'comment': comment.trim(),
      }),
    );

    _handlePutResponse(response);
  }

  /// Petani mengonfirmasi penyakit.
  Future<void> confirmDisease(String scanId) async {
    await _apiClient.post(
      '$_scansEndpoint/$scanId/confirm-disease',
      {},
    );
  }

  /// Mengambil riwayat scan satu tanaman.
  Future<List<ScanHistoryItem>> getPlantScans(
    String plantId, {
    int limit = 10,
  }) async {
    final response = await _apiClient.get(
      '$_scansEndpoint?plant_id=$plantId&limit=$limit',
    );

    final data = response['data'];

    if (data is! List) {
      throw Exception('Format riwayat scan tidak valid.');
    }

    return data.map((item) {
      if (item is! Map) {
        throw Exception('Data riwayat scan tidak valid.');
      }

      return ScanHistoryItem.fromJson(
        Map<String, dynamic>.from(item),
      );
    }).toList();
  }

  void _handlePutResponse(http.Response response) {
    if (response.statusCode >= 200 &&
        response.statusCode < 300) {
      return;
    }

    dynamic body;

    if (response.body.isNotEmpty) {
      try {
        body = jsonDecode(response.body);
      } catch (_) {
        throw Exception(
          'Response server bukan JSON yang valid.',
        );
      }
    }

    if (body is Map<String, dynamic>) {
      final detail = body['detail'];
      final message = body['message'];

      if (detail is String) {
        throw Exception(detail);
      }

      if (message is String) {
        throw Exception(message);
      }

      final error = body['error'];

      if (error is Map && error['message'] is String) {
        throw Exception(error['message']);
      }
    }

    throw Exception('Terjadi kesalahan saat mengirim feedback.');
  }
}
