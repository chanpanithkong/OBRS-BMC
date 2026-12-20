import 'package:flutter/foundation.dart';

/// Where the server is. Set it when building:
/// `flutter build apk --dart-define=API_BASE_URL=https://booking.example.com`
abstract final class AppConfig {
  static const String _fromBuild = String.fromEnvironment('API_BASE_URL');

  static String get serverUrl {
    if (_fromBuild.isNotEmpty) return _fromBuild.replaceAll(RegExp(r'/+$'), '');
    // An Android emulator reaches the development computer at 10.0.2.2
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8080';
    return 'http://localhost:8080';
  }
}
