import 'package:flutter/foundation.dart';

/// Where the server is. Test builds can change it inside the app; for passengers it is set when building:
/// `flutter build apk --dart-define=API_BASE_URL=https://booking.example.com`
abstract final class AppConfig {
  static const String _fromBuild = String.fromEnvironment('API_BASE_URL');

  static String get serverUrl {
    if (_fromBuild.isNotEmpty) return _fromBuild.replaceAll(RegExp(r'/+$'), '');
    // An Android emulator reaches the development computer at 10.0.2.2
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) return 'http://10.0.2.2:8080';
    return 'http://localhost:8080';
  }

  /// Debug and profile builds only. Passengers must not be talked into using a false server.
  static const bool canChangeServer = !kReleaseMode;

  /// Turns what a person types into an address, or null when it is none. `192.168.1.10` is a development
  /// computer: plain HTTP on port 8080. A name such as `booking.example.com` is HTTPS.
  static String? parseServer(String typed) {
    var text = typed.trim();
    if (text.isEmpty || text.contains(RegExp(r'\s'))) return null;
    final hasScheme = text.contains('://');
    if (!hasScheme) text = 'http://$text';
    final uri = Uri.tryParse(text);
    if (uri == null || uri.host.isEmpty || !(uri.isScheme('http') || uri.isScheme('https'))) return null;
    if (hasScheme) return uri.origin;
    final local = uri.host == 'localhost' || RegExp(r'^[\d.]+$').hasMatch(uri.host);
    if (local) return uri.hasPort ? uri.origin : '${uri.origin}:8080';
    return uri.replace(scheme: 'https').origin;
  }
}
