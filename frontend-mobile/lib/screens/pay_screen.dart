import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/contact_code.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';
import 'bank_page.dart';
import 'booking_screen.dart';
import 'payment_result_screen.dart';
import 'ticket_screen.dart';

/// Who travels, and the payment. Works on [AppState.checkout].
class PayScreen extends StatefulWidget {
  const PayScreen({super.key});

  @override
  State<PayScreen> createState() => _PayScreenState();
}

class _PayScreenState extends State<PayScreen> with AppAccess {
  late final Checkout _checkout = app.checkout!;
  late final List<TextEditingController> _names;
  late final _secondsLeft = ValueNotifier(_countSeconds());
  Timer? _timer;
  String _tender = 'HOSTED_CARD';
  bool _paying = false;
  String _problem = '';
  Json? _khqr;
  Json? _paidBooking;

  @override
  void initState() {
    super.initState();
    if (app.isPassenger) {
      final me = app.user;
      if (_checkout.travelers.first.name.isEmpty) _checkout.travelers.first.name = '${me?['full_name'] ?? ''}';
      if (_checkout.contact.isEmpty && me != null) {
        final byEmail = me['email'] != null;
        // Proved when the account was opened or signed in to with a code; the server checks it again
        final proof = byEmail ? me['verified_at'] : me['phone_verified_at'];
        _checkout
          ..contact = '${me['email'] ?? me['phone'] ?? ''}'
          ..channel = byEmail ? 'email' : 'sms'
          ..contactVerified = proof != null;
      }
    }
    _names = [for (final t in _checkout.travelers) TextEditingController(text: t.name)];
    _timer = Timer.periodic(const Duration(seconds: 1), (_) => _secondsLeft.value = _countSeconds());
  }

  @override
  void dispose() {
    _timer?.cancel();
    _secondsLeft.dispose();
    for (final c in _names) {
      c.dispose();
    }
    super.dispose();
  }

  int _countSeconds() => _checkout.heldUntil.difference(DateTime.now()).inSeconds.clamp(0, 1 << 30);

