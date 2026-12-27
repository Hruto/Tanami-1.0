import '../../../core/api/api_config.dart';

class DiseaseGuess {
  final String code;
  final String label;
  final String causeCategory;
  final double confidence;

  const DiseaseGuess({
    required this.code,
    required this.label,
    required this.causeCategory,
    required this.confidence,
  });

  factory DiseaseGuess.fromJson(Map<String, dynamic> json) {
    return DiseaseGuess(
      code: json['disease_code']?.toString() ?? '',
      label: json['label']?.toString() ?? '',
      causeCategory: json['cause_category']?.toString() ?? 'unknown',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0,
    );
  }
}

class ScanResult {
  final String? id;
  final String? plantId;
  final String? capturedAt;
  final String status;
  final String modelVersion;
  final String? commodityCode;
  final String? imageUrl;
  final DiseaseGuess? top;
  final List<DiseaseGuess> alternatives;
  final bool? isHealthy;
  final String? severity;
  final double confidence;

  final String? summary;
  final String? diseaseName;
  final String? symptoms;
  final String? prevention;
  final List<String> firstAid;
  final List<Map<String, String>> organic;
  final List<Map<String, String>> chemical;
  final String? safetyNote;
  final String? whenToCallExpert;
  final String? reviewedBy;

  final bool canConfirm;
  final int delayPreviewDays;
  final String? existingEpisodeId;

  const ScanResult({
    required this.status,
    required this.modelVersion,
    this.id,
    this.plantId,
    this.capturedAt,
    this.commodityCode,
    this.imageUrl,
    this.top,
    this.alternatives = const [],
    this.isHealthy,
    this.severity,
    this.confidence = 0,
    this.summary,
    this.diseaseName,
    this.symptoms,
    this.prevention,
    this.firstAid = const [],
    this.organic = const [],
    this.chemical = const [],
    this.safetyNote,
    this.whenToCallExpert,
    this.reviewedBy,
    this.canConfirm = false,
    this.delayPreviewDays = 0,
    this.existingEpisodeId,
  });

  factory ScanResult.fromJson(Map<String, dynamic> json) {
    final result = json['result'] is Map
        ? Map<String, dynamic>.from(json['result'] as Map)
        : <String, dynamic>{};

    final advice = result['advice'] is Map
        ? Map<String, dynamic>.from(result['advice'] as Map)
        : <String, dynamic>{};

    final treatments = advice['treatments'] is Map
        ? Map<String, dynamic>.from(advice['treatments'] as Map)
        : <String, dynamic>{};

    final confirmation = json['confirmation'] is Map
        ? Map<String, dynamic>.from(json['confirmation'] as Map)
        : <String, dynamic>{};

    final top = result['top'] is Map
        ? DiseaseGuess.fromJson(
            Map<String, dynamic>.from(result['top'] as Map),
          )
        : null;

    final alternatives = result['alternatives'] is List
        ? (result['alternatives'] as List)
            .whereType<Map>()
            .map(
              (e) => DiseaseGuess.fromJson(
                Map<String, dynamic>.from(e),
              ),
            )
            .toList()
        : <DiseaseGuess>[];

    return ScanResult(
      id: json['id']?.toString(),
      plantId: json['plant_id']?.toString(),
      capturedAt: json['captured_at']?.toString(),
      status: json['status']?.toString() ?? 'unknown',
      modelVersion: json['model_version']?.toString() ?? '',
      commodityCode:
          (json['commodity_code'] ?? result['commodity_code'])
              ?.toString(),
      imageUrl: _resolveMediaUrl(json['image_url']?.toString()),
      top: top,
      alternatives: alternatives,
      isHealthy: result['is_healthy'] as bool?,
      severity: result['severity']?.toString(),
      confidence: top?.confidence ?? 0,
      summary: advice['summary']?.toString(),
      diseaseName: advice['disease_name']?.toString(),
      symptoms: advice['symptoms']?.toString(),
      prevention: advice['prevention']?.toString(),
      firstAid: _strings(
        treatments['first_aid'] ?? advice['first_aid'],
      ),
      organic: _steps(treatments['organic']),
      chemical: _steps(treatments['chemical']),
      safetyNote: _nonEmpty(treatments['safety_note']),
      whenToCallExpert: _nonEmpty(
        treatments['when_to_call_expert'],
      ),
      reviewedBy: advice['reviewed_by']?.toString(),
      canConfirm: confirmation['can_confirm'] == true,
      delayPreviewDays:
          (confirmation['delay_preview_days'] as num?)?.toInt() ?? 0,
      existingEpisodeId:
          confirmation['existing_episode_id']?.toString(),
    );
  }

