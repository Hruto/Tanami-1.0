
import 'package:flutter/material.dart';

import 'core/session/session_manager.dart';
import 'core/theme/app_theme.dart';
import 'features/auth/screens/welcome_page.dart';
import 'features/auth/screens/login_page.dart';
import 'features/auth/screens/register_page.dart';
import 'features/home/screens/home_page.dart';
import 'features/notification/services/push_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await PushService.instance.init();

  runApp(const TanamiApp());
}

class TanamiApp extends StatelessWidget {
  const TanamiApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'Tanami',
      theme: AppTheme.lightTheme,
      navigatorKey: SessionManager.navigatorKey,
      initialRoute: '/',
      routes: {
        '/': (context) => const WelcomePage(),
        '/login': (context) => const LoginPage(),
        '/register': (context) => const RegisterPage(),
        '/home': (context) => const HomePage(),
      },
    );
  }
}