  Future<void> _pay() async {
    for (final (i, c) in _names.indexed) {
      _checkout.travelers[i].name = c.text.trim();
    }
    if (_checkout.travelers.any((t) => t.name.isEmpty)) {
      return setState(() => _problem = tr('Enter the name of every traveler.'));
    }
    FocusScope.of(context).unfocus();
    setState(() {
      _paying = true;
      _problem = '';
    });
    try {
      // 1. One booking for all held seats. Paying again after a failed attempt uses the same booking.
      if (_checkout.booking == null) {
        final made = await api.post('/bookings', {
          'hold_id': _checkout.holds.first['id'],
          if (_checkout.holds.length > 1) 'return_hold_id': _checkout.holds[1]['id'],
          'travelers': [for (final t in _checkout.travelers) t.toJson()],
          'contact': {'contact_value': _checkout.contact, 'channel': _checkout.channel, 'purpose': 'service'},
          'channel': 'mobile',
        });
        _checkout.booking = {'id': made['id'], 'pnr': made['pnr']};
      }
      await app.saveCheckout(_checkout);
      final bookingId = '${_checkout.booking!['id']}';
      final pnr = '${_checkout.booking!['pnr']}';

      // 2. Ask for a payment
      final key = 'pi-$bookingId-$_tender-${_checkout.attempt}';
      final intent = await api.post(
        '/payment-intents/initiate',
        {'booking_id': bookingId, 'tender_code': _tender, 'operation_key': key},
        true,
        key,
      );

      // 3. A configured bank takes the payment on its own page and confirms it to the server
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
      if (_tender == 'KHQR_BAKONG' && intent['khqr_payload'] is String && '${intent['khqr_payload']}'.isNotEmpty) {
        if (mounted) {
          setState(() {
            _khqr = {
              'intent_id': '${intent['id']}',
              'pnr': pnr,
              'payload': '${intent['khqr_payload']}',
              'merchant': '${intent['merchant'] ?? 'ICT BMC Express'}',
            };
          });
        }
        return;
      }
      await _confirmSandboxCapture('${intent['id']}', pnr);
    } catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'The payment did not go through. Try again.'));
    } finally {
      if (mounted) setState(() => _paying = false);
    }
  }

  Future<void> _confirmSandboxCapture(String intentId, String pnr) async {
    setState(() {
      _paying = true;
      _problem = '';
    });
    try {
      final payment = await api.post('/payment-intents/$intentId/sandbox-pay');
      if (payment['outcome'] == 'late_capture_reconciliation') {
        throw ApiException(
          409,
          'LATE',
          tx(
            'Seat hold expired before payment completed. Your payment has been queued for priority refund or rebooking.',
          ),
        );
      }
      final booking = await app.retrieveBooking(pnr);
      await app.saveCheckout(null);
      app.bookingsChanged();
      if (mounted) {
        setState(() {
          _khqr = null;
          _paidBooking = booking;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'The payment did not go through. Try again.'));
    } finally {
      if (mounted) setState(() => _paying = false);
    }
  }

  void _searchAgain() {
    app.saveCheckout(null);
    Navigator.popUntil(context, (r) => r.isFirst);
    app.openTab(AppTab.search);
  }

  @override
  Widget build(BuildContext context) {
    final booking = _paidBooking;
    if (booking != null) return _Confirmed(booking: booking);
    final khqr = _khqr;
    if (khqr != null) {
      return _KhqrSheet(
        merchant: '${khqr['merchant']}',
        payload: '${khqr['payload']}',
        amount: formatMoney(_checkout.amount, _checkout.currency),
        secondsLeft: _secondsLeft,
        busy: _paying,
        problem: _problem,
        onConfirm: () => _confirmSandboxCapture('${khqr['intent_id']}', '${khqr['pnr']}'),
        onBack: () => setState(() => _khqr = null),
      );
    }
    final text = Theme.of(context).textTheme;
    final p = context.colors;
    final verified = _checkout.contactVerified;
    final amount = formatMoney(_checkout.amount, _checkout.currency);

    return PageFrame(
      title: tr('Travelers & Payment'),
      subtitle: tr('Enter who is travelling, then pay'),
      step: 3,
      bottom: ValueListenableBuilder(
        valueListenable: _secondsLeft,
        builder: (context, seconds, _) => Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: seconds == 0 && !_paying
              ? [AppButton(label: tr('Time is up. Choose seats again'), onPressed: _searchAgain)]
              : [
                  if (_problem.isNotEmpty) ...[Notice(_problem), const SizedBox(height: 8)],
                  if (!verified)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        tr('Confirm your email or phone number first.'),
                        textAlign: TextAlign.center,
                        style: text.bodySmall,
                      ),
                    ),
                  AppButton(
                    label: _paying ? tr('Paying...') : '${tr('Pay')} $amount',
                    icon: Icons.lock_rounded,
                    busy: _paying,
                    onPressed: verified ? _pay : null,
                  ),
                ],
        ),
      ),
      children: [
        ValueListenableBuilder(
          valueListenable: _secondsLeft,
          builder: (context, seconds, _) => Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: p.warningSoft, borderRadius: BorderRadius.circular(18)),
            child: Row(
              children: [
                Icon(Icons.timer_rounded, size: 22, color: p.warning),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    '${tr('Seats Held Until')}: ${formatClock(_checkout.heldUntil.toIso8601String(), app.zone)}',
                    style: text.labelMedium!.copyWith(color: p.warning),
                  ),
                ),
                ExcludeSemantics(
                  child: Text(
                    '${'${seconds ~/ 60}'.padLeft(2, '0')}:${'${seconds % 60}'.padLeft(2, '0')}',
                    style: text.titleLarge!.copyWith(
                      color: p.warning,
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
        Section(
          title: tr('Who Is Travelling?'),
          description: tr('Write each name as on the ID card or passport'),
          child: Column(
            children: [
              for (final (i, traveler) in _checkout.travelers.indexed) ...[
                if (i > 0) const Divider(height: 28),
                AppField(
                  label: '${tr('Traveler')} ${i + 1} (${tr('Seat')} ${_checkout.seatLabels(i)})',
                  controller: _names[i],
                  // Once booked, the names are on the booking
                  enabled: _checkout.booking == null && !_paying,
                  hint: tr('Full name'),
                  words: true,
                  keyboard: TextInputType.name,
                ),
                const SizedBox(height: 10),
                Segmented(
                  value: traveler.category,
                  options: [('ADULT', tr('Adult')), ('CHILD', tr('Child')), ('SENIOR', tr('Senior'))],
                  onChanged: (v) {
                    if (_checkout.booking == null && !_paying) setState(() => traveler.category = v);
                  },
                ),
              ],
            ],
          ),
        ),
        ContactCode(
          channel: _checkout.contact.isEmpty || _checkout.contact.contains('@') ? _checkout.channel : 'sms',
          contact: _checkout.contact,
          verified: verified,
          onReset: () => setState(() => _checkout.contactVerified = false),
          onVerified: (contact, channel, auth) async {
            if (!app.signedIn) await app.signIn(auth, guestContact: contact);
            _checkout
              ..contact = contact
              ..channel = channel
              ..contactVerified = true;
            await app.saveCheckout(_checkout);
            if (mounted) setState(() => _problem = '');
          },
        ),
        Section(
          title: tr('Payment'),
          description: tr('Choose how you want to pay'),
          child: Column(
            children: [
              for (final (code, icon, label) in [
                ('HOSTED_CARD', Icons.credit_card_rounded, tr('Bank Card (Visa / Mastercard)')),
                ('KHQR_BAKONG', Icons.qr_code_2, tr('KHQR / Bakong')),
                ('ABA_PAY', Icons.account_balance_rounded, tr('ABA Pay')),
              ])
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: ChoiceCard(
                    selected: _tender == code,
                    onTap: _paying ? null : () => setState(() => _tender = code),
                    child: Row(
                      children: [
                        IconTile(icon, tone: _tender == code ? Tone.primary : Tone.neutral),
                        const SizedBox(width: 12),
                        Expanded(child: Text(label, style: text.titleSmall)),
                        Icon(
                          _tender == code ? Icons.radio_button_checked_rounded : Icons.radio_button_off_rounded,
                          size: 22,
                          color: _tender == code ? p.primary : p.mutedText,
                        ),
                      ],
                    ),
                  ),
                ),
              const SizedBox(height: 6),
              InfoRow(tr('Total to Pay'), amount, strong: true, tone: Tone.primary),
            ],
          ),
        ),
      ],
    );
  }
}