  static String? _resolveMediaUrl(String? value) {
    if (value == null || value.trim().isEmpty) {
      return null;
    }

    final uri = Uri.tryParse(value);

    if (uri != null && uri.hasScheme) {
      return value;
    }

    final baseUri = Uri.parse(ApiConfig.baseUrl);

    if (value.startsWith('/')) {
      return baseUri.replace(
        path: value,
        query: null,
        fragment: null,
      ).toString();
    }

    return baseUri.resolve(value).toString();
  }

  String get title => top?.label ?? diseaseName ?? '';

  List<Map<String, String>> get adviceItems {
    return [
      for (final step in firstAid)
        {
          'title': 'Pertolongan pertama',
          'description': step,
        },
      ...organic,
      if (prevention != null && prevention!.isNotEmpty)
        {
          'title': 'Pencegahan',
          'description': prevention!,
        },
      if (whenToCallExpert != null)
        {
          'title': 'Kapan menghubungi ahli',
          'description': whenToCallExpert!,
        },
    ];
  }

  List<Map<String, String>> get recommendationItems {
    return [
      ...chemical,
      if (chemical.isNotEmpty && safetyNote != null)
        {
          'title': 'Catatan keselamatan',
          'description': safetyNote!,
        },
    ];
  }

  static List<String> _strings(dynamic value) {
    if (value is! List) return const [];

    return value.map((e) => e.toString()).toList();
  }

  static List<Map<String, String>> _steps(dynamic value) {
    if (value is! List) return const [];

    return value.whereType<Map>().map((e) {
      return {
        'title': e['title']?.toString() ?? '',
        'description': e['how']?.toString() ?? '',
      };
    }).toList();
  }

  static String? _nonEmpty(dynamic value) {
    final text = value?.toString().trim() ?? '';

    return text.isEmpty ? null : text;
  }
}

class ScanHistoryItem {
  final String id;
  final String capturedAt;
  final String plantLabel;
  final String status;
  final String? diseaseLabel;
  final int? confidencePercent;
  final bool? isHealthy;
  final String? thumbnailUrl;
  final String? preventionSummary;

  const ScanHistoryItem({
    required this.id,
    required this.capturedAt,
    required this.plantLabel,
    required this.status,
    this.diseaseLabel,
    this.confidencePercent,
    this.isHealthy,
    this.thumbnailUrl,
    this.preventionSummary,
  });

  factory ScanHistoryItem.fromJson(Map<String, dynamic> json) {
    return ScanHistoryItem(
      id: json['id']?.toString() ?? '',
      capturedAt: json['captured_at']?.toString() ?? '',
      plantLabel: json['plant_label']?.toString() ?? '',
      status: json['status']?.toString() ?? 'unknown',
      diseaseLabel: json['disease_label']?.toString(),
      confidencePercent:
          (json['confidence_percent'] as num?)?.toInt(),
      isHealthy: json['is_healthy'] as bool?,
      preventionSummary: json['prevention_summary']?.toString(),
      thumbnailUrl: ScanResult._resolveMediaUrl(
        json['thumbnail_url']?.toString(),
      ),
    );
  }

  String get title {
    if (diseaseLabel != null && diseaseLabel!.isNotEmpty) {
      return diseaseLabel!;
    }

    switch (status) {
      case 'invalid_image':
        return 'Foto tidak dapat dianalisis';
      case 'unknown':
        return 'Penyakit tidak dikenal';
      default:
        return 'Hasil scan';
    }
  }
}