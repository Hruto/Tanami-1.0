/// Pemformat tanggal dan waktu berbahasa Indonesia yang dipakai lintas layar.
class FormatUtils {
  FormatUtils._();

  static const List<String> _months = [
    'Januari',
    'Februari',
    'Maret',
    'April',
    'Mei',
    'Juni',
    'Juli',
    'Agustus',
    'September',
    'Oktober',
    'November',
    'Desember',
  ];

  /// `2026-12-11` atau ISO lengkap -> `11 Desember 2026`. `-` bila kosong.
  static String date(String? value) {
    final parsed = DateTime.tryParse(value ?? '');

    if (parsed == null) return value == null || value.isEmpty ? '-' : value;

    final local = parsed.isUtc ? parsed.toLocal() : parsed;

    return '${local.day} ${_months[local.month - 1]} ${local.year}';
  }

  /// `yyyy-MM-dd` untuk dikirim ke API.
  static String apiDate(DateTime date) {
    final month = date.month.toString().padLeft(2, '0');
    final day = date.day.toString().padLeft(2, '0');

    return '${date.year}-$month-$day';
  }

  /// `2 hari yang lalu`, `3 jam yang lalu`, dan seterusnya.
  static String timeAgo(String? value) {
    final parsed = DateTime.tryParse(value ?? '');

    if (parsed == null) return '';

    final diff = DateTime.now().difference(parsed.toLocal());

    if (diff.inMinutes < 1) return 'Baru saja';
    if (diff.inMinutes < 60) return '${diff.inMinutes} menit yang lalu';
    if (diff.inHours < 24) return '${diff.inHours} jam yang lalu';
    if (diff.inDays < 30) return '${diff.inDays} hari yang lalu';

    return date(value);
  }

  /// Nama jenis tanaman dari kode komoditas.
  static String commodity(String? code) {
    switch (code) {
      case 'mango':
        return 'Mangga';
      case 'citrus':
        return 'Jeruk';
      case 'tomato':
        return 'Tomat';
      default:
        return 'Umum';
    }
  }
}
