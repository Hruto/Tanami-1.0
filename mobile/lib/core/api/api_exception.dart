/// Kesalahan yang berasal dari API atau jaringan.
///
/// [toString] hanya mengembalikan [message], sehingga kode lama yang memakai
/// `e.toString().replaceFirst('Exception: ', '')` tetap menampilkan pesan
/// Indonesia yang sama dari backend.
class ApiException implements Exception {
  final String message;

  /// Kode HTTP. `null` bila gagal sebelum respons diterima (jaringan).
  final int? statusCode;

  /// `error.code` dari amplop galat backend, mis. `validation_error`.
  final String? code;

  /// `error.details` dari backend, mis. `{"field": "reason"}`.
  final Map<String, dynamic>? details;

  const ApiException(
    this.message, {
    this.statusCode,
    this.code,
    this.details,
  });

  bool get isUnauthorized => statusCode == 401;

  bool get isNetwork => statusCode == null;

  /// Nama field yang ditolak backend, bila ada.
  String? get field => details?['field']?.toString();

  @override
  String toString() => message;
}
