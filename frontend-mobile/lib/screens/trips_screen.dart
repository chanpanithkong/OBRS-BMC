import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/booking_lookup.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';
import 'booking_screen.dart';

class TripsScreen extends StatefulWidget {
  const TripsScreen({super.key});

  @override
  State<TripsScreen> createState() => _TripsScreenState();
}

class _TripsScreenState extends State<TripsScreen> with AppAccess {
  List<Json>? _bookings;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!app.signedIn) return;
    try {
      final res = await api.get('/bookings', query: {'page_size': '20'});
      if (!mounted) return;
      setState(() {
        _bookings = jsonList(res['items']);
        _failed = false;
      });
    } on ApiException {
      if (mounted) setState(() => _failed = true);
    }
  }

  void _open(String pnr, [Json? booking]) => Navigator.push(
    context,
    MaterialPageRoute<void>(
      builder: (_) => BookingScreen(pnr: pnr, booking: booking),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final saved = app.lastBooking;
    return PageFrame(
      title: tr('My Trips'),
      subtitle: tr('Open your tickets, or change or cancel a trip'),
      onRefresh: _load,
      children: [
        if (_failed) ...[
          Notice(
            tr(ApiClient.noConnection),
            child: AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _load),
          ),
          if (saved != null)
            AppButton(
              label: '${tr('Open the saved booking')} ${saved['pnr']}',
              icon: Icons.offline_pin_outlined,
              kind: ButtonKind.outline,
              wide: true,
              onPressed: () => _open('${saved['pnr']}', saved),
            ),
        ] else if (app.signedIn)
          Section(
            title: tr('Your Bookings'),
            description: tr('Tap a booking to open it'),
            child: _bookings == null
                ? const LoadingCards(height: 72)
                : _bookings!.isEmpty
                ? EmptyState(
                    tr('You have no bookings yet.'),
                    icon: Icons.confirmation_number_outlined,
                    action: AppButton(
                      label: tr('Find a Bus'),
                      small: true,
                      onPressed: () => app.openTab(AppTab.search),
                    ),
                  )
                : Column(
                    children: [
                      for (final (i, b) in _bookings!.indexed)
                        Padding(
                          padding: EdgeInsets.only(top: i == 0 ? 0 : 10),
                          child: ChoiceCard(
                            selected: false,
                            onTap: () => _open('${b['pnr']}'),
                            child: Row(
                              children: [
                                const IconTile(Icons.confirmation_number_rounded),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text('${b['pnr']}', style: text.titleMedium),
                                      Text(
                                        friendlyDate(context, '${b['origin_service_date'] ?? ''}'),
                                        style: text.bodySmall,
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Column(
                                  crossAxisAlignment: CrossAxisAlignment.end,
                                  children: [
                                    StatusBadge(app.trStatus(b['status']), tone: statusTone(b['status']), dot: true),
                                    const SizedBox(height: 4),
                                    Text(formatMoney(b['total'], '${b['currency']}'), style: text.titleSmall),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
          ),
        Section(
          title: tr('Find My Booking'),
          description: tr('Enter the booking code (PNR) from your email or SMS'),
          child: const BookingLookup(),
        ),
        if (!app.signedIn)
          AppButton(
            label: tr('Sign In'),
            icon: Icons.person_outline,
            kind: ButtonKind.outline,
            wide: true,
            onPressed: () => app.openTab(AppTab.account),
          ),
      ],
    );
  }
}
