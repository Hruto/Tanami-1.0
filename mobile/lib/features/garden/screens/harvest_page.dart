import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../../../core/constant/app_colors.dart';
import '../../../core/util/format_utils.dart';
import '../../../shared/app_navigation.dart';
import '../../../shared/bottom_nav_bar.dart';
import '../models/plant_model.dart';
import '../services/plant_service.dart';

/// Halaman pencatatan panen. Mengembalikan HarvestResult jika tersimpan.
class HarvestPage extends StatefulWidget {
  final PlantModel plant;

  const HarvestPage({super.key, required this.plant});

  @override
  State<HarvestPage> createState() => _HarvestPageState();
}

class _HarvestPageState extends State<HarvestPage> {
  static const Map<String, String> _qualities = {
    'gagal': 'Gagal Panen (di bawah 20%)',
    'kurang_optimal': 'Kurang Optimal (20% - 70%)',
    'normal': 'Panen Normal (70% - 100%)',
    'panen_raya': 'Panen Raya (di atas 100%)',
  };

  // Sama dengan EXPECTED_YIELD_KG di backend (app/domain.py).
  static const Map<String, double> _targetKg = {
    'mango': 40,
    'citrus': 25,
    'tomato': 8,
  };

  final PlantService _plantService = PlantService();
  final TextEditingController _kgController = TextEditingController(text: '0');
  final TextEditingController _noteController = TextEditingController();

  DateTime? _date;
  String? _quality;
  bool _qualityOpen = false;
  bool _saving = false;

