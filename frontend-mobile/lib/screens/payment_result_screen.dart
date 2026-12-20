import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/theme.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';
import 'bank_page.dart';
import 'booking_screen.dart';
import 'pay_screen.dart';
import 'ticket_screen.dart';

enum PaymentOutcome { waiting, slow, paid, exchanged, failed, review, unknown }

final _texts = {
  PaymentOutcome.waiting: (tx('Checking your payment'), tx('Please wait. This takes a few seconds.')),
  PaymentOutcome.slow: (
    tx('The bank has not answered yet'),
    tx('Do not pay again. Your tickets will appear in My Trips as soon as the bank confirms the payment.'),
  ),
  PaymentOutcome.paid: (tx('Payment received'), tx('Your booking is confirmed and your tickets are ready.')),
  PaymentOutcome.exchanged: (
    tx('Your ticket was changed'),
    tx('Your new ticket is ready. The old one no longer works.'),
  ),
  PaymentOutcome.failed: (tx('The payment did not go through'), tx('You can try again while your seats are held.')),
  PaymentOutcome.review: (
    tx('Your payment needs a check'),
    tx('We received your money, but the booking could not be completed. Our staff will refund you or rebook you.'),
  ),
  PaymentOutcome.unknown: (tx('We could not find this payment'), tx('Open My Trips to see your booking.')),
};

/// Waits for the server to hear from the bank. Nothing on the phone decides whether a payment worked.
class PaymentResultScreen extends StatefulWidget {
  const PaymentResultScreen({super.key, required this.payment, this.pollEvery = const Duration(seconds: 3)});

  /// `intent_id` and `url`, as kept in [AppState.pendingPayment].
  final Json payment;
  final Duration pollEvery;

  static Route<void> route(Json payment) =>
      MaterialPageRoute<void>(builder: (_) => PaymentResultScreen(payment: payment));

  @override
  State<PaymentResultScreen> createState() => _PaymentResultScreenState();
}

class _PaymentResultScreenState extends State<PaymentResultScreen> with AppAccess {
  static const _giveUpAfter = 40; // two minutes; the bank may still confirm later

  PaymentOutcome _outcome = PaymentOutcome.waiting;
  String _pnr = '';
  bool _forExchange = false;
  int _tries = 0;
  Timer? _timer;

  String get _intentId => '${widget.payment['intent_id']}';

