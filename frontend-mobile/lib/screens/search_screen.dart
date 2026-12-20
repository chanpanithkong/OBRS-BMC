import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/search_form.dart';
import '../widgets/ticket_shape.dart';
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

  /// The form is folded into one line once a search has started.
  bool _editing = false;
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
      _editing = problem.isNotEmpty;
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
        : '${friendlyDate(context, '${t['pickup_local_date']}')} · ${t['boarding_local_time']}';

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
                  icon: Icons.arrow_forward_rounded,
                  onPressed: () => _openSeats(outbound, back),
                ),
              ],
            )
          : null,
      children: [
        if (shown == null || _editing)
          Section(
            child: SearchForm(initial: shown ?? widget.request, busy: _loading, onSearch: _search),
          )
        else ...[
          _Summary(request: shown, onEdit: () => setState(() => _editing = true)),
          _DayStrip(
            date: shown.date,
            onPick: (day) => _search(
              SearchRequest(
                origin: shown.origin,
                destination: shown.destination,
                date: day,
                returnDate: _roundTrip && shown.returnDate.compareTo(day) < 0 ? day : shown.returnDate,
                travelers: shown.travelers,
                promoCode: shown.promoCode,
              ),
            ),
          ),
        ],
        if (_loading)
          const LoadingCards()
        else if (_problem.isNotEmpty)
          Notice(
            _problem,
            child: _editing || shown == null
                ? null
                : AppButton(
                    label: tr('Try Again'),
                    small: true,
                    kind: ButtonKind.outline,
                    onPressed: () => _search(shown),
                  ),
          )
        else if (shown != null) ...[
          if (_roundTrip)
            Text('${tr('Outbound Departures')} · ${shown.origin} → ${shown.destination}', style: text.titleMedium),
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
              '${tr('Return Departures')} · ${shown.destination} → ${shown.origin} · ${friendlyDate(context, shown.returnDate)}',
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

/// What was searched, in one line. A tap opens the form again.
class _Summary extends StatelessWidget {
  const _Summary({required this.request, required this.onEdit});

  final SearchRequest request;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    String name(String code) {
      final s = app.stations.where((s) => s['code'] == code).firstOrNull;
      return s == null ? code : app.place(s['display_name'], s['display_name_km']);
    }

    return DecoratedBox(
      decoration: p.surface(),
      child: Material(
        type: MaterialType.transparency,
        child: InkWell(
          borderRadius: BorderRadius.circular(22),
          onTap: onEdit,
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                const IconTile(Icons.route_rounded),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${name(request.origin)} → ${name(request.destination)}', style: text.titleSmall),
                      const SizedBox(height: 2),
                      Text(
                        [
                          friendlyDate(context, request.date),
                          if (request.returnDate.isNotEmpty) friendlyDate(context, request.returnDate),
                          '${request.travelers} ${app.tr('Traveler(s)')}',
                        ].join(' · '),
                        style: text.bodySmall,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Tooltip(
                  message: app.tr('Change search'),
                  child: Icon(Icons.tune_rounded, color: p.primary),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The days around the one searched, to look at another day with one tap.
class _DayStrip extends StatelessWidget {
  const _DayStrip({required this.date, required this.onPick});

  final String date;
  final ValueChanged<String> onPick;

  Widget _day(BuildContext context, String day) {
    final p = context.colors;
    final chosen = day == date;
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: Semantics(
        button: true,
        selected: chosen,
        child: Material(
          color: chosen ? Palette.brand : p.card,
          borderRadius: BorderRadius.circular(14),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: chosen ? null : () => onPick(day),
            child: Container(
              constraints: const BoxConstraints(minHeight: 44),
              alignment: Alignment.center,
              padding: const EdgeInsets.symmetric(horizontal: 14),
              child: Text(
                friendlyDate(context, day),
                style: Theme.of(context).textTheme.labelMedium!.copyWith(color: chosen ? Colors.white : p.text),
              ),
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final today = localDate();
    final before = addDays(date, -1);
    final first = before.compareTo(today) < 0 ? today : before;
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      clipBehavior: Clip.none,
      child: Row(children: [for (var i = 0; i < 8; i++) _day(context, addDays(first, i))]),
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

    Widget stop(String time, Object? station, {bool end = false, Widget? extra}) => Expanded(
      flex: 5,
      child: Column(
        crossAxisAlignment: end ? CrossAxisAlignment.end : CrossAxisAlignment.start,
        children: [
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(time, style: text.headlineSmall!.copyWith(fontFeatures: const [FontFeature.tabularFigures()])),
          ),
          Text('$station', style: text.labelMedium!.copyWith(color: p.mutedText)),
          ?extra,
        ],
      ),
    );

    return TicketCard(
      selected: picked,
      top: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: Text('${trip['route_name']}', style: text.titleSmall)),
              const SizedBox(width: 8),
              Text('${trip['service_code']}', style: text.labelSmall!.copyWith(color: p.mutedText)),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              stop('${newTime ?? trip['boarding_local_time']}', trip['from_station_code']),
              Expanded(flex: 6, child: RouteLine(label: formatDuration(trip['duration_minutes']))),
              stop(
                '${trip['arrival_local_time']}',
                trip['to_station_code'],
                end: true,
                extra: trip['arrival_local_date'] == trip['pickup_local_date']
                    ? null
                    : Text(
                        friendlyDate(context, '${trip['arrival_local_date']}'),
                        style: text.labelSmall!.copyWith(color: p.info),
                      ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.location_on_outlined, size: 17, color: p.mutedText),
              const SizedBox(width: 6),
              Expanded(child: Text('${trip['from_boarding_address'] ?? ''}', style: text.bodySmall)),
            ],
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              StatusBadge(
                '$free / ${trip['total_seats']} ${app.tr('Seats Free')}',
                tone: enough ? Tone.success : Tone.warning,
                dot: true,
              ),
              if (newTime != null)
                StatusBadge('${app.tr('New time, was')} ${trip['boarding_local_time']}', tone: Tone.warning),
            ],
          ),
        ],
      ),
      bottom: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(app.tr('Starting Fare / Seat'), style: text.labelSmall!.copyWith(color: p.mutedText)),
                Text(formatMoney(trip['starting_fare']), style: text.titleLarge),
                Text(formatMoney(toNumber(trip['starting_fare']) * rate, 'KHR'), style: text.bodySmall),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Align(
              alignment: Alignment.centerRight,
              child: AppButton(
                kind: picking && !picked ? ButtonKind.secondary : ButtonKind.primary,
                icon: picked ? Icons.check_rounded : null,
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
            ),
          ),
        ],
      ),
    );
  }
}
