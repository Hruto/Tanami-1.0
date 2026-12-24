import 'package:flutter/foundation.dart';

/// Penghubung antara halaman yang dibuka di atas Beranda dan tab Beranda.
///
/// Halaman seperti Detail Tanaman memakai bar navigasi yang sama. Menekan
/// sebuah tab di sana mengisi [homeTab], menutup halaman sampai Beranda,
/// lalu Beranda berpindah ke tab itu.
class AppNavigation {
  AppNavigation._();

  /// 0 Beranda, 1 Kebun, 2 Riwayat, 3 Forum, 4 Profil.
  static final ValueNotifier<int> homeTab = ValueNotifier<int>(0);
}
