import '../../../core/api/api_config.dart';

/// Kontrak: `PlantOut` di `GET /farms/{id}/plants` dan `GET /plants/{id}`.
class PlantModel {
  final String id;
  final String code;
  final String farmId;
  final String label;
  final String commodityLabel;
  final String? commodityCode;
  final String? placement;
  final String? variety;
  final String? plantingMaterial;
  final int quantity;

  /// `healthy`, `at_risk`, `sick`, `recovering`, atau `unknown`.
  final String? healthStatus;
  final String? healthStatusReason;

  /// `juvenile` (belum berbuah) atau `productive` (masa berbuah).
  final String? lifecyclePhase;

  /// Rentang perkiraan panen berikutnya (`next_harvest.start` / `.end`).
  final String? expectedHarvestMin;
  final String? expectedHarvestMax;
  final int harvestDelayDays;
  final bool harvestOverdue;

  final String? farmName;
  final String? village;
  final String? coverPhotoUrl;
  final String? plantedAt;
  final String? nurseryStartedAt;
  final String? productiveUntil;
  final String? irrigationSchedule;
  final String? nextWateringOn;
  final String? lastWateredAt;
  final String? lastScanAt;
  final String? lastHarvestAt;
  final int ageDays;
  final int harvestCount;
  final int openEpisodeCount;

  /// `active` atau `ended`.
  final String? status;
  final String? endedAt;
  final String? endReason;
  final String? outcome;

  const PlantModel({
    required this.id,
    required this.farmId,
    required this.label,
    required this.commodityLabel,
    this.code = '',
    this.commodityCode,
    this.placement,
    this.variety,
    this.plantingMaterial,
    this.quantity = 1,
    this.healthStatus,
    this.healthStatusReason,
    this.lifecyclePhase,
    this.expectedHarvestMin,
    this.expectedHarvestMax,
    this.harvestDelayDays = 0,
    this.harvestOverdue = false,
    this.farmName,
    this.village,
    this.coverPhotoUrl,
    this.plantedAt,
    this.nurseryStartedAt,
    this.productiveUntil,
    this.irrigationSchedule,
    this.nextWateringOn,
    this.lastWateredAt,
    this.lastScanAt,
    this.lastHarvestAt,
    this.ageDays = 0,
    this.harvestCount = 0,
    this.openEpisodeCount = 0,
    this.status,
    this.endedAt,
    this.endReason,
    this.outcome,
  });

  factory PlantModel.fromJson(Map<String, dynamic> json) {
    final nextHarvest = json['next_harvest'];
    final harvest =
        nextHarvest is Map ? Map<String, dynamic>.from(nextHarvest) : null;

    return PlantModel(
      id: json['id']?.toString() ?? '',
      code: json['code']?.toString() ?? '',
      farmId: json['farm_id']?.toString() ?? '',
      label: json['label']?.toString() ?? '',
      commodityLabel: json['commodity_label']?.toString() ?? '',
      commodityCode: json['commodity_code']?.toString(),
      placement: json['placement']?.toString(),
      variety: json['variety']?.toString(),
      plantingMaterial: json['planting_material']?.toString(),
      quantity: (json['quantity'] as num?)?.toInt() ?? 1,
      healthStatus: json['health_status']?.toString(),
      healthStatusReason: json['health_status_reason']?.toString(),
      lifecyclePhase: json['lifecycle_phase']?.toString(),
      expectedHarvestMin: harvest?['start']?.toString(),
      expectedHarvestMax: harvest?['end']?.toString(),
      harvestDelayDays: (harvest?['delay_days'] as num?)?.toInt() ?? 0,
      harvestOverdue: harvest?['is_overdue'] == true,
      farmName: json['farm_name']?.toString(),
      village: json['village']?.toString(),
      coverPhotoUrl: ApiConfig.resolveMediaUrl(
        json['cover_photo_url']?.toString(),
      ),
      plantedAt: json['planted_at']?.toString(),
      nurseryStartedAt: json['nursery_started_at']?.toString(),
      productiveUntil: json['productive_until']?.toString(),
      irrigationSchedule: json['irrigation_schedule']?.toString(),
      nextWateringOn: json['next_watering_on']?.toString(),
      lastWateredAt: json['last_watered_at']?.toString(),
      lastScanAt: json['last_scan_at']?.toString(),
      lastHarvestAt: json['last_harvest_at']?.toString(),
      ageDays: (json['age_days'] as num?)?.toInt() ?? 0,
      harvestCount: (json['harvest_count'] as num?)?.toInt() ?? 0,
      openEpisodeCount: (json['open_episode_count'] as num?)?.toInt() ?? 0,
      status: json['status']?.toString(),
      endedAt: json['ended_at']?.toString(),
      endReason: json['end_reason']?.toString(),
      outcome: json['outcome']?.toString(),
    );
  }

