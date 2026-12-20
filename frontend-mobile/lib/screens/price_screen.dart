import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/contact_code.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';
import 'pay_screen.dart';

class PriceScreen extends StatefulWidget {
  const PriceScreen({super.key, required this.cart});

  final Cart cart;

  @override
  State<PriceScreen> createState() => _PriceScreenState();
}

class _PriceScreenState extends State<PriceScreen> with AppAccess {
  late final _promo = TextEditingController(text: widget.cart.promoCode);

  /// One price for each direction.
  List<Json> _quotes = const [];
  String _contact = '';
  String _channel = 'email';
  bool _verified = false;
  bool _loading = false;
  bool _holding = false;
  String _problem = '';

  List<CartLeg> get _legs => widget.cart.legs;

  @override
  void initState() {
    super.initState();
    _price();
  }

  @override
  void dispose() {
    _promo.dispose();
    super.dispose();
  }

  Future<List<Json>> _askPrice(String promo) =>
      Future.wait([for (final leg in _legs) api.post('/quotes/price', leg.quoteBody(promo), app.signedIn)]);

  Future<void> _price() async {
    final promo = _promo.text.trim();
    setState(() {
      _loading = true;
      _problem = '';
    });
    var quotes = const <Json>[];
    var problem = '';
    try {
      quotes = await _askPrice(promo);
    } catch (e) {
      problem = explain(e, 'The price could not be calculated. Try again.');
      // A promo code that does not work must not stop the booking: show the normal price
      if (promo.isNotEmpty) quotes = await _askPrice('').catchError((_) => const <Json>[]);
    }
    if (!mounted) return;
    setState(() {
      _quotes = quotes;
      _problem = problem;
      _loading = false;
    });
  }

