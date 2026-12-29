/// Isi notifikasi dari backend (`docs/design.md` bagian 15).
///
/// Backend hanya mengirim `data`, tanpa `notification`, sehingga Android tidak
/// menampilkan apa pun sendiri: aplikasi yang harus membuat notifikasinya.
class PushMessage {
  final String title;
  final String body;
  final String? reminderId;

  const PushMessage({required this.title, required this.body, this.reminderId});

  /// `null` bila tidak ada yang bisa ditampilkan.
  static PushMessage? fromData(Map<String, dynamic> data) {
    final title = data['title']?.toString().trim() ?? '';
    final body = data['body']?.toString().trim() ?? '';

    if (title.isEmpty && body.isEmpty) return null;

    final reminderId = data['reminder_id']?.toString();

    return PushMessage(
      title: title.isEmpty ? 'Tanami' : title,
      body: body,
      reminderId: reminderId == null || reminderId.isEmpty ? null : reminderId,
    );
  }

  /// ID notifikasi Android. Pengingat yang sama selalu mendapat ID yang sama,
  /// jadi kiriman ulang mengganti notifikasi lama, bukan menumpuk.
  int get notificationId {
    final key = reminderId ?? '$title\n$body';

    return key.codeUnits.fold(
      0,
      (hash, unit) => (hash * 31 + unit) & 0x7fffffff,
    );
  }
}
