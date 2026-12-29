import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile/core/storage/token_storage.dart';
import 'package:mobile/features/notification/services/device_registry.dart';
import 'package:mobile/features/notification/services/push_message.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('PushMessage', () {
    test('membaca muatan dari backend', () {
      final message = PushMessage.fromData({
        'type': 'reminder',
        'reminder_id': 'a3d1',
        'title': 'Panen sudah dekat',
        'body': 'Cek MGA-001.',
      })!;

      expect(message.title, 'Panen sudah dekat');
      expect(message.body, 'Cek MGA-001.');
      expect(message.reminderId, 'a3d1');
    });

    test('muatan kosong tidak ditampilkan', () {
      expect(PushMessage.fromData({'type': 'reminder'}), isNull);
    });

    test('pengingat yang sama memakai ID notifikasi yang sama', () {
      PushMessage of(String id) =>
          PushMessage.fromData({'title': 't', 'reminder_id': id})!;

      expect(of('a').notificationId, of('a').notificationId);
      expect(of('a').notificationId, isNot(of('b').notificationId));
      expect(
        of('f47ac10b-58cc-4372-a567-0e02b2c3d479').notificationId,
        inInclusiveRange(0, 0x7fffffff),
      );
    });
  });

  test('HP didaftarkan lalu dilepas dengan ID dari backend', () async {
    FlutterSecureStorage.setMockInitialValues({});
    SharedPreferences.setMockInitialValues({});
    await TokenStorage.saveTokens(accessToken: 'a', refreshToken: 'r');

    final sent = <http.Request>[];
    final client = MockClient((request) async {
      sent.add(request);
      return request.method == 'POST'
          ? http.Response(
              jsonEncode({
                'data': {'id': 'dev-1'},
              }),
              201,
            )
          : http.Response('', 204);
    });

    await http.runWithClient(() async {
      final registry = DeviceRegistry();
      await registry.register('token-fcm-123');
      await registry.unregister();
      await registry.unregister(); // Sudah dilepas: tidak ada permintaan lagi.
    }, () => client);

    expect(sent.map((r) => r.method), ['POST', 'DELETE']);
    expect(jsonDecode(sent.first.body), {
      'fcm_token': 'token-fcm-123',
      'platform': 'android',
    });
    expect(sent.last.url.path, endsWith('/devices/dev-1'));
  });
}
