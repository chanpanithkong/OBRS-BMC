import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/search_form.dart';
import '../widgets/ui.dart';
import 'seats_screen.dart';

class SearchScreen extends StatefulWidget {
  const SearchScreen({super.key, this.request});

  /// A search started on the home page; it runs at once.
  final SearchRequest? request;

  @override
  State<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends State<SearchScreen> with AppAccess {
  /// The search the results belong to; the form above may already have been changed.
  SearchRequest? _shown;
  List<Json> _outbound = const [];
  List<Json> _return = const [];
  String? _outboundKey;
  String? _returnKey;
  String _problem = '';
  bool _loading = false;
  final _resultsTop = GlobalKey();
  final _returnTop = GlobalKey();

  bool get _roundTrip => _shown?.returnDate.isNotEmpty ?? false;

  static String _keyOf(Json t) => '${t['trip_id']}-${t['from_call_id']}-${t['to_call_id']}';

  @override
  void initState() {
    super.initState();
    if (widget.request != null) _search(widget.request!);
  }

  Future<List<Json>> _departures(String origin, String destination, String date, int travelers) async => jsonList(
    (await api.get(
      '/trips/search',
      auth: false,
      query: {'origin': origin, 'destination': destination, 'date': date, 'travelers': '$travelers'},
    ))['items'],
  );

  Future<void> _search(SearchRequest r) async {
    final problem = r.origin == r.destination
        ? tr('Choose two different stations.')
        : r.date.compareTo(localDate()) < 0
        ? tr('That date has passed. Choose today or a later date.')
        : '';
    setState(() {
      _shown = r;
      _outbound = _return = const [];
      _outboundKey = _returnKey = null;
      _problem = problem;
      _loading = problem.isEmpty;
    });
    if (problem.isNotEmpty) return;
    try {
      final found = await Future.wait([
        _departures(r.origin, r.destination, r.date, r.travelers),
        if (r.returnDate.isNotEmpty) _departures(r.destination, r.origin, r.returnDate, r.travelers),
      ]);
      if (!mounted || _shown != r) return;
      setState(() {
        _outbound = found[0];
        _return = found.length > 1 ? found[1] : const [];
      });
      _scrollTo(_resultsTop);
    } on ApiException {
      if (!mounted || _shown != r) return;
      setState(() => _problem = tr('The search did not work. Check your connection and try again.'));
    } finally {
      if (mounted && _shown == r) setState(() => _loading = false);
    }
  }

  void _scrollTo(GlobalKey key) => WidgetsBinding.instance.addPostFrameCallback((_) {
    final target = key.currentContext;
    if (target != null) Scrollable.ensureVisible(target, duration: const Duration(milliseconds: 350));
  });

  Json? _picked(List<Json> trips, String? key) => trips.where((t) => _keyOf(t) == key).firstOrNull;

  void _openSeats(Json trip, Json? back) => Navigator.push(
    context,
    MaterialPageRoute<void>(
      builder: (_) => SeatsScreen(
        trip: TripChoice.fromSearch(trip),
        returnTrip: back == null ? null : TripChoice.fromSearch(back),
        travelers: _shown!.travelers,
        promoCode: _shown!.promoCode,
      ),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final shown = _shown;
    final outbound = _picked(_outbound, _outboundKey);
    final back = _picked(_return, _returnKey);
    String summary(Json? t) => t == null
        ? tr('Not chosen yet')
        : '${t['service_code']} · ${t['pickup_local_date']} ${t['boarding_local_time']}';

    return PageFrame(
      title: tr('Find a Bus'),
      step: 0,
      bottom: _roundTrip && outbound != null
          ? Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                InfoRow(tr('Outbound'), summary(outbound)),
                InfoRow(tr('Return'), summary(back)),
                const SizedBox(height: 8),
                AppButton(
                  label: back == null ? tr('Continue One Way') : tr('Choose Seats'),
                  icon: Icons.arrow_forward,
                  onPressed: () => _openSeats(outbound, back),
                ),
              ],
            )
          : null,
      children: [
        Section(
          child: SearchForm(initial: widget.request, busy: _loading, onSearch: _search),
        ),
        SizedBox(key: _resultsTop),
        if (_loading)
          const LoadingCards()
        else if (_problem.isNotEmpty)
          Notice(_problem)
        else if (shown != null) ...[
          if (_roundTrip)
            Text(
              '${tr('Outbound Departures')} · ${shown.origin} → ${shown.destination} (${shown.date})',
              style: text.titleMedium,
            ),
          if (_outbound.isEmpty)
            Section(
              child: EmptyState(
                tr('No buses run on this route that day. Try another date or route.'),
                icon: Icons.directions_bus_outlined,
              ),
            ),
          for (final trip in _outbound)
            _TripCard(
              trip: trip,
              travelers: shown.travelers,
              picking: _roundTrip,
              picked: _roundTrip && _keyOf(trip) == _outboundKey,
              onChoose: () {
                if (!_roundTrip) return _openSeats(trip, null);
                setState(() => _outboundKey = _keyOf(trip));
                _scrollTo(_returnTop);
              },
            ),
          if (_roundTrip) ...[
            Text(
              '${tr('Return Departures')} · ${shown.destination} → ${shown.origin} (${shown.returnDate})',
              key: _returnTop,
              style: text.titleMedium,
            ),
            if (_return.isEmpty)
              Section(
                child: EmptyState(
                  tr('No return buses run that day. Try another return date, or continue one way.'),
                  icon: Icons.directions_bus_outlined,
                ),
              ),
            for (final trip in _return)
              _TripCard(
                trip: trip,
                travelers: shown.travelers,
                picking: true,
                picked: _keyOf(trip) == _returnKey,
                onChoose: () => setState(() => _returnKey = _keyOf(trip) == _returnKey ? null : _keyOf(trip)),
              ),
          ],
        ],
      ],
    );
  }
}

