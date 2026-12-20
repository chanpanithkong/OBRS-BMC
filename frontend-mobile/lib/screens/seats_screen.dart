import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';
import 'price_screen.dart';

final _stateNames = {
  'free': tx('Free'),
  'held': tx('Held'),
  'sold': tx('Sold'),
  'blocked': tx('Blocked'),
};

Tone _stateTone(Object? state) => switch (state) {
  'free' => Tone.success,
  'held' => Tone.warning,
  'sold' => Tone.danger,
  _ => Tone.neutral,
};

class SeatsScreen extends StatefulWidget {
  const SeatsScreen({
    super.key,
    required this.trip,
    required this.travelers,
    this.returnTrip,
    this.outbound,
    this.promoCode = '',
  });

  final TripChoice trip;
  final int travelers;

  /// The bus back, when its seats come after these.
  final TripChoice? returnTrip;

  /// The seats already chosen for the way out, when these are for the way back.
  final CartLeg? outbound;
  final String promoCode;

  @override
  State<SeatsScreen> createState() => _SeatsScreenState();
}

class _SeatsScreenState extends State<SeatsScreen> with AppAccess {
  Json? _availability;
  bool _failed = false;
  bool _asList = false;

  /// In the order they were tapped.
  final List<String> _chosen = [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _failed = false);
    try {
      final res = await api.get(
        '/trips/${widget.trip.tripId}/availability',
        auth: false,
        query: {'from_call_id': widget.trip.fromCallId, 'to_call_id': widget.trip.toCallId},
      );
      if (!mounted) return;
      setState(() {
        _availability = res;
        final free = {
          for (final s in jsonList(res['seat_list']))
            if (s['selectable'] == true) s['seat_id'],
        };
        _chosen.removeWhere((id) => !free.contains(id));
      });
    } on ApiException {
      if (mounted) setState(() => _failed = true);
    }
  }

  void _toggle(Json seat) {
    final id = '${seat['seat_id']}';
    setState(() {
      if (_chosen.remove(id)) return;
      // With all seats chosen, a new tap replaces the first one
      if (_chosen.length >= widget.travelers) _chosen.removeAt(0);
      _chosen.add(id);
    });
  }

  void _continue(List<Json> seats) {
    final leg = CartLeg(
      trip: TripChoice(
        tripId: widget.trip.tripId,
        fromCallId: '${_availability!['from_call_id'] ?? widget.trip.fromCallId}',
        toCallId: '${_availability!['to_call_id'] ?? widget.trip.toCallId}',
        date: widget.trip.date,
        serviceCode: widget.trip.serviceCode,
        origin: widget.trip.origin,
        destination: widget.trip.destination,
      ),
      layoutRevision: toNumber(_availability!['layout_revision'] ?? 1).round(),
      seats: seats.map(SeatPick.fromJson).toList(),
    );
    Navigator.push(
      context,
      MaterialPageRoute<void>(
        builder: (_) => widget.returnTrip != null
            ? SeatsScreen(
                trip: widget.returnTrip!,
                travelers: widget.travelers,
                outbound: leg,
                promoCode: widget.promoCode,
              )
            : PriceScreen(
                cart: Cart(legs: [?widget.outbound, leg], promoCode: widget.promoCode),
              ),
      ),
    ).then((_) {
      // Somebody else may have taken a seat meanwhile
      if (mounted) _load();
    });
  }

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final trip = widget.trip;
    final data = _availability;
    final seats = jsonList(data?['seat_list']);
    final selected = seats.where((s) => _chosen.contains('${s['seat_id']}')).toList();
    final currency = '${data?['currency'] ?? 'USD'}';
    final fares = data?['fares'] as Json? ?? const {};
    final total = selected.fold<double>(0, (sum, s) => sum + toNumber(s['fare']));

    return PageFrame(
      title: widget.returnTrip != null
          ? tr('Choose Outbound Seats')
          : widget.outbound != null
          ? tr('Choose Return Seats')
          : tr('Choose Your Seats'),
      subtitle: tr('Tap a free seat on the map to choose it'),
      step: 1,
      onRefresh: _load,
      bottom: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text('${tr('Selected Seats')} (${selected.length} / ${widget.travelers})', style: text.bodySmall),
                Text(
                  selected.isEmpty
                      ? tr('None selected yet')
                      : '${selected.map((s) => s['seat_label']).join(', ')} · ${formatMoney(total, currency)}',
                  style: text.titleSmall,
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          AppButton(
            label: widget.returnTrip != null ? tr('Next: Return Seats') : tr('Continue'),
            onPressed: selected.length == widget.travelers ? () => _continue(selected) : null,
          ),
        ],
      ),
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: p.accent.withValues(alpha: 0.5),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: p.primary.withValues(alpha: 0.2)),
          ),
          child: Wrap(
            spacing: 10,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              StatusBadge(trip.serviceCode, tone: Tone.primary),
              Text('${trip.origin} → ${trip.destination}', style: text.titleSmall),
              Text(trip.date, style: text.bodySmall),
            ],
          ),
        ),
        if (_failed)
          Notice(
            tr('The seats could not be loaded. Go back and choose the bus again.'),
            child: AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _load),
          )
        else if (data == null)
          const LoadingCards(count: 1, height: 420)
        else ...[
          Segmented(
            value: _asList,
            options: [(false, tr('Seat Map')), (true, tr('Seat List'))],
            onChanged: (v) => setState(() => _asList = v),
          ),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              StatusBadge(tr('Free'), tone: Tone.success, dot: true),
              StatusBadge(tr('Selected'), tone: Tone.primary, dot: true),
              StatusBadge(tr('Held'), tone: Tone.warning, dot: true),
              StatusBadge(tr('Sold'), tone: Tone.danger, dot: true),
              StatusBadge(tr('Blocked'), dot: true),
            ],
          ),
          if (fares.isNotEmpty)
            Text(
              fares.entries.map((e) => '${tr(seatClassName(e.key))}: ${formatMoney(e.value, currency)}').join('   '),
              style: text.titleSmall,
            ),
          if (_asList) _list(seats, currency) else _map(jsonList(data['seat_grid']), fares, currency),
        ],
      ],
    );
  }

  Widget _map(List<Json> cells, Json fares, String currency) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    // Both decks use row numbers from 1, so the deck belongs to the group
    final rows = <(int, int), List<Json>>{};
    for (final cell in cells) {
      rows.putIfAbsent((toNumber(cell['deck'] ?? 1).round(), toNumber(cell['row_no']).round()), () => []).add(cell);
    }
    final keys = rows.keys.toList()..sort((a, b) => a.$1 != b.$1 ? a.$1 - b.$1 : a.$2 - b.$2);
    final twoDecks = keys.isNotEmpty && keys.first.$1 != keys.last.$1;
    var columns = 5;
    for (final cell in cells) {
      columns = columns < toNumber(cell['col_no']) ? toNumber(cell['col_no']).round() : columns;
    }

    Widget seat(Json cell) {
      if (cell['kind'] != 'seat') {
        return SizedBox(
          height: 46,
          child: cell['kind'] == 'driver'
              ? Center(
                  child: Tooltip(
                    message: tr('Driver'),
                    child: Icon(Icons.trip_origin, color: p.mutedText, semanticLabel: tr('Driver')),
                  ),
                )
              : null,
        );
      }
      final id = '${cell['seat_id']}';
      final chosen = _chosen.contains(id);
      final free = cell['selectable'] == true;
      // Free but without a price cannot be bought
      final tone = free ? Tone.success : (cell['state'] == 'free' ? Tone.neutral : _stateTone(cell['state']));
      final seatClass = '${cell['seat_class']}';
      final fg = chosen ? Colors.white : p.fg(tone);
      return Semantics(
        button: true,
        selected: chosen,
        enabled: free,
        label:
            '${tr('Seat')} ${cell['seat_label']}, ${tr(_stateNames[cell['state']] ?? '')}, '
            '${tr(seatClassName(seatClass))}${fares[seatClass] == null ? '' : ', ${formatMoney(fares[seatClass], currency)}'}',
        excludeSemantics: true,
        child: Opacity(
          opacity: free || chosen ? 1 : 0.55,
          child: Material(
            color: chosen ? p.primary : p.soft(tone),
            shape: RoundedRectangleBorder(
              side: BorderSide(color: chosen ? p.primary : fg.withValues(alpha: 0.35)),
              borderRadius: BorderRadius.circular(10),
            ),
            clipBehavior: Clip.antiAlias,
            child: InkWell(
              key: ValueKey('seat-${cell['seat_label']}'),
              onTap: free ? () => _toggle(cell) : null,
              child: SizedBox(
                height: 46,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Text('${cell['seat_label']}', style: text.labelMedium!.copyWith(color: fg, height: 1.2)),
                      Text(
                        seatClass.length > 3 ? seatClass.substring(0, 3) : seatClass,
                        style: text.labelSmall!.copyWith(color: fg, fontSize: 9, height: 1.2),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      );
    }

    return Section(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 340),
          child: Column(
            children: [
              for (final (i, key) in keys.indexed) ...[
                if (twoDecks && (i == 0 || keys[i - 1].$1 != key.$1))
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    child: Text('${tr('Deck')} ${key.$1}', style: text.titleSmall),
                  ),
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(
                    children: [
                      for (var col = 1; col <= columns; col++)
                        Expanded(
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 4),
                            child: switch (rows[key]!
                                .where((c) => toNumber(c['col_no']).round() == col)
                                .firstOrNull) {
                              final Json cell => seat(cell),
                              null => const SizedBox(height: 46),
                            },
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  /// The same seats as text, for people who do not use the map.
  Widget _list(List<Json> seats, String currency) {
    final text = Theme.of(context).textTheme;
    return Column(
      children: [
        for (final seat in seats)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: ChoiceCard(
              selected: _chosen.contains('${seat['seat_id']}'),
              onTap: seat['selectable'] == true ? () => _toggle(seat) : null,
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${tr('Seat')} ${seat['seat_label']} · ${tr(seatClassName('${seat['seat_class']}'))}'
                          '${seat['fare'] == null ? '' : ' · ${formatMoney(seat['fare'], currency)}'}',
                          style: text.titleSmall,
                        ),
                        Text(
                          [
                            '${tr('Deck')} ${seat['deck']}, ${tr('Row')} ${seat['row_no']}',
                            for (final f in seat['accessibility_features'] as List? ?? const [])
                              app.trStatus('$f'.toLowerCase()),
                          ].join(' · '),
                          style: text.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  _chosen.contains('${seat['seat_id']}')
                      ? StatusBadge(tr('Selected'), tone: Tone.primary)
                      : StatusBadge(
                          tr(_stateNames[seat['state']] ?? '${seat['state']}'),
                          tone: _stateTone(seat['state']),
                        ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}