class _Confirmed extends StatelessWidget {
  const _Confirmed({required this.booking});

  final Json booking;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final text = Theme.of(context).textTheme;
    final tickets = currentTickets(booking);
    final pnr = '${booking['pnr']}';
    void open(Widget page) {
      app.openTab(AppTab.trips);
      Navigator.pushAndRemoveUntil(context, MaterialPageRoute<void>(builder: (_) => page), (r) => r.isFirst);
    }

    return PopScope(
      // Back must not lead to the finished payment steps
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (didPop) return;
        app.openTab(AppTab.trips);
        Navigator.popUntil(context, (r) => r.isFirst);
      },
      child: PageFrame(
        title: app.tr('Booking Confirmed'),
        step: 4,
        children: [
          Section(
            child: Semantics(
              liveRegion: true,
              child: SizedBox(
                width: double.infinity,
                child: Column(
                  children: [
                    const SizedBox(height: 10),
                    const IconTile(Icons.check_rounded, tone: Tone.success, size: 84, round: true),
                    const SizedBox(height: 16),
                    Text(app.tr('Payment received'), textAlign: TextAlign.center, style: text.titleLarge),
                    const SizedBox(height: 4),
                    Text(
                      app.tr('Your tickets are ready. Show the QR code when you board.'),
                      textAlign: TextAlign.center,
                      style: text.bodySmall,
                    ),
                    const SizedBox(height: 16),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
                      decoration: BoxDecoration(color: context.colors.accent, borderRadius: BorderRadius.circular(16)),
                      child: Text('PNR: $pnr', style: text.titleLarge!.copyWith(color: context.colors.primary)),
                    ),
                    const SizedBox(height: 10),
                  ],
                ),
              ),
            ),
          ),
          for (final t in tickets)
            Section(
              child: Row(
                children: [
                  const IconTile(Icons.event_seat_rounded),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${snapshotOf(t)['traveler_name']}', style: text.titleSmall),
                        Text(
                          '${app.tr('Seat')} ${snapshotOf(t)['seat_label']} · '
                          '${snapshotOf(t)['from_station_code']} → ${snapshotOf(t)['to_station_code']}',
                          style: text.bodySmall,
                        ),
                        Text('${t['serial']}', style: text.labelSmall!.copyWith(color: context.colors.mutedText)),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          AppButton(
            label: app.tr('Show My Tickets'),
            icon: Icons.qr_code_2,
            wide: true,
            onPressed: () => open(TicketScreen(pnr: pnr)),
          ),
          AppButton(
            label: app.tr('Open My Booking'),
            icon: Icons.confirmation_number_outlined,
            kind: ButtonKind.outline,
            wide: true,
            onPressed: () => open(BookingScreen(pnr: pnr)),
          ),
        ],
      ),
    );
  }
}

