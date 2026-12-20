import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:obrs_mobile/core/api_client.dart';
import 'package:obrs_mobile/core/storage.dart';

http.Response json(Object body, [int status = 200]) => http.Response(jsonEncode(body), status);

void main() {
  late int renewals;
  late bool ended;

  Future<ApiClient> client(http.Response Function() renew) async {
    renewals = 0;
    ended = false;
    final api = ApiClient(
      serverUrl: 'http://test',
      storage: MemoryStorage(),
      client: MockClient((request) async {
        await Future<void>.delayed(const Duration(milliseconds: 5));
        if (request.url.path.endsWith('/auth/refresh')) {
          renewals++;
          return renew();
        }
        if (request.headers['Authorization'] == 'Bearer new') return json({'ok': true});
        return json({
          'error': {'code': 'UNAUTHENTICATED', 'message': 'Sign in'},
        }, 401);
      }),
    )..onSessionEnded = () => ended = true;
    await api.setTokens('old', 'r1');
    return api;
  }

  test('requests that expire together share one renewal', () async {
    final api = await client(() => json({'access_token': 'new', 'refresh_token': 'r2'}));
    final answers = await Future.wait([for (var i = 0; i < 4; i++) api.get('/bookings')]);
    expect(answers, everyElement({'ok': true}));
    expect(renewals, 1);
    expect(ended, isFalse);
  });

  test('a refused renewal signs out', () async {
    final api = await client(() => json({'detail': 'no'}, 401));
    await expectLater(api.get('/bookings'), throwsA(isA<ApiException>().having((e) => e.refused, 'refused', true)));
    expect(ended, isTrue);
  });

  test('a broken server or connection does not sign out', () async {
    for (final renew in [() => http.Response('down', 502), () => throw http.ClientException('offline')]) {
      final api = await client(renew);
      await expectLater(
        api.get('/bookings'),
        throwsA(isA<ApiException>().having((e) => e.unreachable, 'unreachable', true)),
      );
      expect(ended, isFalse);
      expect(api.hasToken, isTrue);
    }
  });
}
