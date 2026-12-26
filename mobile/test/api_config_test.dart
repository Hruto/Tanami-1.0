import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/core/api/api_config.dart';

/// The same compile-time define `ApiConfig` reads, so a verification run with
/// `--dart-define=API_BASE_URL=...` does not look like a regression here.
const String _override = String.fromEnvironment('API_BASE_URL');

void main() {
  test('every platform uses the loopback address (adb reverse on Android)', () {
    const base = _override != '' ? _override : 'http://127.0.0.1:8000/api/v1';
    expect(ApiConfig.baseUrl, base);
    expect(ApiConfig.login, '$base/auth/login');
  });

  test('media paths become absolute, other hosts are kept', () {
    expect(
      ApiConfig.resolveMediaUrl('/media/a.jpg'),
      '${ApiConfig.origin}/media/a.jpg',
    );
    expect(
      ApiConfig.resolveMediaUrl('https://cdn.example/a.jpg'),
      'https://cdn.example/a.jpg',
    );
    expect(ApiConfig.resolveMediaUrl(null), isNull);
  });
}
