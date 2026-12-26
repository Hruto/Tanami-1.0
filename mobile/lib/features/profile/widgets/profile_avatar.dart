import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../../../core/constant/app_colors.dart';

/// Foto profil bulat; ikon orang bila belum ada foto atau gagal dimuat.
class ProfileAvatar extends StatelessWidget {
  final String? url;

  const ProfileAvatar({super.key, this.url});

  Widget _placeholder() {
    return Padding(
      padding: const EdgeInsets.all(22),
      child: SvgPicture.asset(
        'assets/icons/person_filled.svg',
        colorFilter: const ColorFilter.mode(
          AppColors.mediumGreen,
          BlendMode.srcIn,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 135,
      height: 135,
      padding: const EdgeInsets.all(5),
      decoration: const BoxDecoration(
        shape: BoxShape.circle,
        color: AppColors.mediumGreen,
      ),
      child: ClipOval(
        child: ColoredBox(
          color: AppColors.lightGreen,
          child: url == null
              ? _placeholder()
              : Image.network(
                  url!,
                  fit: BoxFit.cover,
                  errorBuilder: (_, _, _) => _placeholder(),
                ),
        ),
      ),
    );
  }
}
