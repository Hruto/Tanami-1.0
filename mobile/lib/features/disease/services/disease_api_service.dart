import 'dart:typed_data';

import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';
import '../models/scan_result.dart';

class DiseaseApiService {
  final ApiClient _apiClient = ApiClient();

  String get _scansEndpoint => ApiConfig.scans;

  /// Mengirim foto daun ke POST /scans.
  Future<ScanResult> scanLeaf({
    required String plantId,
    required String clientUuid,
    required Uint8List imageBytes,
    required String fileName,
  }) async {
    final response = await _apiClient.uploadFile(
      endpoint: _scansEndpoint,
      fileField: 'image',
      bytes: imageBytes,
      fileName: fileName,
      fields: {
        'type': 'disease',
        'plant_id': plantId,
        'client_uuid': clientUuid,
        'captured_at': DateTime.now().toUtc().toIso8601String(),
      },
    );

    final data = response['data'];

    if (data is! Map) {
      throw Exception('Hasil scan dari server tidak valid.');
    }

    return ScanResult.fromJson(Map<String, dynamic>.from(data));
  }

  /// Mengirim feedback hasil scan menggunakan PUT.
  Future<void> sendFeedback({
    required String scanId,
    required bool correct,
    String? comment,
  }) async {
    await _apiClient.put(
      '$_scansEndpoint/$scanId/feedback',
      {
        'value': correct ? 'correct' : 'incorrect',
        if (comment != null && comment.trim().isNotEmpty)
          'comment': comment.trim(),
      },
    );
  }

  /// Petani mengonfirmasi penyakit.
  Future<void> confirmDisease(String scanId) async {
    await _apiClient.post('$_scansEndpoint/$scanId/confirm-disease', {});
  }

  /// Mengambil detail satu scan untuk dibuka dari riwayat.
  Future<ScanResult> getScanDetail(String scanId) async {
    final response = await _apiClient.get('$_scansEndpoint/$scanId');
    final data = response['data'];

    if (data is! Map) {
      throw Exception('Detail scan tidak valid.');
    }

    return ScanResult.fromJson(Map<String, dynamic>.from(data));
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

      return ScanHistoryItem.fromJson(Map<String, dynamic>.from(item));
    }).toList();
  }
}