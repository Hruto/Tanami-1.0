import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../../../core/constant/app_colors.dart';
import '../../../core/util/format_utils.dart';
import '../../../shared/app_navigation.dart';
import '../../../shared/bottom_nav_bar.dart';
import '../../disease/models/scan_result.dart';
import '../../disease/screens/disease_camera_page.dart';
import '../../disease/services/disease_api_service.dart';
import '../models/plant_extras.dart';
import '../models/plant_model.dart';
import 'camera_capture_page.dart';
import '../services/plant_service.dart';

class PlantDetailPage extends StatefulWidget {
  final PlantModel plant;

  const PlantDetailPage({
    super.key,
    required this.plant,
  });

  @override
  State<PlantDetailPage> createState() => _PlantDetailPageState();
}

class _PlantDetailPageState extends State<PlantDetailPage> {
  final PlantService _plantService = PlantService();
  final DiseaseApiService _diseaseService = DiseaseApiService();

  static const String _icons = 'assets/icons';
  static const String _images = 'assets/images';

  late PlantModel _plant;
  PlantProgress? _progress;
  List<PlantPhoto> _photos = const [];
  List<TimelineEntry> _timeline = const [];
  List<ScanHistoryItem> _scans = const [];

  bool _loading = true;
  bool _partialError = false;
  bool _busy = false;
  bool _showAllPhotos = false;

  @override
  void initState() {
    super.initState();

    _plant = widget.plant;
    _loadAll();
  }

  // ---------------------------------------------------------------- DATA

  Future<T?> _guard<T>(Future<T> Function() task) async {
    try {
      return await task();
    } catch (e) {
      debugPrint('Detail tanaman gagal memuat: $e');
      return null;
    }
  }

  /// Memuat ulang tanaman beserta progres, jurnal, riwayat scan, dan aktivitas.
  /// Setiap bagian dimuat terpisah agar satu kegagalan tidak mengosongkan semuanya.
  Future<void> _loadAll() async {
    final id = widget.plant.id;

    final plantF = _guard(() => _plantService.getPlant(id));
    final progressF = _guard(() => _plantService.getProgress(id));
    final photosF = _guard(() => _plantService.getPhotos(id));
    final timelineF = _guard(() => _plantService.getTimeline(id));
    final scansF = _guard(() => _diseaseService.getPlantScans(id));

    final plant = await plantF;
    final progress = await progressF;
    final photos = await photosF;
    final timeline = await timelineF;
    final scans = await scansF;

    if (!mounted) return;

    setState(() {
      _plant = plant ?? _plant;
      _progress = progress ?? _progress;
      _photos = photos ?? _photos;
      _timeline = timeline ?? _timeline;
      _scans = scans ?? _scans;
      _partialError = plant == null ||
          progress == null ||
          photos == null ||
          timeline == null ||
          scans == null;
      _loading = false;
    });
  }

