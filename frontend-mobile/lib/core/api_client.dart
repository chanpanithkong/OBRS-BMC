import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'storage.dart';

typedef Json = Map<String, dynamic>;

class ApiException implements Exception {
  const ApiException(this.status, this.code, this.message);

  /// 0 when the server could not be reached at all.
  final int status;
  final String code;
  final String message;

  bool get unreachable => status == 0 || status >= 500;
  bool get refused => status == 401 || status == 403;

  @override
  String toString() => message;
}

/// Talks to the same `/api/v1` the passenger website uses.
class ApiClient {
  ApiClient({required this.serverUrl, required this.storage, http.Client? client}) : _http = client ?? http.Client();

  static const _accessKey = 'obrs_access_token';
  static const _refreshKey = 'obrs_refresh_token';
  static const _timeout = Duration(seconds: 30);

  String serverUrl;
  final AppStorage storage;
  final http.Client _http;

  String? _access;
  String? _refresh;
  Future<bool>? _refreshing;

  /// Called when the server no longer accepts this sign-in.
  void Function()? onSessionEnded;

  bool get hasToken => _access != null;

  Future<void> loadTokens() async {
    _access = await storage.readSecret(_accessKey);
    _refresh = await storage.readSecret(_refreshKey);
  }

  Future<void> setTokens(String? access, String? refresh) async {
    _access = access;
    _refresh = refresh;
    await storage.writeSecret(_accessKey, access);
    await storage.writeSecret(_refreshKey, refresh);
  }

  Future<Json> get(String path, {Map<String, String>? query, bool auth = true}) async =>
      _decode(await _send('GET', path, query: query, auth: auth));

  Future<Json> post(String path, [Json body = const {}, bool auth = true, String? idempotencyKey]) async =>
      _decode(await _send('POST', path, body: body, auth: auth, idempotencyKey: idempotencyKey));

  Future<Json> patch(String path, Json body) async => _decode(await _send('PATCH', path, body: body));

  Future<Uint8List> download(String path, {Map<String, String>? query}) async =>
      (await _send('GET', path, query: query)).bodyBytes;

  /// Whether a booking server answers at this address. Sends no sign-in.
  Future<bool> answersAt(String url) async {
    try {
      final res = await _http.get(Uri.parse('$url/health/ready')).timeout(const Duration(seconds: 8));
      return res.statusCode == 200 && _decode(res)['ticket_key_id'] != null;
    } catch (_) {
      return false;
    }
  }

  Json _decode(http.Response res) {
    if (res.statusCode == 204 || res.bodyBytes.isEmpty) return {};
    final data = jsonDecode(utf8.decode(res.bodyBytes));
    return data is Json ? data : {'items': data};
  }

  Future<http.Response> _send(
    String method,
    String path, {
    Map<String, String>? query,
    Json? body,
    bool auth = true,
    String? idempotencyKey,
  }) async {
    final uri = Uri.parse('$serverUrl/api/v1$path').replace(queryParameters: query);

    Future<http.Response> once() {
      final request = http.Request(method, uri)
        ..headers['Accept'] = 'application/json'
        ..headers['Content-Type'] = 'application/json';
      if (auth && _access != null) request.headers['Authorization'] = 'Bearer $_access';
      if (idempotencyKey != null) request.headers['Idempotency-Key'] = idempotencyKey;
      if (body != null) request.body = jsonEncode(body);
      return _transport(request);
    }

    final usedToken = _access;
    var res = await once();
    if (res.statusCode == 401 && auth && _refresh != null) {
      // Another request may already have renewed the token while this one was on its way
      if (_access != usedToken || await _renew()) res = await once();
    }
    if (res.statusCode >= 400) throw _error(res);
    return res;
  }

  Future<http.Response> _transport(http.Request request) async {
    try {
      return await http.Response.fromStream(await _http.send(request).timeout(_timeout)).timeout(_timeout);
    } on TimeoutException {
      throw const ApiException(0, 'NO_CONNECTION', noConnection);
    } on http.ClientException {
      throw const ApiException(0, 'NO_CONNECTION', noConnection);
    } catch (_) {
      // dart:io's SocketException and HandshakeException, which web builds do not have
      throw const ApiException(0, 'NO_CONNECTION', noConnection);
    }
  }

  static const noConnection = 'No connection to the server. Check your internet and try again.';

  /// The server ends the whole sign-in when one refresh token is used twice, so requests
  /// that expire together must share a single renewal.
  Future<bool> _renew() => _refreshing ??= _renewOnce().whenComplete(() => _refreshing = null);

  Future<bool> _renewOnce() async {
    final request = http.Request('POST', Uri.parse('$serverUrl/api/v1/auth/refresh'))
      ..headers['Content-Type'] = 'application/json'
      ..body = jsonEncode({'refresh_token': _refresh});
    final res = await _transport(request);
    if (res.statusCode >= 500) throw _error(res);
    if (res.statusCode != 200) {
      onSessionEnded?.call();
      return false;
    }
    final data = _decode(res);
    await setTokens(data['access_token'] as String, data['refresh_token'] as String?);
    return true;
  }

  ApiException _error(http.Response res) {
    dynamic body;
    try {
      body = jsonDecode(utf8.decode(res.bodyBytes));
    } catch (_) {
      body = null;
    }
    final error = body is Map ? body['error'] : null;
    final detail = body is Map ? body['detail'] : null;
    final source = error is Map ? error : (detail is Map ? detail : const {});
    return ApiException(
      res.statusCode,
      '${source['code'] ?? 'HTTP_${res.statusCode}'}',
      '${source['message'] ?? (detail is String ? detail : 'Request failed (${res.statusCode})')}',
    );
  }
}
