import 'package:flutter/foundation.dart';

import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';
import '../../../core/util/format_utils.dart';
import '../models/plant_extras.dart';
import '../models/plant_model.dart';

class PlantService {
  final ApiClient _apiClient = ApiClient();

  /// Daftar tanaman sebuah kebun.
  ///
  /// `active`: tanaman yang masih dilacak (`GET /farms/{id}/plants`).
  /// `ended`: riwayat tanaman. Endpoint kebun hanya melayani tanaman aktif,
  /// jadi riwayat diambil dari `GET /plants?status=ended` lalu disaring.
  Future<List<PlantModel>> getPlants(
    String farmId, {
    String status = 'active',
  }) async {
    if (status != 'active' && status != 'ended') {
      throw ArgumentError.value(status, 'status', 'Harus active atau ended.');
    }

    final endpoint = status == 'active'
        ? ApiConfig.farmPlants(farmId)
        : '${ApiConfig.plants}?status=ended';

    final response = await _apiClient.get(endpoint);
    final data = response['data'];

    if (data is! List) {
      throw Exception('Format data tanaman dari server tidak valid.');
    }

    final plants = data
        .map((item) => PlantModel.fromJson(Map<String, dynamic>.from(item)))
        .toList();

    return status == 'active'
        ? plants
        : plants.where((p) => p.farmId == farmId).toList();
  }

  Future<PlantModel> getPlant(String plantId) async {
    final response = await _apiClient.get(ApiConfig.plant(plantId));

    return _parsePlant(response['data']);
  }

  /// Membuat tanaman sekaligus mengunggah foto sampul dalam satu kiriman
  /// (`POST /farms/{id}/plants/with-photo`).
  Future<PlantModel> createPlantWithPhoto({
    required String farmId,
    required String label,
    required String variety,
    required DateTime nurseryStartedAt,
    DateTime? plantedAt,
    String? plantingMaterial,
    int quantity = 1,
    String irrigationSchedule = 'every_3_5_days',
    required Uint8List imageBytes,
    required String fileName,
  }) async {
    final fields = <String, String>{
      'label': label,
      'variety': variety,
      'nursery_started_at': FormatUtils.apiDate(nurseryStartedAt),
      'quantity': '$quantity',
      'irrigation_schedule': irrigationSchedule,
      if (plantedAt != null) 'planted_at': FormatUtils.apiDate(plantedAt),
      if (plantingMaterial != null) 'planting_material': plantingMaterial,
    };

    final response = await _apiClient.uploadFile(
      endpoint: ApiConfig.farmPlantsWithPhoto(farmId),
      fileField: 'photo',
      bytes: imageBytes,
      fileName: fileName,
      fields: fields,
    );

    return _parsePlant(response['data']);
  }

  Future<PlantProgress> getProgress(String plantId) async {
    final response = await _apiClient.get('${ApiConfig.plant(plantId)}/progress');
    final data = response['data'];

    if (data is! Map) {
      throw Exception('Format progres tanaman tidak valid.');
    }

    return PlantProgress.fromJson(Map<String, dynamic>.from(data));
  }

  Future<List<PlantPhoto>> getPhotos(String plantId) async {
    final response = await _apiClient.get('${ApiConfig.plant(plantId)}/photos');

    return _list(response['data'], PlantPhoto.fromJson);
  }

  /// Foto jurnal pertumbuhan.
  Future<PlantPhoto> uploadPlantPhoto({
    required String plantId,
    required Uint8List imageBytes,
    required String fileName,
    String? caption,
    DateTime? takenAt,
  }) async {
    final fields = <String, String>{
      if (caption != null && caption.trim().isNotEmpty)
        'caption': caption.trim(),
      if (takenAt != null) 'taken_at': FormatUtils.apiDate(takenAt),
    };

    final response = await _apiClient.uploadFile(
      endpoint: '${ApiConfig.plant(plantId)}/photos',
      fileField: 'image',
      bytes: imageBytes,
      fileName: fileName,
      fields: fields,
    );

    return PlantPhoto.fromJson(
      Map<String, dynamic>.from(response['data'] as Map),
    );
  }

  Future<List<TimelineEntry>> getTimeline(
    String plantId, {
    int limit = 10,
  }) async {
    final response = await _apiClient.get(
      '${ApiConfig.plant(plantId)}/timeline?limit=$limit',
    );

    return _list(response['data'], TimelineEntry.fromJson);
  }

  /// Mencatat panen. Persen keberhasilan dihitung backend dari `quantity_kg`.
  /// `quality` opsional, tetapi harus cocok dengan jumlah kg.
  Future<HarvestResult> recordHarvest(
    String plantId, {
    required DateTime harvestedAt,
    double? quantityKg,
    String? quality,
    String? note,
  }) async {
    final response = await _apiClient.post(
      '${ApiConfig.plant(plantId)}/harvests',
      {
        'harvested_at': FormatUtils.apiDate(harvestedAt),
        if (quantityKg != null) 'quantity_kg': quantityKg,
        if (quality != null) 'quality': quality,
        if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
      },
    );

    return HarvestResult.fromJson(
      Map<String, dynamic>.from(response['data'] as Map),
    );
  }

  Future<PlantModel> endTracking(
    String plantId, {
    required String reason,
    String? note,
    String? causeNote,
    List<String> diseaseCodes = const [],
  }) async {
    final response = await _apiClient.post(
      '${ApiConfig.plant(plantId)}/end',
      {
        'reason': reason,
        'disease_codes': diseaseCodes,
        if (note != null && note.trim().isNotEmpty) 'note': note.trim(),
        if (causeNote != null && causeNote.trim().isNotEmpty)
          'cause_note': causeNote.trim(),
      },
    );

    return _parsePlant(response['data']);
  }

  Future<void> updateIrrigation(
    String plantId, {
    required String schedule,
    String? reason,
  }) async {
    await _apiClient.patch(
      '${ApiConfig.plant(plantId)}/irrigation',
      {
        'schedule': schedule,
        if (reason != null && reason.trim().isNotEmpty) 'reason': reason.trim(),
      },
    );
  }

  /// Mencatat bahwa tanaman baru saja disiram.
  Future<void> logWatering(String plantId) async {
    await _apiClient.post(
      '${ApiConfig.plant(plantId)}/care-logs',
      {'action': 'watering'},
    );
  }

  PlantModel _parsePlant(dynamic data) {
    if (data is! Map) {
      throw Exception('Data tanaman dari server tidak valid.');
    }

    return PlantModel.fromJson(Map<String, dynamic>.from(data));
  }

  List<T> _list<T>(
    dynamic data,
    T Function(Map<String, dynamic>) parse,
  ) {
    if (data is! List) {
      throw Exception('Format data dari server tidak valid.');
    }

    return data.map((e) => parse(Map<String, dynamic>.from(e))).toList();
  }
}