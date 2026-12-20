import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';
import 'bank_page.dart';
import 'payment_result_screen.dart';

enum ChangeMode { exchange, cancel }

/// Moves one traveler to another bus or seat, or cancels their ticket.
class ChangeScreen extends StatefulWidget {
  const ChangeScreen({super.key, required this.booking, required this.mode, this.itemId});

  final Json booking;
  final ChangeMode mode;
  final String? itemId;

  @override
  State<ChangeScreen> createState() => _ChangeScreenState();
}

class _ChangeScreenState extends State<ChangeScreen> with AppAccess {
  late Json _booking = widget.booking;
  late ChangeMode _mode = widget.mode;
  late String _itemId = widget.itemId ?? '${changeableItems(_booking).firstOrNull?['id'] ?? ''}';
  final _otherReason = TextEditingController();
  final _messageTop = GlobalKey();

  // Cancel
  Json? _preview;
  bool _previewFailed = false;
  String _reason = 'CHANGE_OF_PLANS';

  // Change. Departures come with their free seats and the price difference for this traveler.
  List<Json>? _departures;
  String _tripId = '';
  String _seatId = '';

  /// A prepared change that still needs a payment. It belongs to one traveler, bus and seat.
  ({String id, Object? delta})? _toPay;

  bool _busy = false;
  ({Tone tone, String text})? _message;

  String get _currency => '${_booking['currency'] ?? 'USD'}';

  @override
  void initState() {
    super.initState();
    _loadChoices();
  }

  @override
  void dispose() {
    _otherReason.dispose();
    super.dispose();
  }