class _KhqrSheet extends StatelessWidget {
  const _KhqrSheet({
    required this.merchant,
    required this.payload,
    required this.amount,
    required this.secondsLeft,
    required this.busy,
    required this.problem,
    required this.onConfirm,
    required this.onBack,
  });

  final String merchant;
  final String payload;
  final String amount;
  final ValueNotifier<int> secondsLeft;
  final bool busy;
  final String problem;
  final VoidCallback onConfirm;
  final VoidCallback onBack;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final text = Theme.of(context).textTheme;
    final p = context.colors;
    return PageFrame(
      title: app.tr('KHQR / Bakong'),
      step: 3,
      children: [
        Container(
          width: double.infinity,
          decoration: p.surface(radius: 24),
          clipBehavior: Clip.antiAlias,
          child: Column(
            children: [
              Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
                color: const Color(0xFFE1232E),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('KHQR · Bakong', style: text.titleMedium!.copyWith(color: Colors.white)),
                    ValueListenableBuilder<int>(
                      valueListenable: secondsLeft,
                      builder: (_, secs, _) {
                        final mm = '${secs ~/ 60}'.padLeft(2, '0');
                        final ss = '${secs % 60}'.padLeft(2, '0');
                        return Text('$mm:$ss', style: text.labelLarge!.copyWith(color: Colors.white));
                      },
                    ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  children: [
                    Text(merchant, style: text.bodySmall),
                    const SizedBox(height: 4),
                    Text(amount, style: text.headlineSmall!.copyWith(color: p.primary)),
                    const SizedBox(height: 16),
                    Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(18),
                        border: Border.all(color: p.border),
                      ),
                      child: QrImageView(data: payload, size: 210, backgroundColor: Colors.white),
                    ),
                    const SizedBox(height: 14),
                    if (problem.isNotEmpty) ...[Notice(problem), const SizedBox(height: 12)],
                    AppButton(
                      label: busy ? app.tr('Paying...') : app.tr('Confirm KHQR Payment'),
                      icon: Icons.check_circle_outline_rounded,
                      wide: true,
                      busy: busy,
                      onPressed: onConfirm,
                    ),
                    const SizedBox(height: 8),
                    AppButton(
                      label: app.tr('Change payment method'),
                      kind: ButtonKind.outline,
                      wide: true,
                      onPressed: busy ? null : onBack,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}