  @override
  void initState() {
    super.initState();
    _poll();
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _poll() async {
    var next = PaymentOutcome.waiting;
    try {
      next = await _check();
    } on ApiException catch (e) {
      // A lost connection is worth another try; a refusal is not
      if (!e.unreachable) next = e.status == 409 ? PaymentOutcome.review : PaymentOutcome.unknown;
    }
    if (!mounted) return;
    _tries++;
    if (next == PaymentOutcome.waiting) {
      if (_tries >= _giveUpAfter) {
        next = PaymentOutcome.slow;
      } else {
        _timer = Timer(widget.pollEvery, _poll);
      }
    } else {
      await app.savePendingPayment(null);
      if (next == PaymentOutcome.paid) await app.saveCheckout(null);
      if (!mounted) return;
      app.bookingsChanged();
    }
    setState(() => _outcome = next);
  }

  Future<PaymentOutcome> _check() async {
    final intent = await api.get('/payment-intents/$_intentId');
    _forExchange = intent['exchange_id'] != null;
    Json? booking;
    try {
      booking = await api.get('/bookings/${intent['booking_id']}');
      _pnr = '${booking['pnr'] ?? ''}';
    } on ApiException {
      booking = null;
    }
    switch (intent['status']) {
      case 'failed' || 'expired' || 'cancelled':
        return PaymentOutcome.failed;
      case 'reconciliation':
        return PaymentOutcome.review;
      case 'captured':
        break;
      default:
        return PaymentOutcome.waiting;
    }
    if (_forExchange) {
      final id = intent['exchange_id'];
      await api.post('/exchanges/$id/exchange', const {}, true, 'exch-commit-$id');
      if (_pnr.isNotEmpty) await app.retrieveBooking(_pnr);
      return PaymentOutcome.exchanged;
    }
    if (booking == null || booking['status'] == 'pending') return PaymentOutcome.waiting;
    if (booking['status'] == 'expired') return PaymentOutcome.review;
    await app.retrieveBooking(_pnr);
    return PaymentOutcome.paid;
  }

  Future<void> _backToBank() async {
    _timer?.cancel();
    await openBankPage(context, widget.payment);
    if (!mounted) return;
    setState(() {
      _tries = 0;
      _outcome = PaymentOutcome.waiting;
    });
    await _poll();
  }

  Future<void> _retry() async {
    final checkout = app.checkout;
    if (checkout == null || _forExchange) return _open(BookingScreen(pnr: _pnr));
    checkout.attempt++;
    await app.saveCheckout(checkout);
    if (!mounted) return;
    unawaited(Navigator.pushReplacement(context, MaterialPageRoute<void>(builder: (_) => const PayScreen())));
  }

  void _open(Widget page) {
    app.openTab(AppTab.trips);
    Navigator.pushAndRemoveUntil(context, MaterialPageRoute<void>(builder: (_) => page), (r) => r.isFirst);
  }

  void _myTrips() {
    app.openTab(AppTab.trips);
    Navigator.popUntil(context, (r) => r.isFirst);
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final p = context.colors;
    final good = _outcome == PaymentOutcome.paid || _outcome == PaymentOutcome.exchanged;
    final open = _outcome == PaymentOutcome.waiting || _outcome == PaymentOutcome.slow;
    final (title, message) = _texts[_outcome]!;
    return PageFrame(
      title: tr('Payment'),
      children: [
        Section(
          child: Semantics(
            liveRegion: true,
            child: SizedBox(
              width: double.infinity,
              child: Column(
                children: [
                  const SizedBox(height: 12),
                  if (_outcome == PaymentOutcome.waiting)
                    const SizedBox.square(
                      dimension: 64,
                      child: CircularProgressIndicator(strokeWidth: 5, strokeCap: StrokeCap.round),
                    )
                  else
                    IconTile(
                      good
                          ? Icons.check_rounded
                          : open
                          ? Icons.schedule_rounded
                          : Icons.priority_high_rounded,
                      tone: good
                          ? Tone.success
                          : _outcome == PaymentOutcome.failed
                          ? Tone.danger
                          : Tone.warning,
                      size: 84,
                      round: true,
                    ),
                  const SizedBox(height: 14),
                  Text(tr(title), textAlign: TextAlign.center, style: text.titleLarge),
                  const SizedBox(height: 4),
                  Text(tr(message), textAlign: TextAlign.center, style: text.bodySmall),
                  if (_pnr.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Text('PNR: $_pnr', style: text.titleMedium!.copyWith(color: p.primary)),
                  ],
                  const SizedBox(height: 12),
                ],
              ),
            ),
          ),
        ),
        if (_outcome == PaymentOutcome.failed)
          AppButton(label: tr('Try Again'), icon: Icons.refresh, wide: true, onPressed: _retry),
        if (good)
          AppButton(
            label: tr('Show My Tickets'),
            icon: Icons.qr_code_2,
            wide: true,
            onPressed: () => _open(TicketScreen(pnr: _pnr)),
          ),
        if (open)
          AppButton(
            label: tr('Back to the Bank Page'),
            icon: Icons.account_balance_outlined,
            kind: ButtonKind.outline,
            wide: true,
            onPressed: _backToBank,
          ),
        if (_outcome != PaymentOutcome.waiting)
          AppButton(
            label: tr('Open My Booking'),
            icon: Icons.confirmation_number_outlined,
            kind: ButtonKind.outline,
            wide: true,
            onPressed: _pnr.isEmpty ? _myTrips : () => _open(BookingScreen(pnr: _pnr)),
          ),
      ],
    );
  }
}