  void _say(Tone tone, String text) {
    if (!mounted) return;
    setState(() => _message = (tone: tone, text: text));
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _messageTop.currentContext;
      if (target != null) Scrollable.ensureVisible(target, duration: const Duration(milliseconds: 250));
    });
  }

  /// The refund for this traveler, or the buses they can move to.
  Future<void> _loadChoices() async {
    final item = _itemId;
    final mode = _mode;
    setState(() {
      _preview = null;
      _previewFailed = false;
      _departures = null;
      _tripId = _seatId = '';
      _toPay = null;
    });
    if (item.isEmpty) return;
    bool current() => mounted && item == _itemId && mode == _mode;
    try {
      if (mode == ChangeMode.cancel) {
        final preview = await api.get('/cancellations/$item/preview');
        if (current()) setState(() => _preview = preview);
      } else {
        final res = await api.get('/booking-items/$item/departures');
        if (current()) setState(() => _departures = jsonList(res['items']));
      }
    } on ApiException catch (e) {
      if (!current()) return;
      if (mode == ChangeMode.cancel) return setState(() => _previewFailed = true);
      setState(() => _departures = const []);
      _say(Tone.danger, explain(e, 'The other buses could not be loaded.'));
    }
  }

  /// The old choice no longer exists once its traveler has moved or cancelled.
  Future<void> _refresh() async {
    try {
      final booking = await app.retrieveBooking('${_booking['pnr']}');
      app.bookingsChanged();
      if (!mounted) return;
      _booking = booking;
      _itemId = '${changeableItems(booking).firstOrNull?['id'] ?? ''}';
      await _loadChoices();
    } on ApiException {
      // The change itself worked; the booking page loads again on its own
      if (mounted) Navigator.pop(context);
    }
  }

  Future<void> _run(Future<void> Function() work, String fallback) async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      await work();
    } catch (e) {
      _say(Tone.danger, explain(e, fallback));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _cancel() => _run(() async {
    final reason = _reason == 'OTHER' ? _otherReason.text.trim() : _reason;
    final res = await api.post(
      '/cancellations/$_itemId/cancel',
      {'reason': reason},
      true,
      'app-cancel-$_itemId',
    );
    final back = toNumber(res['refundable_amount']);
    _say(
      Tone.success,
      back > 0
          ? '${tr('Ticket cancelled. We will check and send your refund')}: ${formatMoney(back, _currency)}. '
                '${tr('You can follow it in My Trips.')}'
          : tr('Ticket cancelled. There is no refund for this ticket.'),
    );
    await _refresh();
  }, 'The ticket could not be cancelled.');

  Future<void> _change(Json departure, Json seat) => _run(() async {
    final quote = await api.post('/quotes/price', {
      'trip_id': departure['trip_id'],
      'from_call_id': departure['from_call_id'],
      'to_call_id': departure['to_call_id'],
      'traveler_count': 1,
      'seat_class': seat['seat_class'],
      'currency': _currency,
    });
    final hold = await api.post(
      '/holds/acquire',
      {
        'trip_id': departure['trip_id'],
        'quote_id': quote['id'],
        'selections': [
          {
            'seat_id': seat['seat_id'],
            'from_call_id': departure['from_call_id'],
            'to_call_id': departure['to_call_id'],
          },
        ],
      },
      true,
      'app-exch-hold-${quote['id']}',
    );
    final exchange = await api.post('/exchanges', {
      'old_item_id': _itemId,
      'new_hold_id': hold['id'],
      'operation_key': 'app-exch-${hold['id']}',
    });
    final terms = await api.get('/exchanges/${exchange['id']}/preview');
    if (terms['additional_payment_required'] == true) {
      // Show the difference and let the passenger agree before anything is charged
      if (mounted) setState(() => _toPay = (id: '${exchange['id']}', delta: terms['fare_delta']));
      return;
    }
    await _commit('${exchange['id']}');
  }, 'The change did not work. Your ticket is still valid.');

  Future<void> _commit(String exchangeId) async {
    await api.post('/exchanges/$exchangeId/exchange', const {}, true, 'exch-commit-$exchangeId');
    _say(Tone.success, tr('Your ticket was changed. The new one is in My Trips.'));
    await _refresh();
  }

  Future<void> _payDifference() => _run(() async {
    final exchangeId = _toPay!.id;
    final key = 'pi-exch-$exchangeId';
    final intent = await api.post(
      '/payment-intents/initiate',
      {'exchange_id': exchangeId, 'operation_key': key},
      true,
      key,
    );
    final bankUrl = intent['hosted_checkout_url'];
    if (intent['psp_mode'] != 'hosted_sandbox' && bankUrl is String && bankUrl.isNotEmpty) {
      final payment = {'intent_id': '${intent['id']}', 'url': bankUrl};
      await app.savePendingPayment(payment);
      if (!mounted) return;
      await openBankPage(context, payment);
      if (!mounted) return;
      await Navigator.pushReplacement(context, PaymentResultScreen.route(payment));
      return;
    }
    final payment = await api.post('/payment-intents/${intent['id']}/sandbox-pay');
    if (payment['outcome'] == 'late_capture_reconciliation') {
      if (mounted) setState(() => _toPay = null);
      _say(
        Tone.danger,
        tr('Seat hold expired before payment completed. Your payment has been queued for priority refund or rebooking.'),
      );
      return;
    }
    await _commit(exchangeId);
  }, 'The change did not work. Your ticket is still valid.');

  /// What moving to this seat does to the price.
  String _delta(Object? delta) => toNumber(delta) > 0 ? '+${formatMoney(delta, _currency)}' : tr('No extra cost');

  @override
  Widget build(BuildContext context) {
    final items = changeableItems(_booking);
    return PageFrame(
      title: tr('Change or Cancel a Ticket'),
      children: [
        SizedBox(key: _messageTop),
        if (_message != null) Notice(_message!.text, tone: _message!.tone),
        if (items.isEmpty)
          Section(
            child: EmptyState(
              tr('This booking has no active tickets.'),
              icon: Icons.confirmation_number_outlined,
              action: AppButton(
                label: tr('Back to Booking'),
                small: true,
                kind: ButtonKind.outline,
                onPressed: () => Navigator.pop(context),
              ),
            ),
          )
        else ...[
          Section(
            title: tr('1. Choose the Traveler'),
            description: tr('The other travelers in this booking keep their tickets'),
            child: Column(
              children: [
                SelectField(
                  label: tr('Traveler'),
                  value: _itemId,
                  enabled: !_busy,
                  choices: [
                    for (final i in items)
                      (
                        value: '${i['id']}',
                        label: [
                          (i['traveler'] as Json?)?['name_display'] ?? tr('Traveler'),
                          i['service_code'],
                          friendlyDate(context, '${i['service_date'] ?? ''}'),
                        ].nonNulls.join(' · '),
                      ),
                  ],
                  onChanged: (v) {
                    _itemId = v;
                    _loadChoices();
                  },
                ),
                const SizedBox(height: 12),
                Segmented(
                  value: _mode,
                  options: [
                    (ChangeMode.exchange, tr('Change Bus or Seat')),
                    (ChangeMode.cancel, tr('Cancel Ticket')),
                  ],
                  onChanged: (v) {
                    if (v == _mode || _busy) return;
                    _mode = v;
                    _loadChoices();
                  },
                ),
              ],
            ),
          ),
          if (_mode == ChangeMode.cancel) _cancelSection() else _exchangeSection(),
        ],
      ],
    );
  }

  Widget _cancelSection() {
    final preview = _preview;
    final currency = '${preview?['currency'] ?? _currency}';
    final reasonGiven = _reason != 'OTHER' || _otherReason.text.trim().isNotEmpty;
    return Section(
      title: tr('2. Your Refund'),
      description: tr('Check the amount before you cancel'),
      child: _previewFailed
          ? Notice(
              tr('The price could not be calculated. Try again.'),
              child: AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _loadChoices),
            )
          : preview == null
          ? const LoadingCards(count: 1)
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                InfoRow(tr('Traveler'), '${preview['traveler_name'] ?? ''}'),
                InfoRow(tr('Ticket Price'), formatMoney(preview['item_fare'], currency)),
                InfoRow(tr('Cancellation Fee'), '-${formatMoney(preview['penalty'], currency)}', tone: Tone.danger),
                InfoRow(tr('Booking fee (not refunded)'), formatMoney(preview['retained_fee'], currency)),
                const Divider(height: 20),
                InfoRow(
                  tr('You Get Back'),
                  formatMoney(preview['refundable_amount'], currency),
                  strong: true,
                  tone: Tone.success,
                ),
                const SizedBox(height: 14),
                SelectField(
                  label: tr('Cancellation Reason'),
                  value: _reason,
                  enabled: !_busy,
                  choices: [
                    (value: 'CHANGE_OF_PLANS', label: tr('Change of plans')),
                    (value: 'ILLNESS', label: tr('Illness')),
                    (value: 'BOOKED_BY_MISTAKE', label: tr('Booked by mistake')),
                    (value: 'SCHEDULE_CONFLICT', label: tr('Schedule conflict')),
                    (value: 'OTHER', label: tr('Other')),
                  ],
                  onChanged: (v) => setState(() => _reason = v),
                ),
                if (_reason == 'OTHER') ...[
                  const SizedBox(height: 12),
                  AppField(
                    label: tr('Write the reason'),
                    controller: _otherReason,
                    onChanged: (_) => setState(() {}),
                  ),
                ],
                const SizedBox(height: 16),
                if (preview['eligible'] != true) ...[
                  Notice(tr('This ticket can no longer be cancelled here. Contact us for help.')),
                  const SizedBox(height: 10),
                ],
                AppButton(
                  label: _busy ? tr('Cancelling...') : tr('Cancel This Ticket'),
                  icon: Icons.cancel_outlined,
                  kind: ButtonKind.danger,
                  wide: true,
                  busy: _busy,
                  onPressed: preview['eligible'] == true && reasonGiven ? _cancel : null,
                ),
              ],
            ),
    );
  }

  Widget _exchangeSection() {
    final text = Theme.of(context).textTheme;
    final departures = _departures;
    final target = departures?.where((d) => d['trip_id'] == _tripId).firstOrNull;
    final seat = jsonList(target?['seats']).where((s) => s['seat_id'] == _seatId).firstOrNull;
    return Section(
      title: tr('2. Choose the New Bus'),
      description: tr('Your ticket stays valid until the new seat is confirmed'),
      child: departures == null
          ? const LoadingCards(height: 72)
          : departures.isEmpty
          ? EmptyState(tr('No other bus on this route has free seats.'), icon: Icons.directions_bus_outlined)
          : Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final d in departures)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: ChoiceCard(
                      selected: d['trip_id'] == _tripId,
                      onTap: jsonList(d['seats']).isEmpty || _busy
                          ? null
                          : () => setState(() {
                              _tripId = '${d['trip_id']}';
                              _seatId = '';
                              _toPay = null;
                            }),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '${friendlyDate(context, '${d['departure_date']}')} · ${d['departure_time']} → ${d['arrival_time']}',
                                  style: text.titleSmall,
                                ),
                                Text(
                                  [
                                    d['service_code'],
                                    '${app.place(d['from_station'], d['from_station_km'])} → '
                                        '${app.place(d['to_station'], d['to_station_km'])}',
                                    if (d['is_current'] == true) tr('your current bus'),
                                  ].join(' · '),
                                  style: text.bodySmall,
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 8),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Text(
                                jsonList(d['seats']).isEmpty
                                    ? tr('Full')
                                    : _delta(
                                        jsonList(
                                          d['seats'],
                                        ).map((s) => toNumber(s['fare_delta'])).reduce((a, b) => a < b ? a : b),
                                      ),
                                style: text.labelMedium,
                              ),
                              Text('${jsonList(d['seats']).length} ${tr('free seats')}', style: text.labelSmall),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                if (target != null) ...[
                  const SizedBox(height: 6),
                  SelectField(
                    label: tr('New Seat'),
                    value: _seatId,
                    enabled: !_busy,
                    choices: [
                      for (final s in jsonList(target['seats']))
                        (
                          value: '${s['seat_id']}',
                          label:
                              '${s['seat_label']} · ${tr(seatClassName('${s['seat_class']}'))} · '
                              '${_delta(s['fare_delta'])}',
                        ),
                    ],
                    onChanged: (v) => setState(() {
                      _seatId = v;
                      _toPay = null;
                    }),
                  ),
                ],
                if (_toPay != null) ...[
                  const SizedBox(height: 14),
                  Notice(
                    tr(
                      'You can also pay this in cash at a station counter. Show your booking code there before the seat hold ends.',
                    ),
                    title: '${tr('Price Difference to Pay')}: ${formatMoney(_toPay!.delta, _currency)}',
                    tone: Tone.warning,
                    icon: Icons.payments_outlined,
                  ),
                ],
                const SizedBox(height: 14),
                AppButton(
                  label: _busy
                      ? tr('Please wait...')
                      : _toPay != null
                      ? tr('Pay & Change My Ticket')
                      : tr('Change My Ticket'),
                  icon: Icons.swap_horiz,
                  wide: true,
                  busy: _busy,
                  onPressed: _toPay != null
                      ? _payDifference
                      : target != null && seat != null
                      ? () => _change(target, seat)
                      : null,
                ),
              ],
            ),
    );
  }
}