  @override
  void dispose() {
    _kgController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  double? get _kg =>
      double.tryParse(_kgController.text.trim().replaceAll(',', '.'));

  void _message(String text) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  // Kualitas mengikuti jumlah kg supaya tidak ditolak backend.
  void _syncQuality() {
    final target = _targetKg[widget.plant.commodityCode];
    final kg = _kg;

    setState(() {
      if (target == null || kg == null) return;
      final percent = kg / target * 100;
      _quality = percent < 20
          ? 'gagal'
          : percent < 70
          ? 'kurang_optimal'
          : percent <= 100
          ? 'normal'
          : 'panen_raya';
    });
  }

  void _changeKg(double delta) {
    final value = ((_kg ?? 0) + delta).clamp(0, 1000000).toDouble();
    _kgController.text = value == value.roundToDouble()
        ? value.toStringAsFixed(0)
        : value.toStringAsFixed(1);
    _syncQuality();
  }

  Future<void> _pickDate() async {
    FocusScope.of(context).unfocus();

    final picked = await showDatePicker(
      context: context,
      initialDate: _date ?? DateTime.now(),
      firstDate:
          DateTime.tryParse(widget.plant.plantedAt ?? '') ??
          DateTime.now().subtract(const Duration(days: 3650)),
      lastDate: DateTime.now(),
      builder: (context, child) =>
          Theme(data: _datePickerTheme(context), child: child!),
    );

    if (picked != null && mounted) setState(() => _date = picked);
  }

  Future<void> _save() async {
    final date = _date;
    final kg = _kg;

    if (date == null) {
      _message('Pilih tanggal panen terlebih dahulu.');
      return;
    }

    if (kg == null || kg < 0) {
      _message('Kuantitas panen harus berupa angka.');
      return;
    }

    setState(() => _saving = true);

    try {
      final result = await _plantService.recordHarvest(
        widget.plant.id,
        harvestedAt: date,
        quantityKg: kg,
        quality: _quality,
        note: _noteController.text,
      );

      if (mounted) Navigator.pop(context, result);
    } catch (e) {
      // Tetap di halaman ini agar isian tidak hilang.
      if (!mounted) return;
      setState(() => _saving = false);
      _message(e.toString());
    }
  }

  static const TextStyle _labelStyle = TextStyle(
    fontSize: 15,
    fontWeight: FontWeight.w700,
    color: AppColors.darkGreen,
  );

  static const TextStyle _fieldStyle = TextStyle(
    fontSize: 14,
    fontWeight: FontWeight.w700,
    color: AppColors.mediumGreen,
  );

  Widget _svg(String path, {double size = 20, Color? color}) {
    return SvgPicture.asset(
      path,
      width: size,
      height: size,
      colorFilter: ColorFilter.mode(
        color ?? AppColors.mediumGreen,
        BlendMode.srcIn,
      ),
    );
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
                icon: _svg(
                  'assets/icons/back.svg',
                  size: 25,
                  color: Colors.white,
                ),
              ),
            ),
            Positioned(
              top: 15,
              child: Column(
                children: [
                  _svg(
                    'assets/images/logo_header.svg',
                    size: 28,
                    color: Colors.white,
                  ),
                  const SizedBox(height: 5),
                  const Text(
                    'Hasil Panen',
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

  Widget _dateField() {
    return Material(
      color: AppColors.fieldBackground,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: _pickDate,
        borderRadius: BorderRadius.circular(18),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              _svg('assets/icons/calendar.svg'),
              const SizedBox(width: 10),
              Text(
                _date == null
                    ? 'Pilih tanggal'
                    : FormatUtils.date(FormatUtils.apiDate(_date!)),
                style: _fieldStyle,
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _qualityField() {
    return Material(
      color: Colors.white,
      elevation: _qualityOpen ? 2 : 0,
      borderRadius: BorderRadius.circular(18),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          Ink(
            color: AppColors.fieldBackground,
            child: InkWell(
              onTap: () {
                FocusScope.of(context).unfocus();
                setState(() => _qualityOpen = !_qualityOpen);
              },
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(
                        _qualities[_quality] ?? 'Klik untuk memilih',
                        style: _fieldStyle,
                      ),
                    ),
                    RotatedBox(
                      quarterTurns: _qualityOpen ? 2 : 0,
                      child: _svg('assets/icons/drop_down.svg', size: 16),
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (_qualityOpen)
            for (final entry in _qualities.entries)
              InkWell(
                onTap: () => setState(() {
                  _quality = entry.key;
                  _qualityOpen = false;
                }),
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(16),
                  child: Text(entry.value, style: _fieldStyle),
                ),
              ),
        ],
      ),
    );
  }

  Widget _roundButton(IconData icon, VoidCallback onPressed) {
    return IconButton(
      onPressed: onPressed,
      icon: Icon(icon, color: Colors.white),
      style: IconButton.styleFrom(
        backgroundColor: AppColors.mediumGreen,
        minimumSize: const Size(40, 40),
      ),
    );
  }

  Widget _quantityField() {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: AppColors.fieldBackground,
        borderRadius: BorderRadius.circular(30),
      ),
      child: Row(
        children: [
          _roundButton(Icons.remove, () => _changeKg(-1)),
          Expanded(
            child: TextField(
              controller: _kgController,
              onChanged: (_) => _syncQuality(),
              textAlign: TextAlign.center,
              cursorColor: AppColors.mediumGreen,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              style: const TextStyle(
                fontSize: 22,
                color: AppColors.darkGreen,
              ),
              decoration: const InputDecoration(
                isDense: true,
                border: InputBorder.none,
                suffixText: 'kg',
              ),
            ),
          ),
          _roundButton(Icons.add, () => _changeKg(1)),
        ],
      ),
    );
  }

  Widget _noteField() {
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 4, 12, 4),
      decoration: BoxDecoration(
        color: AppColors.fieldBackground,
        borderRadius: BorderRadius.circular(18),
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
          Expanded(
            child: TextField(
              controller: _noteController,
              minLines: 3,
              maxLines: 5,
              maxLength: 1000,
              cursorColor: AppColors.mediumGreen,
              style: const TextStyle(
                fontSize: 14,
                color: AppColors.mediumGreen,
              ),
              decoration: const InputDecoration(
                border: InputBorder.none,
                counterText: '',
                hintText: 'Tulis catatan...',
                hintStyle: _fieldStyle,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: _svg('assets/icons/edit.svg'),
          ),
        ],
      ),
    );
  }

  Widget _labeled(String label, Widget field) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(label, style: _labelStyle),
          const SizedBox(height: 6),
          field,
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
          Expanded(
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 20),
              children: [
                SvgPicture.asset('assets/images/panen.svg', height: 130),
                const SizedBox(height: 16),
                _labeled('Tanggal Panen', _dateField()),
                _labeled('Kualitas Panen', _qualityField()),
                _labeled('Kuantitas Panen', _quantityField()),
                _labeled('Catatan', _noteField()),
                const SizedBox(height: 10),
                SizedBox(
                  height: 60,
                  child: ElevatedButton(
                    onPressed: _saving ? null : _save,
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.mediumGreen,
                      foregroundColor: Colors.white,
                      elevation: 0,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(18),
                      ),
                    ),
                    child: Text(
                      _saving ? 'Menyimpan...' : 'Simpan Panen',
                      style: const TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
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