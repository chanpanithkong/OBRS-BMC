import '../core/api_client.dart';
import '../core/format.dart';

List<Json> jsonList(Object? value) => value is List ? value.whereType<Json>().toList() : const [];

/// What to look for on the search page. Each tap makes a new one, so the same search runs again.
class SearchRequest {
  SearchRequest({
    required this.origin,
    required this.destination,
    required this.date,
    this.returnDate = '',
    this.travelers = 1,
    this.promoCode = '',
  });

  final String origin;
  final String destination;
  final String date;
  final String returnDate;
  final int travelers;
  final String promoCode;
}

/// One bus between two stops: what the seat screen needs to open.
class TripChoice {
  const TripChoice({
    required this.tripId,
    required this.fromCallId,
    required this.toCallId,
    required this.date,
    required this.serviceCode,
    required this.origin,
    required this.destination,
  });

  factory TripChoice.fromSearch(Json trip) => TripChoice(
    tripId: '${trip['trip_id']}',
    fromCallId: '${trip['from_call_id']}',
    toCallId: '${trip['to_call_id']}',
    date: '${trip['pickup_local_date'] ?? ''}',
    serviceCode: '${trip['service_code'] ?? ''}',
    origin: '${trip['from_station_code'] ?? ''}',
    destination: '${trip['to_station_code'] ?? ''}',
  );

  /// Null when the offer names a route but no certain bus.
  static TripChoice? fromDeal(Json deal) {
    if (deal['trip_id'] == null || deal['from_call_id'] == null || deal['to_call_id'] == null) return null;
    return TripChoice(
      tripId: '${deal['trip_id']}',
      fromCallId: '${deal['from_call_id']}',
      toCallId: '${deal['to_call_id']}',
      date: '${deal['pickup_date'] ?? ''}',
      serviceCode: '${deal['service_code'] ?? ''}',
      origin: '${deal['origin_code'] ?? ''}',
      destination: '${deal['dest_code'] ?? ''}',
    );
  }

  factory TripChoice.fromJson(Json json) => TripChoice(
    tripId: json['trip_id'] as String,
    fromCallId: json['from_call_id'] as String,
    toCallId: json['to_call_id'] as String,
    date: json['date'] as String,
    serviceCode: json['service_code'] as String,
    origin: json['origin'] as String,
    destination: json['destination'] as String,
  );

  final String tripId;
  final String fromCallId;
  final String toCallId;
  final String date;
  final String serviceCode;
  final String origin;
  final String destination;

  Json toJson() => {
    'trip_id': tripId,
    'from_call_id': fromCallId,
    'to_call_id': toCallId,
    'date': date,
    'service_code': serviceCode,
    'origin': origin,
    'destination': destination,
  };
}

class SeatPick {
  const SeatPick({required this.id, required this.label, required this.seatClass});

  factory SeatPick.fromJson(Json json) => SeatPick(
    id: '${json['seat_id']}',
    label: '${json['seat_label']}',
    seatClass: '${json['seat_class'] ?? 'STANDARD'}',
  );

  final String id;
  final String label;
  final String seatClass;

  Json toJson() => {'seat_id': id, 'seat_label': label, 'seat_class': seatClass};
}

/// One direction of the journey with the chosen seats.
class CartLeg {
  const CartLeg({required this.trip, required this.layoutRevision, required this.seats});

  factory CartLeg.fromJson(Json json) => CartLeg(
    trip: TripChoice.fromJson(json['trip'] as Json),
    layoutRevision: json['layout_revision'] as int,
    seats: jsonList(json['seats']).map(SeatPick.fromJson).toList(),
  );

  final TripChoice trip;
  final int layoutRevision;
  final List<SeatPick> seats;

  Json toJson() => {
    'trip': trip.toJson(),
    'layout_revision': layoutRevision,
    'seats': [for (final s in seats) s.toJson()],
  };

  Json quoteBody(String promo) => {
    'trip_id': trip.tripId,
    'from_call_id': trip.fromCallId,
    'to_call_id': trip.toCallId,
    'traveler_count': seats.length,
    'seat_classes': [for (final s in seats) s.seatClass],
    'currency': 'USD',
    if (promo.isNotEmpty) 'promo_code': promo,
  };

