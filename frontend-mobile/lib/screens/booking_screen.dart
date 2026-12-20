import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/pdf_button.dart';
import '../widgets/ticket_shape.dart';
import '../widgets/ui.dart';
import 'change_screen.dart';
import 'ticket_screen.dart';

final _refundTexts = {
  'requested': tx('We received your refund request and are checking it.'),
  'approved': tx('Your refund is approved. We are sending it to your bank.'),
  'submitted': tx('Your refund is with the bank.'),
  'paid': tx('Your refund is paid.'),
  'rejected': tx('This refund was not approved. Contact us for help.'),
  'reconciliation': tx('We are checking this refund with the bank.'),
};

class BookingScreen extends StatefulWidget {
  const BookingScreen({super.key, required this.pnr, this.booking});

  final String pnr;

  /// Shown at once when the caller already has it.
  final Json? booking;

  @override
  State<BookingScreen> createState() => _BookingScreenState();
}

class _BookingScreenState extends State<BookingScreen> with AppAccess {
  late Json? _booking = widget.booking;
  String _problem = '';

  /// The server could not be reached, so this is the copy kept on the phone.
  bool _savedCopy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final booking = await app.retrieveBooking(widget.pnr);
      if (!mounted) return;
      setState(() {
        _booking = booking;
        _savedCopy = false;
        _problem = '';
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        if (e.unreachable) _booking ??= app.lastBooking?['pnr'] == widget.pnr ? app.lastBooking : null;
        _savedCopy = e.unreachable && _booking != null;
        _problem = _savedCopy ? '' : explain(e, 'The booking could not be opened.');
      });
    }
  }

  Future<void> _change(ChangeMode mode, Json? item) async {
    await Navigator.push(
      context,
      MaterialPageRoute<void>(
        builder: (_) => ChangeScreen(booking: _booking!, mode: mode, itemId: item == null ? null : '${item['id']}'),
      ),
    );
    if (mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final booking = _booking;
    if (booking == null) {
      return PageFrame(
        title: tr('Trip & Tickets'),
        children: [
          if (_problem.isEmpty)
            const LoadingCards()
          else
            Notice(
              _problem,
              child: AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _load),
            ),
        ],
      );
    }
    final changeable = changeableItems(booking);
    final cancelled = changeable.where((i) => i['trip_status'] == 'cancelled').firstOrNull;
    final currency = '${booking['currency'] ?? 'USD'}';

    return PageFrame(
      title: tr('Trip & Tickets'),
      onRefresh: _load,
      children: [
        if (_savedCopy) Notice(tr('No internet. This is the copy saved on your phone.'), tone: Tone.warning),
        if (_problem.isNotEmpty) Notice(_problem),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(gradient: Palette.night, borderRadius: BorderRadius.circular(24)),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: SelectableText(
                      'PNR: ${booking['pnr']}',
                      style: text.headlineSmall!.copyWith(color: Colors.white),
                    ),
                  ),
                  StatusBadge(app.trStatus(booking['status']), tone: statusTone(booking['status']), dot: true),
                ],
              ),
              const SizedBox(height: 16),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final (label, value) in [
                    (tr('Service Date'), friendlyDate(context, '${booking['origin_service_date'] ?? ''}')),
                    (tr('Total Paid'), formatMoney(booking['total'], currency)),
                  ])
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(label, style: text.labelSmall!.copyWith(color: const Color(0xFFCBD5E1))),
                          Text(value, style: text.titleMedium!.copyWith(color: Colors.white)),
                        ],
                      ),
                    ),
                ],
              ),
            ],
          ),
        ),
        if (cancelled != null)
          Notice(
            tr('We are sorry. Choose another bus, or cancel and get your money back.'),
            title: '${tr('Your bus was cancelled')} (${cancelled['service_code']} · ${cancelled['service_date']})',
            icon: Icons.warning_amber_rounded,
            child: Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                AppButton(
                  label: tr('Choose Another Bus'),
                  small: true,
                  onPressed: () => _change(ChangeMode.exchange, cancelled),
                ),
                AppButton(
                  label: tr('Cancel & Refund'),
                  small: true,
                  kind: ButtonKind.outline,
                  onPressed: () => _change(ChangeMode.cancel, cancelled),
                ),
              ],
            ),
          ),
        for (final refund in jsonList(booking['refunds']))
          Notice(
            tr(_refundTexts[refund['status']] ?? ''),
            title:
                '${tr('Refund')} ${formatMoney(refund['amount'], '${refund['currency']}')} · '
                '${app.trStatus(refund['status'])}',
            tone: refund['status'] == 'paid' ? Tone.success : Tone.info,
            icon: Icons.currency_exchange,
          ),
        for (final ticket in currentTickets(booking)) _ticket(ticket),
        if (changeable.isNotEmpty && cancelled == null)
          AppButton(
            label: tr('Change or Cancel'),
            icon: Icons.swap_horiz,
            kind: ButtonKind.secondary,
            wide: true,
            onPressed: () => _change(ChangeMode.exchange, null),
          ),
      ],
    );
  }

  Widget _ticket(Json ticket) {
    final text = Theme.of(context).textTheme;
    final snap = snapshotOf(ticket);
    Widget stop(Object? code, Object? time, {bool end = false}) => Flexible(
      child: Column(
        crossAxisAlignment: end ? CrossAxisAlignment.end : CrossAxisAlignment.start,
        children: [
          Text('$code', style: text.titleLarge),
          Text(friendlyTime(context, time), textAlign: end ? TextAlign.right : null, style: text.labelSmall),
        ],
      ),
    );
    return TicketCard(
      top: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text('${ticket['serial']}', style: text.labelSmall!.copyWith(color: context.colors.mutedText)),
              ),
              StatusBadge(app.trStatus(ticket['status']), tone: statusTone(ticket['status']), dot: true),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              stop(snap['from_station_code'], snap['departure_local']),
              const SizedBox(width: 90, child: RouteLine()),
              stop(snap['to_station_code'], snap['arrival_local'], end: true),
            ],
          ),
        ],
      ),
      bottom: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${snap['traveler_name']} · ${tr('Seat')} ${snap['seat_label']}', style: text.titleMedium),
          Text('${tr('Pickup')}: ${snap['from_boarding_address'] ?? ''}', style: text.bodySmall),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (ticket['status'] == 'issued')
                AppButton(
                  label: tr('Show QR'),
                  icon: Icons.qr_code_2,
                  small: true,
                  onPressed: () => Navigator.push(
                    context,
                    MaterialPageRoute<void>(
                      builder: (_) => TicketScreen(pnr: widget.pnr, ticketId: '${ticket['id']}'),
                    ),
                  ),
                ),
              PdfButton(ticket: ticket, label: tr('PDF'), small: true),
            ],
          ),
        ],
      ),
    );
  }
}