/// One departure. In a round trip the button picks the bus instead of opening its seats.
class _TripCard extends StatelessWidget {
  const _TripCard({
    required this.trip,
    required this.travelers,
    required this.picking,
    required this.picked,
    required this.onChoose,
  });

  final Json trip;
  final int travelers;
  final bool picking;
  final bool picked;
  final VoidCallback onChoose;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final rate = trip['exchange_rate_khr'] == null ? 4000 : toNumber(trip['exchange_rate_khr']);
    final free = toNumber(trip['available_seats']).round();
    final enough = free >= travelers;
    final onSale = trip['sales_enabled'] != false;
    final newTime = trip['revised_boarding_local_time'];

    Widget stop(String time, Object? station, {bool end = false, Widget? extra}) => Column(
      crossAxisAlignment: end ? CrossAxisAlignment.end : CrossAxisAlignment.start,
      children: [
        Text(time, style: text.titleLarge),
        Text('$station', style: text.bodySmall),
        ?extra,
      ],
    );

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: p.card,
        border: Border.all(color: picked ? p.primary : p.border, width: picked ? 2 : 1),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              StatusBadge('${trip['service_code']}', tone: Tone.primary),
              StatusBadge(
                '$free / ${trip['total_seats']} ${app.tr('Seats Free')}',
                tone: enough ? Tone.success : Tone.warning,
                dot: true,
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text('${trip['route_name']}', style: text.titleSmall),
          const SizedBox(height: 10),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              stop(
                '${newTime ?? trip['boarding_local_time']}',
                trip['from_station_code'],
                extra: newTime == null
                    ? null
                    : Text(
                        '${app.tr('New time, was')} ${trip['boarding_local_time']}',
                        style: text.labelSmall!.copyWith(color: p.warning),
                      ),
              ),
              Expanded(
                child: Column(
                  children: [
                    const SizedBox(height: 4),
                    Text(formatDuration(trip['duration_minutes']), style: text.labelSmall),
                    Icon(Icons.arrow_right_alt, color: p.mutedText),
                  ],
                ),
              ),
              stop(
                '${trip['arrival_local_time']}',
                trip['to_station_code'],
                end: true,
                extra: trip['arrival_local_date'] == trip['pickup_local_date']
                    ? null
                    : Text('${trip['arrival_local_date']}', style: text.labelSmall!.copyWith(color: p.info)),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.place_outlined, size: 16, color: p.primary),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  '${trip['from_boarding_address'] ?? ''} · ${trip['pickup_local_date']}',
                  style: text.bodySmall,
                ),
              ),
            ],
          ),
          const Divider(height: 24),
          Text(app.tr('Starting Fare / Seat'), style: text.labelSmall!.copyWith(color: p.mutedText)),
          Text(formatDualMoney(trip['starting_fare'], rate), style: text.titleMedium),
          const SizedBox(height: 10),
          AppButton(
            wide: true,
            kind: picking && !picked ? ButtonKind.outline : ButtonKind.primary,
            icon: picked ? Icons.check : Icons.directions_bus_outlined,
            onPressed: onSale && enough ? onChoose : null,
            label: !onSale
                ? app.tr('Sales Paused')
                : !enough
                ? app.tr('Not Enough Seats')
                : !picking
                ? app.tr('Choose Seats')
                : picked
                ? app.tr('Chosen')
                : app.tr('Choose This Bus'),
          ),
        ],
      ),
    );
  }
}