  void _message(String text) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(text)),
    );
  }

  /// Menjalankan aksi yang memanggil API dengan penanda sibuk dan pesan galat.
  Future<bool> _run(Future<void> Function() action) async {
    if (_busy) return false;

    setState(() => _busy = true);

    try {
      await action();

      return true;
    } catch (e) {
      if (mounted) _message(e.toString());

      return false;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  // ------------------------------------------------------------ TAMPILAN

  Color _healthColor() {
    switch (_plant.healthStatus) {
      case 'healthy':
        return AppColors.mediumGreen;
      case 'sick':
        return AppColors.red;
      case 'at_risk':
        return AppColors.orange;
      default:
        return AppColors.grey;
    }
  }

  String _phaseText() {
    switch (_plant.lifecyclePhase) {
      case 'juvenile':
        return 'Belum berbuah';
      case 'productive':
        return 'Masa berbuah';
      default:
        return '-';
    }
  }

  String _harvestRange() {
    final min = _plant.expectedHarvestMin;
    final max = _plant.expectedHarvestMax;

    if (min == null || min.isEmpty) return 'Belum tersedia';
    if (max == null || max.isEmpty || max == min) return FormatUtils.date(min);

    return '${FormatUtils.date(min)} - ${FormatUtils.date(max)}';
  }

  Widget _svg(String path, {double size = 24, Color? color}) {
    return SvgPicture.asset(
      path,
      width: size,
      height: size,
      fit: BoxFit.contain,
      colorFilter: color == null
          ? null
          : ColorFilter.mode(color, BlendMode.srcIn),
    );
  }

  Widget _header(BuildContext context) {
    return Container(
      height: 134,
      width: double.infinity,
      decoration: const BoxDecoration(
        color: AppColors.mediumGreen,
        borderRadius: BorderRadius.only(
          bottomLeft: Radius.circular(28),
          bottomRight: Radius.circular(28),
        ),
      ),
      child: SafeArea(
        bottom: false,
        child: Stack(
          alignment: Alignment.center,
          children: [
            Positioned(
              left: 20,
              top: 18,
              child: GestureDetector(
                onTap: () => Navigator.pop(context),
                child: _svg('$_icons/back.svg', size: 25, color: Colors.white),
              ),
            ),
            Positioned(
              top: 15,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SvgPicture.asset(
                    'assets/images/logo_header.svg',
                    height: 28,
                    colorFilter: const ColorFilter.mode(
                      Colors.white,
                      BlendMode.srcIn,
                    ),
                  ),
                  const SizedBox(height: 5),
                  const Text(
                    'Detail Tanaman',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 22,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _photoPlaceholder() {
    return Container(
      color: AppColors.lightGreen,
      child: Center(
        child: _svg('$_icons/tree_Palm.svg',
            size: 62, color: AppColors.mediumGreen),
      ),
    );
  }

  Widget _statusChip(String text, Color color) {
    return Container(
      constraints: const BoxConstraints(minWidth: 54),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Text(
        text,
        textAlign: TextAlign.center,
        style: const TextStyle(
          color: Colors.white,
          fontSize: 10,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }

  Widget _detailInfoRow(String label, String value) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(fontSize: 12, color: AppColors.grey),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            value,
            textAlign: TextAlign.right,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: AppColors.darkGreen,
            ),
          ),
        ),
      ],
    );
  }

  Widget _card({required Widget child, double? minHeight}) {
    return Container(
      constraints: minHeight == null
          ? null
          : BoxConstraints(minHeight: minHeight),
      margin: const EdgeInsets.fromLTRB(18, 0, 18, 14),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.94),
        borderRadius: BorderRadius.circular(22),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.08),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: child,
    );
  }

  Widget _sectionTitle(String title) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Text(
        title,
        style: const TextStyle(
          fontSize: 16,
          fontWeight: FontWeight.w700,
          color: AppColors.darkGreen,
        ),
      ),
    );
  }

  Widget _wateringInfo(String title, String value, String image) {
    return Container(
      padding: const EdgeInsets.all(9),
      decoration: BoxDecoration(
        color: AppColors.lightGreen.withValues(alpha: 0.7),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _svg(image, size: 18, color: AppColors.grey),
          const SizedBox(width: 6),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontSize: 9, color: AppColors.grey)),
                const SizedBox(height: 3),
                Text(
                  value,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: AppColors.darkGreen,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _emptyCard({
    required String title,
    required String imagePath,
    required String message,
    required double minHeight,
    String subtitle =
        'Mulai tambahkan aktivitas pertumbuhan tanamanmu untuk melihatnya di sini.',
    Widget? action,
    double imageHeight = 145,
  }) {
    return _card(
      minHeight: minHeight,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _sectionTitle(title),
          SizedBox(
            height: 205,
            child: Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SvgPicture.asset(
                    imagePath,
                    height: imageHeight,
                    fit: BoxFit.contain,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    message,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 13,
                      height: 1.2,
                      fontWeight: FontWeight.w700,
                      color: AppColors.darkGreen,
                    ),
                  ),
                  const SizedBox(height: 5),
                  Text(
                    subtitle,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 10,
                      height: 1.25,
                      color: AppColors.grey,
                    ),
                  ),
                ],
              ),
            ),
          ),
          if (action != null) ...[
            const SizedBox(height: 10),
            action,
          ],
        ],
      ),
    );
  }

  /// Foto sampul menjadi prioritas. Jika belum ada, gunakan foto jurnal terbaru.
  String? get _heroPhotoUrl {
    final cover = _plant.coverPhotoUrl?.trim();
    if (cover != null && cover.isNotEmpty) return cover;

    for (final photo in _photos) {
      final url = photo.imageUrl.trim();
      if (url.isNotEmpty) return url;
    }

    return null;
  }

  Widget _heroPlantImage() {
    final imageUrl = _heroPhotoUrl;
    if (imageUrl == null) return _photoPlaceholder();

    return Image.network(
      imageUrl,
      width: double.infinity,
      fit: BoxFit.cover,
      loadingBuilder: (context, child, progress) {
        if (progress == null) return child;
        return _photoPlaceholder();
      },
      errorBuilder: (_, _, _) => _photoPlaceholder(),
    );
  }

  Widget _plantHero() {
    return Container(
      margin: const EdgeInsets.fromLTRB(18, 4, 18, 14),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(22),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.12),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            height: 210,
            width: double.infinity,
            child: _heroPlantImage(),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 13, 16, 15),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Text(
                        _plant.label.isNotEmpty
                            ? _plant.label
                            : _plant.displayName,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 22,
                          height: 1.1,
                          fontWeight: FontWeight.w700,
                          color: AppColors.darkGreen,
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    _statusChip(_plant.healthLabel, _healthColor()),
                  ],
                ),
                const SizedBox(height: 5),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        [
                          _plant.commodityLabel,
                          if (_plant.variety != null &&
                              _plant.variety!.isNotEmpty)
                            _plant.variety!,
                        ].join(' - '),
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: AppColors.grey,
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    _svg('$_icons/placement.svg',
                        size: 14, color: AppColors.mediumGreen),
                    const SizedBox(width: 5),
                    Text(
                      _plant.placementText,
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppColors.grey,
                      ),
                    ),
                  ],
                ),
                if (_plant.healthStatusReason != null &&
                    _plant.healthStatusReason!.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Text(
                    _plant.healthStatusReason!,
                    style: const TextStyle(
                      fontSize: 11,
                      height: 1.3,
                      color: AppColors.grey,
                    ),
                  ),
                ],
                const SizedBox(height: 17),
                _detailInfoRow(
                  'Tanggal Tanam',
                  FormatUtils.date(_plant.plantedAt),
                ),
                const SizedBox(height: 4),
                _detailInfoRow('Usia Tanaman', '${_plant.ageDays} Hari'),
                const SizedBox(height: 4),
                _detailInfoRow('Fase', _phaseText()),
                if (_plant.quantity > 1) ...[
                  const SizedBox(height: 4),
                  _detailInfoRow('Jumlah', '${_plant.quantity} tanaman'),
                ],
                if (_plant.isEnded) ...[
                  const SizedBox(height: 4),
                  _detailInfoRow(
                    'Status Akhir',
                    PlantLabels.outcomeLabel(_plant.outcome),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _harvestCard() {
    final progress = _progress;
    final harvested = (progress?.harvestCount ?? _plant.harvestCount) > 0;
    final delay = progress?.delayDays ?? _plant.harvestDelayDays;

    String chipText = 'Pantau tanaman';
    Color chipColor = AppColors.mediumGreen;

    if (_plant.harvestOverdue) {
      chipText = 'Waktunya panen';
      chipColor = AppColors.orange;
    } else if (delay > 0) {
      chipText = 'Mundur $delay hari';
      chipColor = AppColors.orange;
    }

    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _sectionTitle('Progres Menuju Panen'),
          Text(
            harvested ? 'Estimasi panen berikutnya:' : 'Estimasi tanggal panen:',
            style: const TextStyle(fontSize: 11, color: AppColors.grey),
          ),
          const SizedBox(height: 5),
          Row(
            children: [
              Expanded(
                child: Text(
                  _harvestRange(),
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: AppColors.darkGreen,
                  ),
                ),
              ),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: chipColor,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Text(
                  chipText,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          if (harvested) ...[
            const SizedBox(height: 12),
            Text(
              'Sudah ${progress?.harvestCount ?? _plant.harvestCount} kali panen',
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.darkGreen,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
          const SizedBox(height: 7),
          const Text(
            'Terus pantau dan rawat tanamanmu agar siap menghasilkan panen terbaik!',
            style: TextStyle(fontSize: 11, color: AppColors.grey, height: 1.25),
          ),
        ],
      ),
    );
  }

  // ------------------------------------------------------- PENYIRAMAN

  Widget _primaryButton({
    required String label,
    required VoidCallback? onPressed,
    String? iconAsset,
    bool outlined = false,
    Color? foreground,
  }) {
    final fg = foreground ?? (outlined ? AppColors.mediumGreen : Colors.white);

    return SizedBox(
      width: double.infinity,
      child: ElevatedButton.icon(
        onPressed: onPressed,
        icon: iconAsset == null
            ? const SizedBox.shrink()
            : _svg(iconAsset, size: 20, color: fg),
        label: Text(
          label,
          style: const TextStyle(fontWeight: FontWeight.w700),
        ),
        style: ElevatedButton.styleFrom(
          backgroundColor:
              outlined ? AppColors.lightGreen : AppColors.mediumGreen,
          foregroundColor: fg,
          disabledBackgroundColor: AppColors.lightGreen,
          elevation: 0,
          padding: const EdgeInsets.symmetric(vertical: 13),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
    );
  }

  Widget _wateringCard() {
    final active = !_plant.isEnded;

    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: _sectionTitle('Jadwal Penyiraman')),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(
                  color: AppColors.mediumGreen,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: Text(
                  PlantLabels.irrigationLabel(_plant.irrigationSchedule),
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ),
          Row(
            children: [
              Expanded(
                child: _wateringInfo(
                  'Terakhir disiram',
                  _plant.lastWateredAt == null
                      ? '-'
                      : FormatUtils.date(_plant.lastWateredAt),
                  '$_images/watering.svg',
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _wateringInfo(
                  'Penyiraman berikutnya',
                  _plant.nextWateringOn == null
                      ? '-'
                      : FormatUtils.date(_plant.nextWateringOn),
                  '$_icons/calendar.svg',
                ),
              ),
            ],
          ),
          if (active) ...[
            const SizedBox(height: 10),
            _primaryButton(
              label: 'Sudah Disiram',
              iconAsset: '$_images/watering_can.svg',
              onPressed: _busy ? null : _logWatering,
            ),
            const SizedBox(height: 8),
            _primaryButton(
              label: 'Edit Jadwal Penyiraman',
              outlined: true,
              onPressed: _busy ? null : _editSchedule,
            ),
          ],
        ],
      ),
    );
  }

  Future<void> _logWatering() async {
    final ok = await _run(() => _plantService.logWatering(_plant.id));

    if (!ok || !mounted) return;

    _message('Penyiraman dicatat.');
    await _loadAll();
  }

  Future<void> _editSchedule() async {
    final chosen = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: AppColors.background,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (sheetContext) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(20, 18, 20, 6),
              child: Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'Jadwal Penyiraman',
                  style: TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                    color: AppColors.darkGreen,
                  ),
                ),
              ),
            ),
            for (final entry in PlantLabels.irrigation.entries)
              ListTile(
                title: Text(entry.value),
                trailing: entry.key == _plant.irrigationSchedule
                    ? const Icon(Icons.check, color: AppColors.mediumGreen)
                    : null,
                onTap: () => Navigator.pop(sheetContext, entry.key),
              ),
          ],
        ),
      ),
    );

    if (chosen == null || chosen == _plant.irrigationSchedule) return;

    final ok = await _run(
      () => _plantService.updateIrrigation(_plant.id, schedule: chosen),
    );

    if (!ok || !mounted) return;

    _message('Jadwal penyiraman diperbarui.');
    await _loadAll();
  }

  // ------------------------------------------------------------ JURNAL

  Future<void> _addJournalPhoto() async {
    if (_busy) return;

    // Gunakan halaman kamera yang sama seperti saat menambahkan tanaman.
    // CameraCapturePage mengembalikan XFile dari kamera atau galeri.
    final image = await Navigator.push<dynamic>(
      context,
      MaterialPageRoute(
        builder: (_) => const CameraCapturePage(),
      ),
    );

    if (image == null || !mounted) return;

    try {
      final bytes = await image.readAsBytes();

      final ok = await _run(
        () => _plantService.uploadPlantPhoto(
          plantId: _plant.id,
          imageBytes: bytes,
          fileName: image.name,
          takenAt: DateTime.now(),
        ),
      );

      if (!ok || !mounted) return;

      _message('Foto jurnal ditambahkan.');
      await _loadAll();
    } catch (e) {
      debugPrint('Gagal menambahkan foto jurnal: $e');
      if (mounted) _message('Gagal menambahkan foto jurnal.');
    }
  }

  Widget _journalPhotoTile(PlantPhoto photo, {required bool isLast}) {
    final caption = photo.caption?.trim();
    final imageUrl = photo.imageUrl.trim();

    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 20,
            height: 112,
            child: Column(
              children: [
                Container(
                  width: 10,
                  height: 10,
                  decoration: const BoxDecoration(
                    color: AppColors.mediumGreen,
                    shape: BoxShape.circle,
                  ),
                ),
                if (!isLast)
                  Expanded(
                    child: Container(
                      width: 2,
                      color: AppColors.lightGreen,
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: GestureDetector(
              onTap: () => _showPhoto(photo),
              child: Container(
                constraints: const BoxConstraints(minHeight: 112),
                padding: const EdgeInsets.all(9),
                decoration: BoxDecoration(
                  color: AppColors.lightGreen.withValues(alpha: 0.72),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Row(
                  children: [
                    ClipRRect(
                      borderRadius: BorderRadius.circular(10),
                      child: SizedBox(
                        width: 96,
                        height: 96,
                        child: imageUrl.isEmpty
                            ? _journalImagePlaceholder()
                            : Image.network(
                                imageUrl,
                                fit: BoxFit.cover,
                                // Menampilkan indikator saat foto masih dimuat.
                                loadingBuilder: (context, child, progress) {
                                  if (progress == null) return child;
                                  return Container(
                                    color: AppColors.lightGreen,
                                    alignment: Alignment.center,
                                    child: const SizedBox(
                                      width: 22,
                                      height: 22,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                        color: AppColors.mediumGreen,
                                      ),
                                    ),
                                  );
                                },
                                errorBuilder: (context, error, stackTrace) {
                                  debugPrint(
                                    'Gagal memuat foto jurnal: $imageUrl. $error',
                                  );
                                  return _journalImagePlaceholder();
                                },
                              ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            caption == null || caption.isEmpty
                                ? 'Perkembangan tanaman'
                                : caption,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: AppColors.darkGreen,
                            ),
                          ),
                          const SizedBox(height: 5),
                          const Text(
                            'Foto perkembangan tanaman.',
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: 10,
                              height: 1.2,
                              color: AppColors.grey,
                            ),
                          ),
                          const SizedBox(height: 7),
                          Text(
                            FormatUtils.date(photo.takenAt),
                            style: const TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w600,
                              color: AppColors.grey,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _journalImagePlaceholder() {
    return Container(
      color: AppColors.lightGreen,
      alignment: Alignment.center,
      child: _svg('$_images/camera.svg',
          size: 28, color: AppColors.mediumGreen),
    );
  }

  Widget _journalCard() {
    final upload = _plant.isEnded
        ? null
        : _primaryButton(
            label: 'Unggah Foto',
            iconAsset: '$_images/camera.svg',
            foreground: AppColors.lightGreen,
            onPressed: _busy ? null : _addJournalPhoto,
          );

    if (_photos.isEmpty) {
      return _emptyCard(
        title: 'Jurnal Tanaman',
        imagePath: '$_images/empty_journal.svg',
        message: 'Belum ada riwayat pertumbuhan',
        minHeight: 335,
        imageHeight: 145,
        subtitle:
            'Unggah foto pertamamu untuk memantau pertumbuhan tanaman dari waktu ke waktu.',
        action: upload,
      );
    }

    final visiblePhotos =
        _showAllPhotos ? _photos : _photos.take(3).toList();

    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: _sectionTitle('Jurnal Tanaman')),
              if (upload != null)
                TextButton.icon(
                  onPressed: _busy ? null : _addJournalPhoto,
                  icon: _svg('$_images/camera.svg',
                      size: 18, color: AppColors.lightGreen),
                  label: const Text(
                    'Unggah Foto',
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.w700,
                      color: AppColors.lightGreen,
                    ),
                  ),
                  style: TextButton.styleFrom(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 5,
                    ),
                    backgroundColor: AppColors.mediumGreen,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(18),
                    ),
                  ),
                ),
            ],
          ),
          ...List.generate(
            visiblePhotos.length,
            (index) => _journalPhotoTile(
              visiblePhotos[index],
              isLast: index == visiblePhotos.length - 1,
            ),
          ),
          if (_photos.length > 3)
            _primaryButton(
              label: _showAllPhotos ? 'Tampilkan Lebih Sedikit' : 'Selengkapnya',
              onPressed: () =>
                  setState(() => _showAllPhotos = !_showAllPhotos),
            ),
        ],
      ),
    );
  }

  void _showPhoto(PlantPhoto photo) {
    showDialog<void>(
      context: context,
      builder: (dialogContext) => Dialog(
        backgroundColor: AppColors.background,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(14),
                child: Image.network(
                  photo.imageUrl,
                  fit: BoxFit.contain,
                  errorBuilder: (_, _, _) => SizedBox(
                    height: 160,
                    child: _journalImagePlaceholder(),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Text(
                FormatUtils.date(photo.takenAt),
                style: const TextStyle(fontSize: 12, color: AppColors.grey),
              ),
              if (photo.caption != null && photo.caption!.isNotEmpty)
                Text(photo.caption!, style: const TextStyle(fontSize: 12)),
            ],
          ),
        ),
      ),
    );
  }

  // ------------------------------------------------- SCAN & KESEHATAN

  Future<void> _startDiseaseScan() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => DiseaseCameraPage(plantId: _plant.id),
      ),
    );

    if (mounted) await _loadAll();
  }

  Color _scanColor(ScanHistoryItem item) {
    if (item.status == 'invalid_image' || item.status == 'unknown') {
      return AppColors.grey;
    }

    if (item.isHealthy == true) return AppColors.mediumGreen;

    return item.status == 'uncertain' ? AppColors.orange : AppColors.red;
  }

  Widget _scanTile(ScanHistoryItem item) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: AppColors.lightGreen.withValues(alpha: 0.6),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(10),
            child: item.thumbnailUrl == null
                ? Container(
                    width: 46,
                    height: 46,
                    color: AppColors.lightGreen,
                    child: _svg('$_icons/tree_Palm.svg',
                        size: 24, color: AppColors.mediumGreen),
                  )
                : Image.network(
                    item.thumbnailUrl!,
                    width: 46,
                    height: 46,
                    fit: BoxFit.cover,
                    errorBuilder: (_, _, _) => Container(
                      width: 46,
                      height: 46,
                      color: AppColors.lightGreen,
                    ),
                  ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  item.title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: AppColors.darkGreen,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  FormatUtils.date(item.capturedAt),
                  style: const TextStyle(fontSize: 10, color: AppColors.grey),
                ),
              ],
            ),
          ),
          if (item.confidencePercent != null)
            _statusChip('${item.confidencePercent}%', _scanColor(item)),
        ],
      ),
    );
  }

  Widget _healthCard() {
    final scanButton = _plant.isEnded
        ? null
        : _primaryButton(
            label: 'Pindai Penyakit',
            iconAsset: '$_images/scan.svg',
            onPressed: _busy ? null : _startDiseaseScan,
          );

    if (_scans.isEmpty) {
      return _emptyCard(
        title: 'Riwayat Kesehatan Tanaman',
        imagePath: '$_images/empty_health.svg',
        message: 'Belum ada riwayat kesehatan tanaman',
        subtitle:
            'Pindai tanamanmu untuk mulai memantau kondisi kesehatannya.',
        minHeight: 335,
        imageHeight: 145,
        action: scanButton,
      );
    }

    final latestScan = _scans.first;
    final isHealthy = latestScan.isHealthy == true;
    final statusTitle = isHealthy
        ? 'Kondisi Prima!'
        : latestScan.title;

    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _sectionTitle('Riwayat Kesehatan Tanaman'),
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: AppColors.lightGreen.withValues(alpha: 0.65),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 48,
                  height: 48,
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.7),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Icon(
                    isHealthy
                        ? Icons.verified_user_outlined
                        : Icons.health_and_safety_outlined,
                    color: _scanColor(latestScan),
                    size: 27,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        statusTitle,
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: AppColors.darkGreen,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        isHealthy
                            ? 'Tanamanmu tumbuh optimal. Lanjutkan rutinitas perawatan harianmu.'
                            : latestScan.title,
                        style: const TextStyle(
                          fontSize: 10,
                          height: 1.25,
                          color: AppColors.grey,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: Text(
                  'Pengecekan terakhir: ${FormatUtils.date(latestScan.capturedAt)}',
                  style: const TextStyle(
                    fontSize: 10,
                    color: AppColors.grey,
                  ),
                ),
              ),
              if (_scans.length > 1)
                TextButton(
                  onPressed: () => _showAllScans(),
                  child: const Text(
                    'Selengkapnya',
                    style: TextStyle(
                      fontSize: 10,
                      color: AppColors.mediumGreen,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
            ],
          ),
          if (scanButton != null) ...[
            const SizedBox(height: 4),
            scanButton,
          ],
        ],
      ),
    );
  }

  void _showAllScans() {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: AppColors.background,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (sheetContext) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(18, 18, 18, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Riwayat Kesehatan Tanaman',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: AppColors.darkGreen,
                ),
              ),
              const SizedBox(height: 12),
              ConstrainedBox(
                constraints: BoxConstraints(
                  maxHeight: MediaQuery.of(sheetContext).size.height * 0.6,
                ),
                child: ListView(
                  shrinkWrap: true,
                  children: _scans.map(_scanTile).toList(),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  // --------------------------------------------------------- AKTIVITAS

  IconData _timelineIcon(String kind) {
    switch (kind) {
      case 'harvest':
        return Icons.agriculture_outlined;
      case 'episode_opened':
      case 'episode_resolved':
        return Icons.healing_outlined;
      case 'ended':
        return Icons.flag_outlined;
      default:
        return Icons.notifications_none;
    }
  }

  /// Penyiraman (`care`/`watering`, atau pengingat siram) memakai
  /// watering_can.svg,
  /// foto memakai camera.svg, dan scan memakai scan.svg.
  Widget _timelineLeading(TimelineEntry entry) {
    final kind = entry.kind;
    final text = '${entry.title} ${entry.subtitle ?? ''}'.toLowerCase();

    final isWatering = kind == 'care' ||
        kind == 'watering' ||
        text.contains('siram') ||
        text.contains('watering');
    final isPhoto = kind == 'photo' || text.contains('foto');

    if (kind == 'scan') {
      return _svg('$_images/scan.svg', size: 21, color: AppColors.darkGreen);
    }

    if (isWatering) {
      return _svg('$_images/watering_can.svg',
          size: 21, color: AppColors.darkGreen);
    }

    if (isPhoto) {
      return _svg('$_images/camera.svg', size: 21, color: AppColors.darkGreen);
    }

    return Icon(
      _timelineIcon(kind),
      size: 21,
      color: AppColors.darkGreen,
    );
  }

  Widget _activityCard() {
    if (_timeline.isEmpty) {
      return _emptyCard(
        title: 'Aktivitas Terakhir',
        imagePath: '$_images/empty_activity.svg',
        message: 'Belum ada aktivitas',
        subtitle: 'Aktivitas perawatan tanamanmu akan muncul di sini.',
        minHeight: 260,
        imageHeight: 130,
      );
    }

    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _sectionTitle('Aktivitas Terakhir'),
          ..._timeline.take(5).map((entry) {
            return Container(
              margin: const EdgeInsets.only(bottom: 7),
              padding: const EdgeInsets.symmetric(
                horizontal: 10,
                vertical: 9,
              ),
              decoration: BoxDecoration(
                color: AppColors.lightGreen.withValues(alpha: 0.72),
                borderRadius: BorderRadius.circular(13),
              ),
              child: Row(
                children: [
                  _timelineLeading(entry),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          entry.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: AppColors.darkGreen,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          entry.subtitle?.isNotEmpty == true
                              ? entry.subtitle!
                              : FormatUtils.date(entry.occurredAt),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 10,
                            color: AppColors.grey,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            );
          }),
        ],
      ),
    );
  }

  // ------------------------------------------------- PANEN & AKHIRI

  Future<void> _harvest() async {
    final input = await showModalBottomSheet<_HarvestInput>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.background,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => _HarvestSheet(
        firstDate: DateTime.tryParse(_plant.plantedAt ?? '') ??
            DateTime.now().subtract(const Duration(days: 3650)),
      ),
    );

    if (input == null || !mounted) return;

    HarvestResult? result;

    final ok = await _run(() async {
      result = await _plantService.recordHarvest(
        _plant.id,
        harvestedAt: input.date,
        quantityKg: input.quantityKg,
        note: input.note,
      );
    });

    if (!ok || !mounted) return;

    final saved = result;
    final detail = saved == null
        ? ''
        : [
            'Panen ke-${saved.sequence}',
            if (saved.qualityLabel != null) saved.qualityLabel!,
            if (saved.successPct != null)
              '${saved.successPct!.toStringAsFixed(0)}% dari target',
          ].join(' - ');

    _message(detail.isEmpty ? 'Panen dicatat.' : 'Panen dicatat. $detail');
    await _loadAll();
  }

  Future<void> _endTracking() async {
    final input = await showModalBottomSheet<_EndInput>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.background,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => const _EndTrackingSheet(),
    );

    if (input == null || !mounted) return;

    final ok = await _run(
      () => _plantService.endTracking(
        _plant.id,
        reason: input.reason,
        note: input.reason == 'other' ? input.text : null,
        causeNote: input.reason == 'disease' ? input.text : null,
      ),
    );

    if (!ok || !mounted) return;

    _message('Tracking diakhiri.');
    Navigator.pop(context, true);
  }

  Widget _bottomActions() {
    if (_plant.isEnded) return const SizedBox(height: 18);

    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 2, 18, 18),
      child: Column(
        children: [
          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              onPressed: _busy ? null : _harvest,
              icon: _svg('$_images/harvest.svg', size: 20, color: Colors.white),
              label: const Text('Panen',
                  style: TextStyle(fontWeight: FontWeight.w700)),
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.mediumGreen,
                foregroundColor: Colors.white,
                disabledBackgroundColor: AppColors.lightGreen,
                elevation: 0,
                padding: const EdgeInsets.symmetric(vertical: 18),
                shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(22)),
              ),
            ),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              onPressed: _busy ? null : _endTracking,
              icon: _svg('$_images/end_track.svg',
                  size: 20, color: AppColors.red),
              label: const Text(
                'Akhiri Tracking',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.errorBackground,
                foregroundColor: AppColors.red,
                elevation: 0,
                padding: const EdgeInsets.symmetric(vertical: 18),
                shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(22)),
              ),
            ),
          ),
        ],
      ),
    );
  }

  // Menekan tab menutup halaman ini dan membuka tab itu di Beranda.
  void _onNavTap(int index) {
    AppNavigation.homeTab.value = index;
    Navigator.of(context).popUntil((route) => route.isFirst);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: [
          _header(context),
          Expanded(
            child: _loading
                ? const Center(
                    child: CircularProgressIndicator(
                      color: AppColors.mediumGreen,
                    ),
                  )
                : RefreshIndicator(
                    color: AppColors.mediumGreen,
                    onRefresh: _loadAll,
                    child: ListView(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.only(top: 0, bottom: 8),
                      children: [
                        if (_partialError)
                          const Padding(
                            padding: EdgeInsets.fromLTRB(20, 0, 20, 8),
                            child: Text(
                              'Sebagian data belum termuat. Tarik ke bawah untuk memuat ulang.',
                              style: TextStyle(
                                fontSize: 11,
                                color: AppColors.orange,
                              ),
                            ),
                          ),
                        _plantHero(),
                        _harvestCard(),
                        _wateringCard(),
                        _journalCard(),
                        _healthCard(),
                        _activityCard(),
                        _bottomActions(),
                      ],
                    ),
                  ),
          ),
        ],
      ),
      bottomNavigationBar: BottomNavBar(
        currentIndex: 1,
        onTap: _onNavTap,
      ),
    );
  }
}

