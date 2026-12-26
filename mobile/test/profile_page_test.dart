import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mobile/core/storage/token_storage.dart';
import 'package:mobile/features/home/services/user_service.dart';
import 'package:mobile/features/profile/screens/profile_page.dart';

const Map<String, dynamic> _user = {
  'id': '1',
  'email': 'tini@example.com',
  'username': 'tini_8',
  'full_name': 'Tini Wulandari',
  'role': 'user',
  'avatar_url': null,
};

final List<http.Request> _sent = [];

Future<http.Response> _backend(http.Request request) async {
  _sent.add(request);
  final path = request.url.path;

  if (path.endsWith('/auth/logout')) return http.Response('', 204);

  if (path.endsWith('/notification-settings')) {
    final patch = request.method == 'PATCH' ? jsonDecode(request.body) : null;
    return http.Response(
      jsonEncode({
        'data': {
          'enabled': patch?['enabled'] ?? {'watering': true, 'photo': true},
        },
      }),
      200,
    );
  }

  return http.Response(
    jsonEncode({
      'data': {
        ..._user,
        if (request.method == 'PATCH')
          'tokens': {'access_token': 'a2', 'refresh_token': 'r2'},
      },
    }),
    200,
  );
}

void main() {
  setUp(() async {
    _sent.clear();
    FlutterSecureStorage.setMockInitialValues({});
    await TokenStorage.saveTokens(accessToken: 'a1', refreshToken: 'r1');
  });

  Future<void> withBackend(Future<void> Function() body) =>
      http.runWithClient(body, () => MockClient(_backend));

  Future<void> openProfile(WidgetTester tester) async {
    tester.view.physicalSize = const Size(1080, 2400);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        initialRoute: '/profil',
        routes: {
          '/': (_) => const Text('halaman awal'),
          '/profil': (_) => const ProfilePage(),
        },
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('shows the signed-in account', (tester) async {
    await withBackend(() async {
      await openProfile(tester);

      expect(find.text('tini_8'), findsOneWidget);
      expect(find.text('Tini Wulandari'), findsOneWidget);
      expect(find.text('tini@example.com'), findsOneWidget);
    });
  });

  testWidgets('the switch turns every notification type off', (tester) async {
    await withBackend(() async {
      await openProfile(tester);
      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();

      expect(jsonDecode(_sent.last.body), {
        'enabled': {'watering': false, 'photo': false},
      });
      expect(tester.widget<Switch>(find.byType(Switch)).value, isFalse);
    });
  });

  testWidgets('logout revokes the session and leaves', (tester) async {
    await withBackend(() async {
      await openProfile(tester);
      await tester.tap(find.text('Keluar Akun'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Keluar'));
      await tester.pumpAndSettle();

      expect(jsonDecode(_sent.last.body), {'refresh_token': 'r1'});
      expect(await TokenStorage.getAccessToken(), isNull);
      expect(find.text('halaman awal'), findsOneWidget);
    });
  });

  test('changing the password stores the new tokens', () async {
    await withBackend(() async {
      await UserService().changePassword(
        currentPassword: 'lama-1234',
        newPassword: 'baru-1234',
      );

      expect(await TokenStorage.getAccessToken(), 'a2');
      expect(await TokenStorage.getRefreshToken(), 'r2');
    });
  });
}