  Json holdBody(String quoteId) => {
    'trip_id': trip.tripId,
    'quote_id': quoteId,
    'layout_revision': layoutRevision,
    'selections': [
      for (final (i, s) in seats.indexed)
        {
          'seat_id': s.id,
          'from_call_id': trip.fromCallId,
          'to_call_id': trip.toCallId,
          'traveler_ref': 'T${i + 1}',
        },
    ],
  };
}

/// What the passenger has chosen: one leg, or two in a round trip.
class Cart {
  const Cart({required this.legs, this.promoCode = ''});

  final List<CartLeg> legs;
  final String promoCode;
}

class TravelerInput {
  TravelerInput({this.name = '', this.category = 'ADULT'});

  String name;
  String category;

  Json toJson() => {'name_display': name.trim(), 'category': category};
}

/// A purchase between "seats held" and "paid". It is kept on the phone, because the system
/// may close this app while the passenger pays in the bank's app.
class Checkout {
  Checkout({
    required this.legs,
    required this.holds,
    required this.amount,
    required this.currency,
    this.contact = '',
    this.channel = 'email',
    this.contactVerified = false,
    this.booking,
    List<TravelerInput>? travelers,
    this.attempt = 0,
  }) : travelers = travelers ?? [for (final _ in legs.first.seats) TravelerInput()];

  factory Checkout.fromJson(Json json) => Checkout(
    legs: jsonList(json['legs']).map(CartLeg.fromJson).toList(),
    holds: jsonList(json['holds']),
    amount: json['amount'] as String,
    currency: json['currency'] as String,
    contact: json['contact'] as String,
    channel: json['channel'] as String,
    contactVerified: json['contact_verified'] as bool,
    booking: json['booking'] as Json?,
    travelers: [
      for (final t in jsonList(json['travelers']))
        TravelerInput(name: t['name_display'] as String, category: t['category'] as String),
    ],
    attempt: json['attempt'] as int,
  );

  final List<CartLeg> legs;

  /// `id` and `expires_at` of each hold, in the order of [legs].
  final List<Json> holds;
  final String amount;
  final String currency;
  String contact;
  String channel;
  bool contactVerified;

  /// `id` and `pnr`, once the booking exists. Paying again uses the same booking.
  Json? booking;
  final List<TravelerInput> travelers;
  int attempt;

  /// With a return trip the earlier of the two holds decides.
  DateTime get heldUntil => holds
      .map((h) => DateTime.parse('${h['expires_at']}'))
      .reduce((a, b) => a.isBefore(b) ? a : b);

  bool sameHolds(List<Json> others) =>
      others.length == holds.length && others.indexed.every((e) => e.$2['id'] == holds[e.$1]['id']);

  String seatLabels(int traveler) => legs.map((l) => l.seats[traveler].label).join(' / ');

  Json toJson() => {
    'legs': [for (final l in legs) l.toJson()],
    'holds': holds,
    'amount': amount,
    'currency': currency,
    'contact': contact,
    'channel': channel,
    'contact_verified': contactVerified,
    'booking': booking,
    'travelers': [for (final t in travelers) t.toJson()],
    'attempt': attempt,
  };
}

/// After a change the old ticket stays on record for staff, but it no longer boards,
/// so passengers do not see it.
List<Json> currentTickets(Json? booking) =>
    jsonList(booking?['tickets']).where((t) => t['status'] != 'superseded').toList();

/// Tickets that can still be changed or cancelled. One already used to board cannot,
/// unless that bus was cancelled.
List<Json> changeableItems(Json? booking) {
  final boarded = {
    for (final t in jsonList(booking?['tickets']))
      if (t['status'] == 'boarded') t['item_id'],
  };
  return jsonList(booking?['items'])
      .where((i) => i['item_state'] == 'active' && (i['trip_status'] == 'cancelled' || !boarded.contains(i['id'])))
      .toList();
}

Json snapshotOf(Json? ticket) => ticket?['snapshot'] is Json ? ticket!['snapshot'] as Json : const {};

/// Sum of one amount over the prices of both directions.
double sumOfFares(List<Json> quotes, String field) => quotes.fold(
  0,
  (sum, q) => sum + toNumber((q['fare_breakdown'] as Json? ?? const {})[field]),
);