/// Gaya kalender sama dengan form tambah tanaman.
ThemeData _datePickerTheme(BuildContext context) {
  return Theme.of(context).copyWith(
    colorScheme: const ColorScheme.light(
      primary: AppColors.mediumGreen,
      onPrimary: Colors.white,
      surface: AppColors.background,
      onSurface: AppColors.mediumGreen,
    ),
    textTheme: const TextTheme(
      headlineLarge: TextStyle(fontFamily: 'Alexandria'),
      headlineMedium: TextStyle(fontFamily: 'Alexandria'),
      titleLarge: TextStyle(
        fontFamily: 'Alexandria',
        fontWeight: FontWeight.w600,
        color: AppColors.mediumGreen,
      ),
      bodyLarge: TextStyle(
        fontFamily: 'Alexandria',
        color: AppColors.mediumGreen,
      ),
      bodyMedium: TextStyle(
        fontFamily: 'Alexandria',
        color: AppColors.mediumGreen,
      ),
    ),
    datePickerTheme: DatePickerThemeData(
      backgroundColor: AppColors.background,
      headerBackgroundColor: AppColors.mediumGreen,
      headerForegroundColor: Colors.white,
      headerHeadlineStyle: const TextStyle(
        fontFamily: 'Alexandria',
        fontSize: 24,
        fontWeight: FontWeight.w700,
        color: Colors.white,
      ),
      headerHelpStyle: const TextStyle(
        fontFamily: 'Alexandria',
        fontSize: 13,
        fontWeight: FontWeight.w500,
        color: Colors.white,
      ),
      weekdayStyle: const TextStyle(
        fontFamily: 'Alexandria',
        fontSize: 11,
        fontWeight: FontWeight.w600,
        color: AppColors.mediumGreen,
      ),
      dayStyle: const TextStyle(
        fontFamily: 'Alexandria',
        fontSize: 13,
        fontWeight: FontWeight.w500,
      ),
      yearStyle: const TextStyle(
        fontFamily: 'Alexandria',
        fontSize: 14,
        fontWeight: FontWeight.w600,
      ),
      // Tanggal terpilih menggunakan lingkaran hijau penuh.
      // State selected diprioritaskan, termasuk saat tanggal terpilih adalah hari ini.
      todayForegroundColor: WidgetStateProperty.resolveWith<Color?>((states) {
        if (states.contains(WidgetState.selected)) return Colors.white;
        return AppColors.mediumGreen;
      }),
      todayBackgroundColor: WidgetStateProperty.resolveWith<Color?>((states) {
        if (states.contains(WidgetState.selected)) {
          return AppColors.mediumGreen;
        }
        return AppColors.successBackground;
      }),
      dayForegroundColor: WidgetStateProperty.resolveWith<Color?>((states) {
        if (states.contains(WidgetState.selected)) return Colors.white;
        return AppColors.mediumGreen;
      }),
      dayBackgroundColor: WidgetStateProperty.resolveWith<Color?>((states) {
        if (states.contains(WidgetState.selected)) {
          return AppColors.mediumGreen;
        }
        return Colors.transparent;
      }),
      todayBorder: const BorderSide(color: AppColors.mediumGreen, width: 1),
      confirmButtonStyle: TextButton.styleFrom(
        foregroundColor: AppColors.mediumGreen,
        textStyle: const TextStyle(
          fontFamily: 'Alexandria',
          fontWeight: FontWeight.w600,
        ),
      ),
      cancelButtonStyle: TextButton.styleFrom(
        foregroundColor: AppColors.grey,
        textStyle: const TextStyle(
          fontFamily: 'Alexandria',
          fontWeight: FontWeight.w500,
        ),
      ),
    ),
  );
}

