import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:obrs_mobile/app.dart';
import 'package:obrs_mobile/core/api_client.dart';
import 'package:obrs_mobile/core/app_state.dart';
import 'package:obrs_mobile/core/i18n.dart';
import 'package:obrs_mobile/core/storage.dart';
import 'package:obrs_mobile/core/theme.dart';
import 'package:obrs_mobile/models/booking_flow.dart';
import 'package:obrs_mobile/screens/booking_screen.dart';
import 'package:obrs_mobile/screens/pay_screen.dart';
import 'package:obrs_mobile/screens/payment_result_screen.dart';
import 'package:obrs_mobile/screens/search_screen.dart';
import 'package:obrs_mobile/screens/seats_screen.dart';
import 'package:obrs_mobile/screens/ticket_screen.dart';
import 'package:obrs_mobile/widgets/ticket_shape.dart';
import 'package:qr_flutter/qr_flutter.dart';

final booking = <String, dynamic>{
  'id': 'b1',
  'pnr': 'ABC123',
  'status': 'ticketed',
  'total': '12.50',
  'currency': 'USD',
  'origin_service_date': '2026-12-21',
  'items': [
    {'id': 'i1', 'item_state': 'active', 'trip_status': 'scheduled'},
  ],
  'tickets': [
    {
      'id': 't1',
      'item_id': 'i1',
      'serial': 'TKT-1',
      'revision': 1,
      'status': 'issued',
      'snapshot': {
        'pnr': 'ABC123',
        'traveler_name': 'Sok Dara',
        'seat_label': '1A',
        'from_station_code': 'PNH',
        'to_station_code': 'SR',
        'opaque_credential': 'secret-token',
      },
    },
  ],
};

