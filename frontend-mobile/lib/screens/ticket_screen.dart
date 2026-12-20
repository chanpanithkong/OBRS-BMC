import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/pdf_button.dart';
import '../widgets/ticket_shape.dart';
import '../widgets/ui.dart';

/// The boarding pass. Without a booking code it shows the booking opened last,
/// or else the newest one of the account. It also works without internet.
class TicketScreen extends StatefulWidget {
  const TicketScreen({super.key, this.pnr, this.ticketId});

  final String? pnr;
  final String? ticketId;

  @override
  State<TicketScreen> createState() => _TicketScreenState();
}

class _TicketScreenState extends State<TicketScreen> with AppAccess {
  late String? _ticketId = widget.ticketId;
  bool _loading = true;
  bool _savedCopy = false;

  Json? get _booking {
    final last = app.lastBooking;
    return widget.pnr == null || last?['pnr'] == widget.pnr ? last : null;
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (app.signedIn) {
      try {
        var pnr = widget.pnr ?? app.lastBooking?['pnr'] as String?;
        if (pnr == null) {
          final list = jsonList((await api.get('/bookings', query: {'page_size': '5'}))['items']);
          pnr = list.firstOrNull?['pnr'] as String?;
        }
        if (pnr != null) await app.retrieveBooking(pnr);
        _savedCopy = false;
      } on ApiException catch (e) {
        _savedCopy = e.unreachable;
      }
    }
    if (mounted) setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    final tickets = currentTickets(_booking);
    final ticket = tickets.where((t) => t['id'] == _ticketId).firstOrNull ?? tickets.firstOrNull;
    return PageFrame(
      title: tr('Mobile Boarding Pass'),
      subtitle: tr('Show this QR code when you board'),
      step: widget.pnr == null ? null : 4,
      onRefresh: _load,
      children: [
        if (ticket == null)
          _loading
              ? const LoadingCards(count: 1, height: 460)
              : Section(
                  child: EmptyState(
                    tr('No ticket is open. Find your booking first.'),
                    icon: Icons.qr_code_2,
                    action: AppButton(
                      label: tr('Find My Booking'),
                      small: true,
                      onPressed: () {
                        Navigator.popUntil(context, (r) => r.isFirst);
                        app.openTab(AppTab.trips);
                      },
                    ),
                  ),
                )
        else ...[
          if (_savedCopy) Notice(tr('No internet. This is the copy saved on your phone.'), tone: Tone.warning),
          if (tickets.length > 1)
            SelectField(
              label: tr('Traveler'),
              value: '${ticket['id']}',
              choices: [
                for (final t in tickets)
                  (
                    value: '${t['id']}',
                    label:
                        '${snapshotOf(t)['traveler_name']} · ${snapshotOf(t)['seat_label']} · '
                        '${snapshotOf(t)['from_station_code']} → ${snapshotOf(t)['to_station_code']}',
                  ),
              ],
              onChanged: (v) => setState(() => _ticketId = v),
            ),
          _BoardingPass(ticket: ticket),
          PdfButton(ticket: ticket, label: tr('Download PDF Ticket'), wide: true),
        ],
      ],
    );
  }
}

class _BoardingPass extends StatelessWidget {
  const _BoardingPass({required this.ticket});

  final Json ticket;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final snap = snapshotOf(ticket);
    final credential = '${snap['opaque_credential'] ?? ''}';

    Widget place(Object? code, Object? name, CrossAxisAlignment align) => Expanded(
      child: Column(
        crossAxisAlignment: align,
        children: [
          Text('$code', style: text.headlineMedium!.copyWith(color: Colors.white)),
          Text(
            '${name ?? ''}',
            textAlign: align == CrossAxisAlignment.end ? TextAlign.right : TextAlign.left,
            style: text.labelSmall!.copyWith(color: const Color(0xFFCBD5E1)),
          ),
        ],
      ),
    );
    Widget fact(String label, Object? value, {Color? color}) => Expanded(
      child: Column(
        children: [
          Text(
            label,
            textAlign: TextAlign.center,
            style: text.labelSmall!.copyWith(color: p.mutedText),
          ),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text('${value ?? '—'}', style: text.titleMedium!.copyWith(color: color)),
          ),
        ],
      ),
    );

    return TicketCard(
      topGradient: Palette.night,
      padding: const EdgeInsets.all(20),
      top: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const BrandMark(size: 30),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  '${snap['operator_name'] ?? app.tr('ICT BMC Express')}',
                  style: text.labelLarge!.copyWith(color: Colors.white),
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              place(snap['from_station_code'], snap['from_station_name'], CrossAxisAlignment.start),
              SizedBox(
                width: 92,
                child: Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: RouteLine(color: Palette.glow, lineColor: Colors.white.withValues(alpha: 0.28)),
                ),
              ),
              place(snap['to_station_code'], snap['to_station_name'], CrossAxisAlignment.end),
            ],
          ),
        ],
      ),
      bottom: Column(
        children: [
          // White in the dark theme too: scanners need dark squares on a light ground
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(20)),
            child: credential.isEmpty
                ? const SizedBox.square(dimension: 220)
                : QrImageView(
                    data: credential,
                    size: 220,
                    padding: EdgeInsets.zero,
                    semanticsLabel: app.tr('Show this QR code when you board'),
                  ),
          ),
          const SizedBox(height: 10),
          Text('${ticket['serial']}', style: text.labelMedium!.copyWith(color: p.mutedText)),
          const SizedBox(height: 6),
          StatusBadge(app.trStatus(ticket['status']), tone: statusTone(ticket['status']), dot: true),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: p.muted, borderRadius: BorderRadius.circular(16)),
            child: Row(
              children: [
                fact(app.tr('PNR'), snap['pnr']),
                fact(app.tr('Seat'), snap['seat_label'], color: p.primary),
                fact(app.tr('Service'), snap['service_code']),
              ],
            ),
          ),
          const SizedBox(height: 10),
          InfoRow(app.tr('Traveler'), '${snap['traveler_name'] ?? ''}'),
          InfoRow(app.tr('Departure (Local)'), friendlyTime(context, snap['departure_local'])),
          InfoRow(app.tr('Arrival (Local)'), friendlyTime(context, snap['arrival_local'])),
          InfoRow(app.tr('Pickup Address'), '${snap['from_boarding_address'] ?? ''}'),
          const SizedBox(height: 8),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.verified_user_outlined, size: 15, color: p.success),
              const SizedBox(width: 5),
              Flexible(
                child: Text(
                  app.tr('No personal data in the QR code'),
                  style: text.labelSmall!.copyWith(color: p.success),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