// Gaya isian untuk lembar panen dan akhiri tracking.
const TextStyle _sheetLabelStyle = TextStyle(
  fontSize: 15,
  fontWeight: FontWeight.w700,
  color: AppColors.darkGreen,
);

Widget _sheetIcon(String path) {
  return Padding(
    padding: const EdgeInsets.all(13),
    child: SvgPicture.asset(
      path,
      width: 22,
      height: 22,
      colorFilter: const ColorFilter.mode(
        AppColors.mediumGreen,
        BlendMode.srcIn,
      ),
    ),
  );
}

InputDecoration _sheetDecoration({
  required String iconPath,
  String? hint,
  String? error,
}) {
  OutlineInputBorder border([BorderSide side = BorderSide.none]) {
    return OutlineInputBorder(
      borderRadius: BorderRadius.circular(18),
      borderSide: side,
    );
  }

  return InputDecoration(
    hintText: hint,
    hintStyle: const TextStyle(color: AppColors.mediumGreen, fontSize: 14),
    errorText: error,
    prefixIcon: _sheetIcon(iconPath),
    filled: true,
    fillColor: AppColors.fieldBackground,
    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 18),
    border: border(),
    enabledBorder: border(),
    focusedBorder: border(
      const BorderSide(color: AppColors.mediumGreen),
    ),
  );
}