void main() {
  late AppState app;
  late List<http.Request> sent;
  late Object Function(http.Request) answer;

  Json bodyOf(String path) =>
      jsonDecode(sent.lastWhere((r) => r.method == 'POST' && r.url.path == '/api/v1$path').body) as Json;

  setUp(() async {
    sent = [];
    final storage = MemoryStorage();
    final words = {
      for (final l in [AppLang.km, AppLang.zh])
        l: (jsonDecode(File('assets/locales/${l.name}.json').readAsStringSync()) as Map).cast<String, String>(),
    };
    app = AppState(
      api: ApiClient(
        serverUrl: 'http://test',
        storage: storage,
        client: MockClient((request) async {
          sent.add(request);
          final result = answer(request);
          if (result is http.Response) return result;
          return http.Response.bytes(utf8.encode(jsonEncode(result)), 200);
        }),
      ),
      storage: storage,
      translations: Translations(words),
    );
    await app.signIn({
      'access_token': 'a',
      'refresh_token': 'r',
      'principal_type': 'passenger',
      'user': {'email': 'dara@example.com', 'full_name': 'Sok Dara'},
    });
  });

  // The default answers; a test adds its own on top
  Object common(http.Request r) => switch (r.url.path.replaceFirst('/api/v1', '')) {
    '/auth/me' => {
      'principal_type': 'passenger',
      'user': {'email': 'dara@example.com', 'full_name': 'Sok Dara'},
    },
    '/bookings/retrieve' || '/bookings/b1' => booking,
    '/bookings' when r.method == 'POST' => {'id': 'b1', 'pnr': 'ABC123'},
    '/bookings' => {
      'items': [booking],
    },
    '/payment-intents/initiate' => {'id': 'p1', 'psp_mode': 'hosted_sandbox'},
    '/payment-intents/p1/sandbox-pay' => {'outcome': 'captured'},
    _ => r.url.path.contains('/bookings') ? booking : {'items': <Object>[]},
  };

  Future<void> show(WidgetTester tester, Widget page) async {
    tester.view
      ..physicalSize = const Size(390, 2600)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(AppScope(notifier: app, child: MaterialApp(theme: buildTheme(Brightness.light, AppLang.en), home: page)));
    await tester.pump(const Duration(milliseconds: 50));
  }

  Checkout checkout() => Checkout(
    legs: const [
      CartLeg(
        trip: TripChoice(
          tripId: 't',
          fromCallId: 'a',
          toCallId: 'b',
          date: '2026-12-21',
          serviceCode: 'EX1',
          origin: 'PNH',
          destination: 'SR',
        ),
        layoutRevision: 1,
        seats: [SeatPick(id: 's1', label: '1A', seatClass: 'STANDARD')],
      ),
    ],
    holds: [
      {'id': 'h1', 'expires_at': DateTime.now().add(const Duration(minutes: 9)).toUtc().toIso8601String()},
    ],
    amount: '12.50',
    currency: 'USD',
    contact: 'dara@example.com',
    contactVerified: true,
  );

  testWidgets('paying books the held seats and shows the booking code', (tester) async {
    answer = common;
    await app.saveCheckout(checkout());
    await show(tester, const PayScreen());
    await tester.tap(find.text(r'Pay $12.50'));
    await tester.pump(const Duration(milliseconds: 200));
    await tester.pump(const Duration(milliseconds: 200));

    expect(find.text('Booking Confirmed'), findsOneWidget);
    expect(find.text('PNR: ABC123'), findsOneWidget);
    expect(app.checkout, isNull);
    final made = bodyOf('/bookings');
    expect(made['channel'], 'mobile');
    expect(made['travelers'], [
      {'name_display': 'Sok Dara', 'category': 'ADULT'},
    ]);
  });

  testWidgets('paying again after a failure does not book twice', (tester) async {
    var refuse = true;
    answer = (r) => refuse && r.url.path.endsWith('/initiate')
        ? http.Response('{"error":{"code":"PSP","message":"Bank is busy"}}', 409)
        : common(r);
    await app.saveCheckout(checkout());
    await show(tester, const PayScreen());
    await tester.tap(find.text(r'Pay $12.50'));
    await tester.pump(const Duration(milliseconds: 200));
    expect(find.text('Bank is busy'), findsOneWidget);
    refuse = false;
    await tester.tap(find.text(r'Pay $12.50'));
    await tester.pump(const Duration(milliseconds: 200));
    await tester.pump(const Duration(milliseconds: 200));
    expect(find.text('Booking Confirmed'), findsOneWidget);
    expect(sent.where((r) => r.method == 'POST' && r.url.path == '/api/v1/bookings'), hasLength(1));
  });

  testWidgets('the result page waits for the bank, through a lost connection', (tester) async {
    var asked = 0;
    answer = (r) {
      if (!r.url.path.endsWith('/payment-intents/p1')) return common(r);
      asked++;
      if (asked == 2) throw http.ClientException('offline');
      return {'id': 'p1', 'booking_id': 'b1', 'status': asked < 4 ? 'pending' : 'captured'};
    };
    const payment = {'intent_id': 'p1', 'url': 'https://bank.example.com/pay'};
    await app.savePendingPayment(payment);
    await show(tester, const PaymentResultScreen(payment: payment));
    for (var i = 0; i < 2; i++) {
      await tester.pump(const Duration(seconds: 3));
      await tester.pump(const Duration(milliseconds: 50));
    }
    expect(find.text('Checking your payment'), findsOneWidget);
    expect(app.pendingPayment, isNotNull);
    await tester.pump(const Duration(seconds: 3));
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.text('Payment received'), findsOneWidget);
    expect(app.pendingPayment, isNull);
  });

  testWidgets('a saved ticket opens without internet', (tester) async {
    answer = (_) => throw http.ClientException('offline');
    app.saveLastBooking(booking);
    await show(tester, const BookingScreen(pnr: 'ABC123'));
    expect(find.text('No internet. This is the copy saved on your phone.'), findsOneWidget);
    await tester.tap(find.text('Show QR'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    expect(find.byType(QrImageView), findsOneWidget);
  });

  testWidgets('a round trip opens the seats of both buses', (tester) async {
    Map<String, dynamic> trip(String from, String to) => {
      'trip_id': from,
      'from_call_id': 'a',
      'to_call_id': 'b',
      'service_code': 'EX-$from',
      'pickup_local_date': '2099-01-01',
      'from_station_code': from,
      'to_station_code': to,
      'available_seats': 10,
      'starting_fare': '12.00',
    };
    answer = (r) => r.url.path.endsWith('/trips/search')
        ? {
            'items': [trip(r.url.queryParameters['origin']!, r.url.queryParameters['destination']!)],
          }
        : common(r);
    final request = SearchRequest(origin: 'PP', destination: 'SR', date: '2099-01-01', returnDate: '2099-01-02');
    await show(tester, SearchScreen(request: request));
    for (var i = 0; i < 2; i++) {
      await tester.tap(find.text('Choose This Bus').first);
      await tester.pump(const Duration(milliseconds: 300));
    }
    final bar = tester.getSize(find.ancestor(of: find.text('Choose Seats'), matching: find.byType(SafeArea)).first);
    expect(bar.height, lessThan(400), reason: 'the bar must leave room for the page');
    await tester.tap(find.text('Choose Seats'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    expect(find.byType(SeatsScreen), findsOneWidget);
  });

  test('the saved ticket outlives an ended sign-in, but not signing out', () async {
    answer = (_) => http.Response('{}', 401);
    app.saveLastBooking(booking);
    await app.refreshProfile();
    expect(app.signedIn, isFalse);
    expect(app.lastBooking, isNotNull);
    await app.signOut();
    expect(app.lastBooking, isNull);
  });

  testWidgets('bus cards, seats and tickets fit a small phone with large text', (tester) async {
    final bus = {
      'trip_id': 't',
      'from_call_id': 'a',
      'to_call_id': 'b',
      'service_code': 'EXPRESS-1221',
      'route_name': 'Phnom Penh → Battambang → Siem Reap Express',
      'pickup_local_date': '2099-01-01',
      'arrival_local_date': '2099-01-02',
      'boarding_local_time': '22:00',
      'revised_boarding_local_time': '23:30',
      'arrival_local_time': '05:30',
      'duration_minutes': 405,
      'from_station_code': 'PNHX',
      'to_station_code': 'SRPX',
      'from_boarding_address': 'Gate A, #88 Sisowath Quay, Daun Penh, Phnom Penh',
      'available_seats': 10,
      'total_seats': 40,
      'starting_fare': '112.00',
    };
    final cells = [
      for (var i = 1; i <= 5; i++)
        {
          'kind': i == 3 ? 'aisle' : 'seat',
          'row_no': 1,
          'col_no': i,
          'seat_id': 's$i',
          'seat_label': '10$i',
          'seat_class': 'SLEEPER',
          'state': i == 4 ? 'sold' : 'free',
          'selectable': i != 4,
          'fare': '112.00',
        },
    ];
    answer = (r) => r.url.path.endsWith('/trips/search')
        ? {
            'items': [bus],
          }
        : r.url.path.endsWith('/availability')
        ? {
            'seat_grid': cells,
            'seat_list': cells,
            'fares': {'SLEEPER': '112.00'},
          }
        : common(r);
    app.saveLastBooking(booking);
    final request = SearchRequest(origin: 'PP', destination: 'SR', date: '2099-01-01', returnDate: '2099-01-02');
    for (final lang in AppLang.values) {
      app.lang = lang;
      tester.platformDispatcher.textScaleFactorTestValue = 1.3;
      addTearDown(tester.platformDispatcher.clearAllTestValues);
      for (final page in [
        SearchScreen(key: ValueKey(lang), request: request),
        SeatsScreen(key: ValueKey(lang), trip: TripChoice.fromSearch(bus), travelers: 1),
        BookingScreen(key: ValueKey(lang), pnr: 'ABC123', booking: booking),
        TicketScreen(key: ValueKey(lang), pnr: 'ABC123'),
      ]) {
        await show(tester, page);
        tester.view.physicalSize = const Size(320, 640);
        await tester.pump(const Duration(milliseconds: 100));
        await tester.pump(const Duration(milliseconds: 100));
        expect(tester.takeException(), isNull, reason: '$lang ${page.runtimeType}');
        if (page is SearchScreen) expect(find.text('23:30'), findsWidgets);
        if (page is SeatsScreen) expect(find.byKey(const ValueKey('seat-101')), findsOneWidget);
      }
    }
  });

  testWidgets('a page sits in the middle of a wide screen', (tester) async {
    answer = common;
    await show(tester, BookingScreen(pnr: 'ABC123', booking: booking));
    tester.view.physicalSize = const Size(1200, 900);
    await tester.pump();
    final card = tester.getRect(find.byType(TicketCard).first);
    expect(card.center.dx, 600);
    expect(card.width, lessThan(641));
  });

  testWidgets('the first start asks for the language, then opens an account with a phone code', (tester) async {
    final storage = MemoryStorage();
    final fresh = AppState(
      api: ApiClient(
        serverUrl: 'http://test',
        storage: storage,
        client: MockClient((r) async {
          sent.add(r);
          final path = r.url.path.replaceFirst('/api/v1', '');
          final account = {'id': 'a1', 'row_version': 1, 'phone': '+85512345678', 'has_password': false};
          final result = switch (path) {
            '/auth/passenger/code' => {'challenge_id': 'c1', 'contact': '+85512345678'},
            '/auth/passenger/verify' => {
              'access_token': 'new',
              'refresh_token': 'r',
              'principal_type': 'passenger',
              'user': account,
            },
            '/accounts/a1' => {...account, 'full_name': 'Sok Nita'},
            '/auth/me' => {
              'principal_type': 'passenger',
              'user': {...account, 'full_name': 'Sok Nita'},
            },
            _ => {'items': <Object>[]},
          };
          return http.Response.bytes(utf8.encode(jsonEncode(result)), 200);
        }),
      ),
      storage: storage,
      translations: app.translations,
    );
    sent.clear();
    tester.view
      ..physicalSize = const Size(360, 1400)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(ObrsApp(state: fresh));
    await tester.pumpAndSettle();

    await tester.tap(find.text('ភាសាខ្មែរ'));
    await tester.pumpAndSettle();
    expect(fresh.lang, AppLang.km);
    await tester.tap(find.text('English'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), '012 345 678');
    await tester.tap(find.text('Send Code'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(bodyOf('/auth/passenger/code')['contact'], '+85512345678');
    await tester.enterText(find.byType(TextField), '123456');
    await tester.pump(const Duration(milliseconds: 300));
    expect(bodyOf('/auth/passenger/verify'), containsPair('code', '123456'));
    expect(fresh.signedIn, isFalse);
    // Skipping now would lose the account that was just opened
    expect(find.text('Skip for now'), findsNothing);

    await tester.enterText(find.byType(TextField), 'Sok Nita');
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    expect(find.byType(NavigationBar), findsOneWidget);
    expect(fresh.user?['full_name'], 'Sok Nita');
    expect(storage.read('obrs_welcomed'), isNotNull);
  });

  testWidgets('the welcome can be skipped and does not come back', (tester) async {
    answer = common;
    await app.signOut();
    tester.view
      ..physicalSize = const Size(360, 1400)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(ObrsApp(state: app));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Skip for now'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.byType(NavigationBar), findsOneWidget);
    final next = AppState(api: app.api, storage: app.storage, translations: app.translations);
    expect(next.welcomed, isTrue);
  });

  testWidgets('another server is checked first, and gets nothing of the old one', (tester) async {
    app.saveLastBooking(booking);
    answer = (r) => r.url.path == '/health/ready'
        ? (r.url.host == '10.0.0.5' ? {'status': 'ready', 'ticket_key_id': 'k'} : http.Response('no', 404))
        : common(r);
    tester.view
      ..physicalSize = const Size(390, 2600)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    app
      ..welcomed = true
      ..openTab(AppTab.account);
    await tester.pumpWidget(ObrsApp(state: app));
    await tester.pump(const Duration(milliseconds: 50));

    await tester.tap(find.text('Change server'));
    await tester.pumpAndSettle();
    final field = find.descendant(of: find.byType(AlertDialog), matching: find.byType(TextField));
    await tester.enterText(field, '10.0.0.4');
    await tester.tap(find.text('Connect'));
    await tester.pumpAndSettle();
    expect(find.textContaining('No booking server answers there'), findsOneWidget);
    expect(app.api.serverUrl, 'http://test');
    expect(app.signedIn, isTrue);

    await tester.enterText(field, '10.0.0.5');
    await tester.tap(find.text('Connect'));
    await tester.pumpAndSettle();
    expect(find.byType(AlertDialog), findsNothing);
    expect(find.text('http://10.0.0.5:8080'), findsOneWidget);
    expect(app.signedIn, isFalse);
    expect(app.lastBooking, isNull);
    final toNew = sent.where((r) => r.url.host == '10.0.0.5');
    expect(toNew.length, greaterThan(1));
    expect(toNew.where((r) => r.headers.containsKey('Authorization')), isEmpty);

    // The next start of the app uses it too
    final next = AppState(
      api: ApiClient(serverUrl: 'http://test', storage: app.storage),
      storage: app.storage,
      translations: app.translations,
    );
    expect(next.api.serverUrl, 'http://10.0.0.5:8080');
  });

  testWidgets('all five tabs open, in every language and on a small phone with large text', (tester) async {
    answer = common;
    app.saveLastBooking(booking);
    for (final lang in AppLang.values) {
      app.lang = lang;
      tester.view
        ..physicalSize = const Size(320, 640)
        ..devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 1.3;
      addTearDown(tester.view.reset);
      addTearDown(tester.platformDispatcher.clearAllTestValues);
      await tester.pumpWidget(ObrsApp(key: ValueKey(lang), state: app));
      for (final tab in AppTab.values) {
        app.openTab(tab);
        await tester.pump(const Duration(milliseconds: 50));
        await tester.pump(const Duration(milliseconds: 50));
        expect(tester.takeException(), isNull, reason: '$lang $tab');
      }
    }
  });
}
