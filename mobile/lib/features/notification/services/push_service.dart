import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/api/api_client.dart';
import '../../../core/api/api_config.dart';
import '../../../core/constant/app_colors.dart';
import '../../../core/session/session_manager.dart';
import '../../garden/screens/plant_detail_page.dart';
import '../../garden/services/plant_service.dart';
import 'device_registry.dart';
import 'push_message.dart';

final FlutterLocalNotificationsPlugin _local =
    FlutterLocalNotificationsPlugin();

/// Dijalankan Android di isolate terpisah saat aplikasi di latar belakang atau
/// tertutup, jadi harus fungsi tingkat atas dan menyiapkan plugin sendiri.
@pragma('vm:entry-point')
Future<void> onBackgroundPush(RemoteMessage message) async {
  await _initLocal();
  await showPush(message.data);
}

Future<void> _initLocal({DidReceiveNotificationResponseCallback? onTap}) async {
  await _local.initialize(
    settings: const InitializationSettings(
      android: AndroidInitializationSettings('ic_notification'),
    ),
    onDidReceiveNotificationResponse: onTap,
  );
}

@visibleForTesting
Future<void> showPush(Map<String, dynamic> data) async {
  final message = PushMessage.fromData(data);

  if (message == null) return;

  await _local.show(
    id: message.notificationId,
    title: message.title,
    body: message.body,
    payload: message.reminderId,
    notificationDetails: NotificationDetails(
      android: AndroidNotificationDetails(
        'reminders',
        'Pengingat kebun',
        channelDescription: 'Jadwal siram, panen, cuaca, dan kesehatan tanaman',
        importance: Importance.high,
        priority: Priority.high,
        styleInformation: BigTextStyleInformation(message.body),
      ),
    ),
  );
}

/// Notifikasi push dari backend: izin, token HP, tampilan, dan ketukan.
///
/// Kegagalan di sini tidak pernah mengganggu aplikasi. Tanpa
/// `android/app/google-services.json` push mati dan sisanya tetap jalan.
class PushService {
  PushService._();

  static final PushService instance = PushService._();

  static const String _explainedKey = 'push_permission_explained';

  final DeviceRegistry _devices = DeviceRegistry();

  bool _available = false;
  bool _signedIn = false;

  /// Penghapusan token yang sedang berjalan. Login berikutnya menunggunya
  /// supaya tidak mendaftarkan token yang sebentar lagi mati.
  Future<void> _deleting = Future.value();

  /// Pengingat yang diketuk sebelum pengguna masuk; dibuka setelah Beranda.
  String? _pendingReminderId;

  /// Dipanggil sekali di `main()`.
  Future<void> init() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return;

    try {
      await Firebase.initializeApp();
      await _initLocal(onTap: (response) => _onTap(response.payload));

      final launch = await _local.getNotificationAppLaunchDetails();

      if (launch?.didNotificationLaunchApp ?? false) {
        _pendingReminderId = launch?.notificationResponse?.payload;
      }

      FirebaseMessaging.onBackgroundMessage(onBackgroundPush);
      FirebaseMessaging.onMessage.listen((message) => showPush(message.data));
      FirebaseMessaging.instance.onTokenRefresh.listen((token) {
        if (_signedIn) unawaited(_register(token));
      });
      SessionManager.onSessionExpired = _onSessionExpired;

      _available = true;
    } catch (e) {
      debugPrint('Push tidak aktif: $e');
    }
  }

  /// Dipanggil Beranda, yaitu setelah pengguna pasti sudah masuk.
  Future<void> start(BuildContext context) async {
    if (!_available) return;

    _signedIn = true;
    unawaited(_registerCurrentToken());
    await _askPermission(context);

    final pending = _pendingReminderId;
    _pendingReminderId = null;

    if (pending != null) await _openReminder(pending);
  }

  /// Dipanggil sebelum keluar akun, selagi token akses masih berlaku.
  Future<void> stop() async {
    if (!_available) return;

    _signedIn = false;

    try {
      await _devices.unregister().timeout(const Duration(seconds: 5));
    } catch (e) {
      debugPrint('HP gagal dilepas di server: $e');
    }

    await (_deleting = _deleteToken());
  }

  Future<void> _onSessionExpired() async {
    _signedIn = false;
    _deleting = _deleteToken();

    try {
      await _devices.forget();
    } catch (e) {
      debugPrint('Pendaftaran HP gagal dilupakan: $e');
    }
  }

  /// Token yang dihapus membuat FCM menolak kiriman untuk akun lama, walaupun
  /// server belum sempat diberi tahu.
  Future<void> _deleteToken() async {
    try {
      await FirebaseMessaging.instance.deleteToken().timeout(
        const Duration(seconds: 5),
      );
    } catch (e) {
      debugPrint('Token FCM gagal dihapus: $e');
    }
  }

  Future<void> _registerCurrentToken() async {
    try {
      await _deleting;

      final token = await FirebaseMessaging.instance.getToken();

      if (token != null && _signedIn) await _register(token);
    } catch (e) {
      debugPrint('Token FCM tidak tersedia: $e');
    }
  }

  Future<void> _register(String token) async {
    // Untuk `scripts/send_test_push.py`; tidak tercetak di build rilis.
    if (kDebugMode) debugPrint('Token FCM: $token');

    try {
      await _devices.register(token);
    } catch (e) {
      debugPrint('HP gagal didaftarkan: $e');
    }
  }

  /// Menjelaskan manfaatnya dulu, sekali saja, baru meminta izin Android.
  Future<void> _askPermission(BuildContext context) async {
    try {
      final messaging = FirebaseMessaging.instance;
      final current = await messaging.getNotificationSettings();

      if (current.authorizationStatus == AuthorizationStatus.authorized) return;

      final prefs = await SharedPreferences.getInstance();

      if (prefs.getBool(_explainedKey) ?? false) return;
      if (!context.mounted) return;

      final agreed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          backgroundColor: AppColors.background,
          title: const Text('Nyalakan pengingat?'),
          content: const Text(
            'Tanami akan mengingatkan jadwal siram, waktu panen, dan cuaca '
            'yang berisiko untuk tanamanmu.',
          ),
          actions: [
            TextButton(
              style: TextButton.styleFrom(
                foregroundColor: AppColors.mediumGreen,
              ),
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Nanti saja'),
            ),
            FilledButton(
              style: FilledButton.styleFrom(
                backgroundColor: AppColors.mediumGreen,
              ),
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Nyalakan'),
            ),
          ],
        ),
      );

      await prefs.setBool(_explainedKey, true);

      if (agreed ?? false) await messaging.requestPermission();
    } catch (e) {
      debugPrint('Izin notifikasi gagal diminta: $e');
    }
  }

  void _onTap(String? reminderId) {
    if (reminderId == null) return;

    if (_signedIn) {
      unawaited(_openReminder(reminderId));
    } else {
      _pendingReminderId = reminderId;
    }
  }

  /// Menandai pengingat sudah dibaca, lalu membuka tanamannya bila ada.
  Future<void> _openReminder(String reminderId) async {
    try {
      final response = await ApiClient().patch(ApiConfig.reminder(reminderId), {
        'status': 'read',
      });
      final data = response['data'];
      final plantId = data is Map<String, dynamic>
          ? data['plant_id']?.toString()
          : null;

      if (plantId == null) return;

      final plant = await PlantService().getPlant(plantId);

      await SessionManager.navigatorKey.currentState?.push(
        MaterialPageRoute<void>(builder: (_) => PlantDetailPage(plant: plant)),
      );
    } catch (e) {
      debugPrint('Pengingat gagal dibuka: $e');
    }
  }
}
