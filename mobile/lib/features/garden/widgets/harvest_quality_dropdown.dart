import 'package:flutter/material.dart';

import '../../../core/constant/app_colors.dart';
import '../models/plant_extras.dart';

/// Pilihan "Kualitas Panen": kartu yang melebar ke bawah saat dibuka.
class HarvestQualityDropdown extends StatefulWidget {
  /// Kode backend yang terpilih, `null` bila belum memilih.
  final String? value;
  final String? error;
  final ValueChanged<String> onChanged;

  const HarvestQualityDropdown({
    super.key,
    required this.value,
    required this.onChanged,
    this.error,
  });

  @override
  State<HarvestQualityDropdown> createState() => _HarvestQualityDropdownState();
}

class _HarvestQualityDropdownState extends State<HarvestQualityDropdown> {
  bool _open = false;

  void _select(String code) {
    setState(() => _open = false);
    widget.onChanged(code);
  }

  @override
  Widget build(BuildContext context) {
    final error = widget.error;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Material(
          color: AppColors.fieldBackground,
          borderRadius: BorderRadius.circular(18),
          clipBehavior: Clip.antiAlias,
          child: Column(
            children: [
              InkWell(
                onTap: () => setState(() => _open = !_open),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 14,
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          PlantLabels.harvestQualities[widget.value] ??
                              'Klik untuk memilih',
                          style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w700,
                            color: AppColors.mediumGreen,
                          ),
                        ),
                      ),
                      Icon(
                        _open
                            ? Icons.keyboard_arrow_up_rounded
                            : Icons.keyboard_arrow_down_rounded,
                        color: AppColors.mediumGreen,
                      ),
                    ],
                  ),
                ),
              ),
              if (_open)
                for (final option in PlantLabels.harvestQualities.entries)
                  InkWell(
                    onTap: () => _select(option.key),
                    child: Container(
                      width: double.infinity,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 13,
                      ),
                      child: Text(
                        option.value,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                          color: AppColors.darkGreen,
                        ),
                      ),
                    ),
                  ),
            ],
          ),
        ),
        if (error != null)
          Padding(
            padding: const EdgeInsets.only(left: 16, top: 6),
            child: Text(
              error,
              style: const TextStyle(fontSize: 12, color: AppColors.red),
            ),
          ),
      ],
    );
  }
}
