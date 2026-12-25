import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../../../core/constant/app_colors.dart';
import '../../../core/util/format_utils.dart';
import '../../../shared/app_navigation.dart';
import '../../../shared/bottom_nav_bar.dart';
import '../models/scan_result.dart';
import '../services/disease_api_service.dart';
import 'disease_result_page.dart';

class DiseaseHistoryPage extends StatefulWidget {
  final String plantId;

  const DiseaseHistoryPage({super.key, required this.plantId});

  @override
  State<DiseaseHistoryPage> createState() => _DiseaseHistoryPageState();
}

class _DiseaseHistoryPageState extends State<DiseaseHistoryPage> {
  final DiseaseApiService _service = DiseaseApiService();

  List<ScanHistoryItem> _scans = const [];
  bool _loading = true;
  String? _error;
  String? _openingId;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final scans = await _service.getPlantScans(widget.plantId, limit: 50);
      if (!mounted) return;
      setState(() {
        _scans = scans;
        _error = null;
        _loading = false;
      });
    } catch (e) {
      debugPrint('Riwayat penyakit gagal dimuat: $e');
      if (!mounted) return;
      setState(() {
        _error = 'Riwayat gagal dimuat. Tarik ke bawah untuk mencoba lagi.';
        _loading = false;
      });
    }
  }

  Future<void> _openDetail(ScanHistoryItem item) async {
    if (_openingId != null) return;
    setState(() => _openingId = item.id);

    try {
      final result = await _service.getScanDetail(item.id);
      if (!mounted) return;
      await Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => DiseaseResultPage(result: result)),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString())),
      );
    } finally {
      if (mounted) setState(() => _openingId = null);
    }
  }

  Widget _header() {
    return Container(
      height: 134,
      width: double.infinity,
      decoration: const BoxDecoration(
        color: AppColors.mediumGreen,
        borderRadius: BorderRadius.vertical(bottom: Radius.circular(28)),
      ),
      child: SafeArea(
        bottom: false,
        child: Stack(
          alignment: Alignment.center,
          children: [
            Positioned(
              left: 8,
              top: 6,
              child: IconButton(
                onPressed: () => Navigator.pop(context),
                icon: SvgPicture.asset(
                  'assets/icons/back.svg',
                  width: 25,
                  height: 25,
                  colorFilter: const ColorFilter.mode(
                    Colors.white,
                    BlendMode.srcIn,
                  ),
                ),
              ),
            ),
            Positioned(
              top: 15,
              child: Column(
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
                    'Riwayat Penyakit',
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

  Widget _thumbnail(ScanHistoryItem item) {
    final placeholder = Container(
      color: AppColors.lightGreen,
      child: const Icon(Icons.eco_outlined, color: AppColors.mediumGreen),
    );
    final url = item.thumbnailUrl;

    return ClipRRect(
      borderRadius: BorderRadius.circular(16),
      child: SizedBox(
        width: 102,
        height: 102,
        child: url == null
            ? placeholder
            : Image.network(
                url,
                fit: BoxFit.cover,
                errorBuilder: (_, _, _) => placeholder,
              ),
      ),
    );
  }

  Widget _scanCard(ScanHistoryItem item) {
    final title = item.isHealthy == true ? 'Kondisi Sehat' : item.title;

    return Container(
      margin: const EdgeInsets.only(bottom: 18),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.10),
            blurRadius: 10,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _thumbnail(item),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w700,
                    color: AppColors.darkGreen,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  item.preventionSummary ?? '',
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 10, color: AppColors.grey),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    SvgPicture.asset(
                      'assets/icons/calendar.svg',
                      width: 14,
                      height: 14,
                      colorFilter: const ColorFilter.mode(
                        AppColors.grey,
                        BlendMode.srcIn,
                      ),
                    ),
                    const SizedBox(width: 5),
                    Expanded(
                      child: Text(
                        FormatUtils.date(item.capturedAt),
                        style: const TextStyle(
                          fontSize: 11,
                          color: AppColors.grey,
                        ),
                      ),
                    ),
                    ElevatedButton(
                      onPressed: () => _openDetail(item),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppColors.mediumGreen,
                        foregroundColor: Colors.white,
                        elevation: 0,
                        minimumSize: const Size(56, 28),
                        padding: const EdgeInsets.symmetric(horizontal: 10),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(8),
                        ),
                      ),
                      child: Text(
                        _openingId == item.id ? '...' : 'Detail',
                        style: const TextStyle(fontSize: 11),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _content() {
    if (_loading) {
      return const Center(
        child: CircularProgressIndicator(color: AppColors.mediumGreen),
      );
    }

    final message = _error ??
        (_scans.isEmpty ? 'Belum ada riwayat kesehatan tanaman' : null);

    return RefreshIndicator(
      color: AppColors.mediumGreen,
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(18, 28, 18, 18),
        children: [
          if (message != null)
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 13, color: AppColors.grey),
            )
          else
            ..._scans.map(_scanCard),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.background,
      body: Column(
        children: [
          _header(),
          Expanded(child: _content()),
        ],
      ),
      bottomNavigationBar: BottomNavBar(
        currentIndex: 1,
        onTap: (index) {
          AppNavigation.homeTab.value = index;
          Navigator.of(context).popUntil((route) => route.isFirst);
        },
      ),
    );
  }
}