  /// Teks status panen untuk kartu: sisa hari, sedang masa panen, atau lewat.
  /// Dihitung dari rentang `next_harvest` yang sudah ditentukan backend.
  String get harvestStatusText {
    final start = DateTime.tryParse(expectedHarvestMin ?? '');

    if (start == null) return 'Estimasi panen belum tersedia';

    final end = DateTime.tryParse(expectedHarvestMax ?? '') ?? start;
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final first = DateTime(start.year, start.month, start.day);
    final last = DateTime(end.year, end.month, end.day);

    if (today.isAfter(last)) return 'Jadwal panen telah lewat';
    if (!today.isBefore(first)) return 'Sudah masuk masa panen';

    return 'Estimasi panen ${first.difference(today).inDays} hari lagi';
  }

  String get displayName => commodityLabel.isNotEmpty ? commodityLabel : label;

  bool get isEnded => status == 'ended';

  /// Lokasi kebun: nama kebun, lalu kelurahan bila ada (dipakai Beranda).
  String get locationText {
    final parts = <String>[
      if (farmName != null && farmName!.isNotEmpty) farmName!,
      if (village != null && village!.isNotEmpty) village!,
    ];

    return parts.isEmpty ? 'Lokasi belum tersedia' : parts.join(', ');
  }

  /// Penempatan tanaman: `indoor` atau `outdoor`.
  String get placementText {
    switch (placement) {
      case 'indoor':
        return 'Dalam ruangan';
      case 'outdoor':
        return 'Luar ruangan';
      default:
        return 'Penempatan belum diatur';
    }
  }

  /// `true` sehat, `false` sakit, `null` bila belum diketahui, berisiko,
  /// atau sedang pemulihan (kartu lama hanya mengenal dua keadaan).
  bool? get isHealthy {
    switch (healthStatus) {
      case 'healthy':
        return true;
      case 'sick':
        return false;
      default:
        return null;
    }
  }

  /// Label kesehatan lengkap untuk halaman detail.
  String get healthLabel {
    switch (healthStatus) {
      case 'healthy':
        return 'Sehat';
      case 'at_risk':
        return 'Berisiko';
      case 'sick':
        return 'Sakit';
      case 'recovering':
        return 'Pemulihan';
      default:
        return 'Belum diketahui';
    }
  }

  /// Perkiraan kasar progres menuju panen pertama untuk kartu daftar:
  /// umur dibagi jarak dari awal pembibitan ke awal rentang panen.
  ///
  /// Hanya berlaku sebelum panen pertama. Angka resmi (termasuk setelah
  /// panen pertama) ada di `GET /plants/{id}/progress` dan dipakai pada
  /// halaman detail.
  int? get maturity {
    if (harvestCount > 0) return null;

    final start = DateTime.tryParse(expectedHarvestMin ?? '');
    final nursery = DateTime.tryParse(nurseryStartedAt ?? '');

    if (start == null || nursery == null) return null;

    final total = start.difference(nursery).inDays;

    if (total <= 0) return null;

    return ((ageDays / total) * 100).round().clamp(0, 100);
  }
}
