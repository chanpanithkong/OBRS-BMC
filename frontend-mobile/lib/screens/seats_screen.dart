import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/ticket_shape.dart';
import '../widgets/ui.dart';
import 'price_screen.dart';

final _stateNames = {'free': tx('Free'), 'held': tx('Held'), 'sold': tx('Sold'), 'blocked': tx('Blocked')};

Tone _stateTone(Object? state) => switch (state) {
  'free' => Tone.success,
  'held' => Tone.warning,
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
        TripHeader(trip: trip),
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
          if (fares.isNotEmpty)
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final e in fares.entries)
                  StatusBadge('${tr(seatClassName(e.key))} · ${formatMoney(e.value, currency)}', tone: Tone.primary),
              ],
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

    // Free but without a price cannot be bought
    String lookOf(Json cell) => _chosen.contains('${cell['seat_id']}')
        ? 'selected'
        : cell['selectable'] == true
        ? 'free'
        : cell['state'] == 'free'
        ? 'blocked'
        : '${cell['state']}';

    Widget seat(Json cell) {
      if (cell['kind'] != 'seat') {
        return SizedBox(
          height: 50,
          child: cell['kind'] == 'driver'
              ? Center(
                  child: Tooltip(
                    message: tr('Driver'),
                    child: Icon(Icons.trip_origin_rounded, size: 28, color: p.mutedText, semanticLabel: tr('Driver')),
                  ),
                )
              : null,
        );
      }
      final look = lookOf(cell);
      final free = cell['selectable'] == true;
      final seatClass = '${cell['seat_class']}';
      return Semantics(
        button: true,
        selected: look == 'selected',
        enabled: free,
        label:
            '${tr('Seat')} ${cell['seat_label']}, ${tr(_stateNames[cell['state']] ?? '')}, '
            '${tr(seatClassName(seatClass))}${fares[seatClass] == null ? '' : ', ${formatMoney(fares[seatClass], currency)}'}',
        excludeSemantics: true,
        child: _SeatShape(
          key: ValueKey('seat-${cell['seat_label']}'),
          look: look,
          label: '${cell['seat_label']}',
          note: seatClass == 'STANDARD' ? null : seatClass,
          onTap: free ? () => _toggle(cell) : null,
        ),
      );
    }

    return SizedBox(
      width: double.infinity,
      child: Column(
        children: [
          Wrap(
            spacing: 14,
            runSpacing: 8,
            alignment: WrapAlignment.center,
            children: [
              for (final look in ['free', 'selected', 'held', 'sold', 'blocked'])
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SizedBox(width: 22, child: _SeatShape(look: look, height: 22)),
                    const SizedBox(width: 6),
                    Text(
                      look == 'selected' ? tr('Selected') : tr(_stateNames[look]!),
                      style: text.labelSmall!.copyWith(color: p.mutedText),
                    ),
                  ],
                ),
            ],
          ),
          const SizedBox(height: 16),
          // The bus from above: round at the front, with the windscreen
          Container(
            constraints: const BoxConstraints(maxWidth: 350),
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
            decoration: p.surface().copyWith(
              borderRadius: const BorderRadius.vertical(top: Radius.circular(64), bottom: Radius.circular(26)),
            ),
            child: Column(
              children: [
                Container(
                  width: 150,
                  height: 12,
                  margin: const EdgeInsets.only(bottom: 14),
                  decoration: BoxDecoration(
                    color: p.muted,
                    borderRadius: const BorderRadius.vertical(top: Radius.circular(12), bottom: Radius.circular(4)),
                  ),
                ),
                for (final (i, key) in keys.indexed) ...[
                  if (twoDecks && (i == 0 || keys[i - 1].$1 != key.$1))
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      child: Text('${tr('Deck')} ${key.$1}', style: text.titleSmall),
                    ),
                  Padding(
                    padding: const EdgeInsets.only(bottom: 9),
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
                                null => const SizedBox(height: 50),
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
        ],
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

/// One seat from above, with its backrest. Also used small, without a label, to explain the colours.
class _SeatShape extends StatelessWidget {
  const _SeatShape({super.key, required this.look, this.label, this.note, this.onTap, this.height = 50});

  /// free, selected, held, sold or blocked.
  final String look;
  final String? label;
  final String? note;
  final VoidCallback? onTap;
  final double height;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final (Color fill, Color fg, Color edge) = switch (look) {
      'selected' => (Palette.brand, Colors.white, Palette.brand),
      'free' => (p.successSoft, p.success, p.success.withValues(alpha: 0.45)),
      'held' => (p.warningSoft, p.warning, p.warning.withValues(alpha: 0.35)),
      'sold' => (p.border, p.mutedText, p.border),
      _ => (p.card, p.mutedText, p.border),
    };
    final shape = RoundedRectangleBorder(
      side: BorderSide(color: edge, width: 1.2),
      borderRadius: BorderRadius.vertical(top: Radius.circular(height * 0.26), bottom: Radius.circular(height * 0.18)),
    );
    return Material(
      color: fill,
      shape: shape,
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: SizedBox(
          height: height,
          child: label == null
              ? (look == 'sold' ? Icon(Icons.close_rounded, size: 14, color: fg) : null)
              : Column(
                  children: [
                    Expanded(
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(3, 4, 3, 0),
                        child: FittedBox(
                          fit: BoxFit.scaleDown,
                          child: look == 'sold'
                              ? Icon(Icons.close_rounded, size: 18, color: fg)
                              : Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text(label!, style: text.titleSmall!.copyWith(color: fg, height: 1.15)),
                                    if (note != null)
                                      Text(
                                        note!,
                                        style: text.labelSmall!.copyWith(color: fg, fontSize: 9.5, height: 1.1),
                                      ),
                                  ],
                                ),
                        ),
                      ),
                    ),
                    // The backrest
                    Container(
                      width: 22,
                      height: 4,
                      margin: const EdgeInsets.only(bottom: 5),
                      decoration: BoxDecoration(
                        color: fg.withValues(alpha: 0.35),
                        borderRadius: BorderRadius.circular(2),
                      ),
                    ),
                  ],
                ),
        ),
      ),
    );
  }
}