class _HarvestInput {
  final DateTime date;
  final double? quantityKg;
  final String? note;

  const _HarvestInput({required this.date, this.quantityKg, this.note});
}

/// Lembar isian panen: tanggal, jumlah (kg), dan catatan.
class _HarvestSheet extends StatefulWidget {
  final DateTime firstDate;

  const _HarvestSheet({required this.firstDate});

  @override
  State<_HarvestSheet> createState() => _HarvestSheetState();
}

class _HarvestSheetState extends State<_HarvestSheet> {
  final TextEditingController _kgController = TextEditingController();
  final TextEditingController _noteController = TextEditingController();
  DateTime _date = DateTime.now();
  String? _error;

  @override
  void dispose() {
    _kgController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _date,
      firstDate: widget.firstDate,
      lastDate: DateTime.now(),
      builder: (context, child) => Theme(
        data: _datePickerTheme(context),
        child: child!,
      ),
    );

    if (picked != null) setState(() => _date = picked);
  }

  void _submit() {
    final raw = _kgController.text.trim().replaceAll(',', '.');
    double? kg;

    if (raw.isNotEmpty) {
      kg = double.tryParse(raw);

      if (kg == null || kg < 0) {
        setState(() => _error = 'Jumlah panen harus berupa angka.');
        return;
      }
    }

    Navigator.pop(
      context,
      _HarvestInput(
        date: _date,
        quantityKg: kg,
        note: _noteController.text,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    const inputStyle = TextStyle(color: AppColors.darkGreen, fontSize: 14);

    return Padding(
      padding: EdgeInsets.fromLTRB(
        20,
        12,
        20,
        MediaQuery.of(context).viewInsets.bottom + 28,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Align(
              alignment: Alignment.centerRight,
              child: IconButton(
                onPressed: () => Navigator.pop(context),
                icon: const Icon(
                  Icons.close,
                  color: AppColors.mediumGreen,
                  size: 24,
                ),
              ),
            ),
            const Center(
              child: Text(
                'Catat Panen',
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w700,
                  color: AppColors.darkGreen,
                ),
              ),
            ),
            const SizedBox(height: 28),
            const Text('Tanggal Panen', style: _sheetLabelStyle),
            const SizedBox(height: 8),
            InkWell(
              onTap: _pickDate,
              borderRadius: BorderRadius.circular(18),
              child: InputDecorator(
                decoration: _sheetDecoration(iconPath: 'assets/icons/calendar.svg'),
                child: Text(
                  FormatUtils.date(FormatUtils.apiDate(_date)),
                  style: inputStyle,
                ),
              ),
            ),
            const SizedBox(height: 14),
            const Text('Jumlah Panen (kg)', style: _sheetLabelStyle),
            const SizedBox(height: 8),
            TextField(
              controller: _kgController,
              style: inputStyle,
              keyboardType:
                  const TextInputType.numberWithOptions(decimal: true),
              decoration: _sheetDecoration(
                iconPath: 'assets/images/harvest.svg',
                hint: 'Contoh: 2,5',
                error: _error,
              ),
            ),
            const SizedBox(height: 14),
            const Text('Catatan (opsional)', style: _sheetLabelStyle),
            const SizedBox(height: 8),
            TextField(
              controller: _noteController,
              style: inputStyle,
              maxLines: 2,
              decoration: _sheetDecoration(
                iconPath: 'assets/icons/pencil.svg',
                hint: 'Tulis catatan panen',
              ),
            ),
            const SizedBox(height: 20),
            SizedBox(
              width: double.infinity,
              height: 60,
              child: ElevatedButton(
                onPressed: _submit,
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.mediumGreen,
                  foregroundColor: Colors.white,
                  elevation: 0,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(18),
                  ),
                ),
                child: const Text(
                  'Simpan',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _EndInput {
  final String reason;
  final String text;

  const _EndInput({required this.reason, required this.text});
}

/// Lembar akhiri tracking: alasan wajib, keterangan sesuai aturan backend.
class _EndTrackingSheet extends StatefulWidget {
  const _EndTrackingSheet();

  @override
  State<_EndTrackingSheet> createState() => _EndTrackingSheetState();
}

class _EndTrackingSheetState extends State<_EndTrackingSheet> {
  final TextEditingController _textController = TextEditingController();
  String _reason = 'disease';
  bool _menuOpen = false;
  String? _error;

  @override
  void dispose() {
    _textController.dispose();
    super.dispose();
  }

  // Backend mewajibkan keterangan untuk "penyakit" dan "lainnya".
  bool get _needsText => _reason == 'disease' || _reason == 'other';

  String get _textLabel =>
      _reason == 'disease' ? 'Penyakit atau keterangan' : 'Catatan';

  void _submit() {
    final text = _textController.text.trim();

    if (_needsText && text.isEmpty) {
      setState(() => _error = 'Wajib diisi untuk alasan ini.');
      return;
    }

    Navigator.pop(context, _EndInput(reason: _reason, text: text));
  }

  Widget _reasonRow(String label, {Widget? trailing}) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
      child: Row(
        children: [
          SvgPicture.asset(
            'assets/images/end_track.svg',
            width: 22,
            height: 22,
            colorFilter: const ColorFilter.mode(
              AppColors.darkGreen,
              BlendMode.srcIn,
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w700,
                color: AppColors.darkGreen,
              ),
            ),
          ),
          ?trailing,
        ],
      ),
    );
  }

  // Kartu yang melebar ke bawah saat dibuka.
  Widget _reasonDropdown() {
    return Material(
      color: AppColors.lightGreen,
      borderRadius: BorderRadius.circular(20),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          Ink(
            color: Colors.white.withValues(alpha: 0.45),
            child: InkWell(
              onTap: () => setState(() => _menuOpen = !_menuOpen),
              child: _reasonRow(
                PlantLabels.endReasons[_reason] ?? _reason,
                trailing: Icon(
                  _menuOpen
                      ? Icons.keyboard_arrow_up_rounded
                      : Icons.keyboard_arrow_down_rounded,
                  color: AppColors.darkGreen,
                ),
              ),
            ),
          ),
          if (_menuOpen)
            for (final entry in PlantLabels.endReasons.entries)
              if (entry.key != _reason) ...[
                const Divider(height: 1, color: Colors.white54),
                InkWell(
                  onTap: () => setState(() {
                    _reason = entry.key;
                    _menuOpen = false;
                    _error = null;
                  }),
                  child: _reasonRow(entry.value),
                ),
              ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    const inputStyle = TextStyle(color: AppColors.mediumGreen, fontSize: 14);

    return Padding(
      padding: EdgeInsets.fromLTRB(
        20,
        28,
        20,
        MediaQuery.of(context).viewInsets.bottom + 28,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Center(
              child: Text(
                'Akhiri Tracking',
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w700,
                  color: AppColors.darkGreen,
                ),
              ),
            ),
            const SizedBox(height: 8),
            const Center(
              child: Text(
                'Tanaman akan dipindah ke riwayat dan tidak bisa dilacak lagi.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, color: AppColors.grey),
              ),
            ),
            const SizedBox(height: 24),
            const Text('Alasan', style: _sheetLabelStyle),
            const SizedBox(height: 8),
            _reasonDropdown(),
            if (_needsText) ...[
              const SizedBox(height: 14),
              Text(_textLabel, style: _sheetLabelStyle),
              const SizedBox(height: 8),
              TextField(
                controller: _textController,
                cursorColor: AppColors.mediumGreen,
                style: inputStyle,
                maxLines: 2,
                decoration: _sheetDecoration(
                  iconPath: 'assets/icons/pencil.svg',
                  hint: 'Tulis keterangan',
                  error: _error,
                ),
              ),
            ],
            const SizedBox(height: 20),
            SizedBox(
              width: double.infinity,
              height: 60,
              child: ElevatedButton(
                onPressed: _submit,
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.red,
                  foregroundColor: Colors.white,
                  elevation: 0,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(18),
                  ),
                ),
                child: const Text(
                  'Akhiri Tracking',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}