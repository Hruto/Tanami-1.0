import '../../../core/api/api_config.dart';

/// Label Indonesia untuk kode enum backend yang dipakai halaman tanaman.
class PlantLabels {
  PlantLabels._();

  static const Map<String, String> irrigation = {
    'daily': 'Setiap hari',
    'every_3_5_days': 'Setiap 3-5 hari',
    'weekly': 'Seminggu sekali',
    'never': 'Tanpa jadwal',
  };

  static String irrigationLabel(String? code) =>
      irrigation[code] ?? 'Belum diatur';

  /// Kategori hasil panen, urut seperti di desain.
  static const Map<String, String> harvestQualities = {
    'gagal': 'Gagal Panen',
    'kurang_optimal': 'Kurang Optimal',
    'normal': 'Panen Normal',
    'panen_raya': 'Panen Raya',
  };

  /// Alasan yang boleh dikirim klien saat mengakhiri tracking.
  /// `productive_period_over` hanya dipakai sistem; sisanya di luar daftar
  /// ini adalah nilai lama (v0.3) yang tidak boleh dipakai lagi.
  static const Map<String, String> endReasons = {
    'disease': 'Tanaman terkena penyakit',
    'cut_down': 'Pohon ditebang',
    'died_other': 'Mati karena sebab lain',
    'other': 'Alasan lainnya',
  };

  static String outcomeLabel(String? code) {
    switch (code) {
      case 'completed':
        return 'Selesai';
      case 'ended_early':
        return 'Dihentikan';
      case 'failed':
        return 'Gagal panen';
      default:
        return '-';
    }
  }
}

/// `GET /plants/{id}/progress`.
class PlantProgress {
  final int ageDays;
  final String phase;
  final double percentToFirstHarvest;
  final int delayDays;
  final String? estimatedFirstHarvest;
  final int harvestCount;

  const PlantProgress({
    required this.ageDays,
    required this.phase,
    required this.percentToFirstHarvest,
    this.delayDays = 0,
    this.estimatedFirstHarvest,
    this.harvestCount = 0,
  });

  factory PlantProgress.fromJson(Map<String, dynamic> json) {
    return PlantProgress(
      ageDays: (json['age_days'] as num?)?.toInt() ?? 0,
      phase: json['phase']?.toString() ?? 'juvenile',
      percentToFirstHarvest:
          (json['percent_to_first_harvest'] as num?)?.toDouble() ?? 0,
      delayDays: (json['delay_days'] as num?)?.toInt() ?? 0,
      estimatedFirstHarvest: json['estimated_first_harvest']?.toString(),
      harvestCount: (json['harvest_count'] as num?)?.toInt() ?? 0,
    );
  }

  int get percent => percentToFirstHarvest.round().clamp(0, 100);
}

/// Foto jurnal pertumbuhan (`GET /plants/{id}/photos`).
class PlantPhoto {
  final String id;
  final String imageUrl;
  final String? caption;
  final String takenAt;

  const PlantPhoto({
    required this.id,
    required this.imageUrl,
    this.caption,
    required this.takenAt,
  });

  factory PlantPhoto.fromJson(Map<String, dynamic> json) {
    return PlantPhoto(
      id: json['id']?.toString() ?? '',
      imageUrl: ApiConfig.resolveMediaUrl(json['image_url']?.toString()) ?? '',
      caption: json['caption']?.toString(),
      takenAt: json['taken_at']?.toString() ?? '',
    );
  }
}

/// Satu baris aktivitas (`GET /plants/{id}/timeline`).
class TimelineEntry {
  final String id;

  /// scan, harvest, episode_opened, episode_resolved, reminder, photo,
  /// care, atau ended.
  final String kind;
  final String occurredAt;
  final String title;
  final String? subtitle;

  const TimelineEntry({
    required this.id,
    required this.kind,
    required this.occurredAt,
    required this.title,
    this.subtitle,
  });

  factory TimelineEntry.fromJson(Map<String, dynamic> json) {
    return TimelineEntry(
      id: json['id']?.toString() ?? '',
      kind: json['kind']?.toString() ?? '',
      occurredAt: json['occurred_at']?.toString() ?? '',
      title: json['title']?.toString() ?? '',
      subtitle: json['subtitle']?.toString(),
    );
  }
}

/// Hasil `POST /plants/{id}/harvests`.
class HarvestResult {
  final int sequence;
  final double? quantityKg;
  final String? qualityLabel;

  const HarvestResult({
    required this.sequence,
    this.quantityKg,
    this.qualityLabel,
  });

  factory HarvestResult.fromJson(Map<String, dynamic> json) {
    return HarvestResult(
      sequence: (json['sequence'] as num?)?.toInt() ?? 0,
      quantityKg: (json['quantity_kg'] as num?)?.toDouble(),
      qualityLabel: json['quality_label']?.toString(),
    );
  }
}
