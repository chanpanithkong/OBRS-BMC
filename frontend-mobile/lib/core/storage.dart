import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Everything the app keeps on the phone. Sign-in tokens go to the system key store,
/// the rest (language, theme, saved ticket) to normal app storage.
abstract class AppStorage {
  Future<String?> readSecret(String key);
  Future<void> writeSecret(String key, String? value);
  String? read(String key);
  Future<void> write(String key, String? value);

  Map<String, dynamic>? readJson(String key) {
    final raw = read(key);
    if (raw == null) return null;
    try {
      return jsonDecode(raw) as Map<String, dynamic>;
    } catch (_) {
      return null;
    }
  }

  Future<void> writeJson(String key, Map<String, dynamic>? value) =>
      write(key, value == null ? null : jsonEncode(value));
}

class DeviceStorage extends AppStorage {
  DeviceStorage._(this._prefs);

  final SharedPreferences _prefs;
  static const _secure = FlutterSecureStorage();

  static Future<DeviceStorage> open() async => DeviceStorage._(await SharedPreferences.getInstance());

  @override
  Future<String?> readSecret(String key) async {
    try {
      return await _secure.read(key: key);
    } catch (_) {
      // The key store can become unreadable after a phone restore: sign in again
      return null;
    }
  }

  @override
  Future<void> writeSecret(String key, String? value) =>
      value == null ? _secure.delete(key: key) : _secure.write(key: key, value: value);

  @override
  String? read(String key) => _prefs.getString(key);

  @override
  Future<void> write(String key, String? value) async {
    if (value == null) {
      await _prefs.remove(key);
    } else {
      await _prefs.setString(key, value);
    }
  }
}

/// Keeps everything in memory, for tests.
class MemoryStorage extends AppStorage {
  final Map<String, String> values = {};

  @override
  Future<String?> readSecret(String key) async => values[key];

  @override
  Future<void> writeSecret(String key, String? value) => write(key, value);

  @override
  String? read(String key) => values[key];

  @override
  Future<void> write(String key, String? value) async {
    if (value == null) {
      values.remove(key);
    } else {
      values[key] = value;
    }
  }
}
