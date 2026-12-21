import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:obrs_mobile/core/config.dart';
import 'package:obrs_mobile/core/dial_codes.dart';
import 'package:obrs_mobile/core/format.dart';
import 'package:obrs_mobile/models/booking_flow.dart';
import 'package:obrs_mobile/screens/bank_page.dart';

CartLeg leg(String trip, List<String> seats) => CartLeg(
  trip: TripChoice(
    tripId: trip,
    fromCallId: 'a',
    toCallId: 'b',
    date: '2026-12-21',
    serviceCode: 'EX1',
    origin: 'PNH',
    destination: 'SR',
  ),
  layoutRevision: 3,
  seats: [for (final s in seats) SeatPick(id: 'id-$s', label: s, seatClass: 'VIP')],
);

void main() {
  test('writes phone numbers with their country code', () {
    for (final typed in ['12 345 678', '012-345-678', '+855 12 345 678']) {
      expect(fullPhone('855', typed), '+85512345678', reason: typed);
    }
    expect(fullPhone('855', '+33 6 12 34 56 78'), '+33612345678');
    for (final wrong in ['', '12', 'abc']) {
      expect(fullPhone('855', wrong), isNull, reason: wrong);
    }
  });

  test('reads the server address a tester types', () {
    expect(AppConfig.parseServer(' 192.168.1.10 '), 'http://192.168.1.10:8080');
    expect(AppConfig.parseServer('192.168.1.10:9000'), 'http://192.168.1.10:9000');
    expect(AppConfig.parseServer('http://192.168.1.10:8080/login'), 'http://192.168.1.10:8080');
    expect(AppConfig.parseServer('booking.example.com'), 'https://booking.example.com');
    expect(AppConfig.parseServer('https://booking.example.com/'), 'https://booking.example.com');
    for (final wrong in ['', 'two words', 'ftp://example.com', 'http://']) {
      expect(AppConfig.parseServer(wrong), isNull, reason: wrong);
    }
  });

  test('money', () {
    expect(formatMoney('12.5'), r'$12.50');
    expect(formatMoney(50000, 'KHR'), contains('50,000'));
  });

  test('a checkout survives the app being closed', () {
    final before = Checkout(
      legs: [
        leg('t1', ['1A', '1B']),
        leg('t2', ['2A', '2B']),
      ],
      holds: [
        {'id': 'h1', 'expires_at': '2026-12-20T10:10:00Z'},
        {'id': 'h2', 'expires_at': '2026-12-20T10:08:00Z'},
      ],
      amount: '48.00',
      currency: 'USD',
      contact: 'a@example.com',
      contactVerified: true,
      booking: {'id': 'b1', 'pnr': 'ABC123'},
      attempt: 2,
    )..travelers.first.name = 'Sok Dara';
    final after = Checkout.fromJson(jsonDecode(jsonEncode(before.toJson())) as Map<String, dynamic>);
    expect(after.toJson(), before.toJson());
    expect(after.seatLabels(1), '1B / 2B');
    expect(after.heldUntil, DateTime.utc(2026, 12, 20, 10, 8), reason: 'the earlier hold decides');
    expect(after.sameHolds(before.holds), isTrue);
    expect(after.sameHolds([before.holds.first]), isFalse);
  });

  test('a used ticket can only be changed when its bus was cancelled', () {
    List<Object?> ids(String tripStatus) => changeableItems({
      'items': [
        {'id': 'used', 'item_state': 'active', 'trip_status': tripStatus},
        {'id': 'open', 'item_state': 'active', 'trip_status': 'scheduled'},
        {'id': 'gone', 'item_state': 'cancelled', 'trip_status': 'scheduled'},
      ].cast<Map<String, dynamic>>(),
      'tickets': [
        <String, dynamic>{'item_id': 'used', 'status': 'boarded'},
      ],
    }).map((i) => i['id']).toList();
    expect(ids('departed'), ['open']);
    expect(ids('cancelled'), ['used', 'open']);
  });

  test('only our own result page closes the bank page', () {
    bool back(String url) => isBankReturn(Uri.parse(url), 'i1');
    expect(back('https://booking.example.com/checkout/return?intent_id=i1'), isTrue);
    expect(back('https://booking.example.com/km/checkout/return?intent_id=i1'), isTrue);
    expect(back('https://booking.example.com/checkout/return?intent_id=other'), isFalse);
    expect(back('https://bank.example.com/pay?intent_id=i1'), isFalse);
  });
}