  Future<void> _holdAndContinue() async {
    setState(() {
      _holding = true;
      _problem = '';
    });
    final holds = <Json>[];
    try {
      for (final (i, leg) in _legs.indexed) {
        final hold = await api.post(
          '/holds/acquire',
          leg.holdBody('${_quotes[i]['id']}'),
          true,
          'app-hold-${_quotes[i]['id']}',
        );
        holds.add({'id': hold['id'], 'expires_at': hold['expires_at']});
      }
      // Coming back from the payment page with the same seats keeps what was filled in there
      final before = app.checkout;
      if (before == null || !before.sameHolds(holds)) {
        await app.saveCheckout(
          Checkout(
            legs: _legs,
            holds: holds,
            amount: _quotes.fold<double>(0, (sum, q) => sum + toNumber(q['amount'])).toStringAsFixed(2),
            currency: '${_quotes.first['currency'] ?? 'USD'}',
            contact: _contact,
            channel: _channel,
            contactVerified: _verified,
          ),
        );
      }
      if (!mounted) return;
      setState(() => _holding = false);
      await Navigator.push(context, MaterialPageRoute<void>(builder: (_) => const PayScreen()));
      if (!mounted) return;
      // The held price may be used up by now
      final expires = DateTime.tryParse('${_quotes.firstOrNull?['expires_at']}');
      if (expires != null && expires.isBefore(DateTime.now())) await _price();
    } catch (e) {
      // One way without the other is no use: give the first seats back and price again
      for (final hold in holds) {
        await api.post('/holds/${hold['id']}/release').then((_) {}, onError: (_) {});
      }
      if (!mounted) return;
      await _price();
      if (mounted) setState(() => _problem = explain(e, 'Could not lock selected seats'));
    } finally {
      if (mounted) setState(() => _holding = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final quote = _quotes.firstOrNull;
    final ready = app.signedIn || _verified;
    final roundTrip = _legs.length > 1;
    String direction(int i) => i == 0 ? tr('Outbound') : tr('Return');

    return PageFrame(
      title: tr('Check Your Price'),
      subtitle: tr('See what you pay before you hold the seats'),
      step: 2,
      bottom: quote == null
          ? null
          : Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (!ready)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(
                      tr('Confirm your email or phone number to continue.'),
                      textAlign: TextAlign.center,
                      style: text.bodySmall,
                    ),
                  ),
                AppButton(
                  label: _holding ? tr('Holding seats...') : tr('Hold Seats & Continue'),
                  icon: Icons.arrow_forward,
                  busy: _holding,
                  onPressed: ready && !_loading ? _holdAndContinue : null,
                ),
              ],
            ),
      children: [
        if (_problem.isNotEmpty) Notice(_problem),
        Section(
          title: tr('Your Trip'),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final (i, leg) in _legs.indexed)
                Container(
                  width: double.infinity,
                  margin: const EdgeInsets.only(bottom: 12),
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: p.muted.withValues(alpha: 0.4),
                    border: Border.all(color: p.border),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: 8,
                        runSpacing: 4,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          StatusBadge(leg.trip.serviceCode, tone: Tone.primary),
                          Text('${leg.trip.origin} → ${leg.trip.destination}', style: text.titleSmall),
                          if (roundTrip) Text(direction(i), style: text.bodySmall),
                          Text(leg.trip.date, style: text.bodySmall),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${tr('Seats')}: ${leg.seats.map((s) => s.label).join(', ')} '
                        '(${leg.seats.length} ${tr('Traveler(s)')})',
                        style: text.bodySmall,
                      ),
                    ],
                  ),
                ),
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: AppField(
                      label: tr('Promotional Code'),
                      controller: _promo,
                      capitals: true,
                      hint: tr('Enter promo code'),
                      onSubmitted: _price,
                    ),
                  ),
                  const SizedBox(width: 8),
                  AppButton(label: tr('Apply'), kind: ButtonKind.secondary, onPressed: _loading ? null : _price),
                ],
              ),
              if (_fare(quote)['promo_code'] != null)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                    '${tr('Promo code applied')}: ${_fare(quote)['promo_code']}',
                    style: text.labelMedium!.copyWith(color: p.success),
                  ),
                ),
            ],
          ),
        ),
        if (!app.signedIn || _verified)
          ContactCode(
            channel: _channel,
            contact: _contact,
            verified: _verified,
            onReset: () => setState(() => _verified = false),
            onVerified: (contact, channel, auth) async {
              await app.signIn(auth, guestContact: contact);
              if (!mounted) return;
              setState(() {
                _contact = contact;
                _channel = channel;
                _verified = true;
                _problem = '';
              });
            },
          ),
        Section(
          title: tr('Price'),
          child: quote == null
              ? EmptyState(
                  _loading ? tr('Calculating fare...') : tr('The price could not be calculated. Try again.'),
                  icon: Icons.receipt_long_outlined,
                  action: _loading
                      ? null
                      : AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _price),
                )
              : _breakdown(quote, roundTrip ? direction : null),
        ),
      ],
    );
  }

  static Json _fare(Json? quote) => quote?['fare_breakdown'] as Json? ?? const {};

  Widget _breakdown(Json quote, String Function(int)? direction) {
    final text = Theme.of(context).textTheme;
    final currency = '${quote['currency'] ?? 'USD'}';
    final fare = _fare(quote);
    final discount = sumOfFares(_quotes, 'discount_total');
    final tax = sumOfFares(_quotes, 'tax_total');
    final total = _quotes.fold<double>(0, (sum, q) => sum + toNumber(q['amount']));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // One line per seat class, because a group may mix VIP and standard seats
        for (final (i, q) in _quotes.indexed)
          for (final entry in (_fare(q)['fare_by_class'] as Json? ?? const {}).entries)
            () {
              final classes = _fare(q)['seat_classes'] as List? ?? const [];
              final count = classes.where((c) => c == entry.key).length;
              return InfoRow(
                '${direction == null ? '' : '${direction(i)} · '}${tr(seatClassName(entry.key))} '
                '($count × ${formatMoney(entry.value, currency)})',
                formatMoney(count * toNumber(entry.value), currency),
              );
            }(),
        if (discount > 0)
          InfoRow(
            '${tr('Promo Discount')} (${fare['promo_code']})',
            '-${formatMoney(discount, currency)}',
            tone: Tone.success,
          ),
        InfoRow(
          '${tr('Booking Fee')} (${fare['fee_refundable'] == true ? tr('Refundable') : tr('Non-refundable')})',
          formatMoney(sumOfFares(_quotes, 'fees_total'), currency),
        ),
        if (tax > 0) InfoRow(tr('Service Tax'), formatMoney(tax, currency)),
        const Divider(height: 20),
        InfoRow(tr('Total Payable'), formatMoney(total, currency), strong: true, tone: Tone.primary),
        Text(
          '${tr('Equivalent')}: ${formatMoney(sumOfFares(_quotes, 'khr_equivalent'), 'KHR')} '
          '(1 USD = ${formatMoney(fare['rate_snapshot_khr'] ?? 4000, 'KHR')})',
          style: text.bodySmall,
        ),
        const SizedBox(height: 14),
        Notice(
          tr(
            'You can cancel up to 60 minutes before boarding. \$2.00 per seat and the booking fee are not refunded.',
          ),
          title: '${tr('This price is valid until')}: ${formatClock('${quote['expires_at']}', app.zone)}',
          tone: Tone.info,
          icon: Icons.schedule,
        ),
      ],
    );
  }
}
