import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import 'ui.dart';

/// From, to, dates and travelers. Used on the home page and on the search page.
class SearchForm extends StatefulWidget {
  const SearchForm({super.key, this.initial, required this.onSearch, this.busy = false});

  final SearchRequest? initial;
  final ValueChanged<SearchRequest> onSearch;
  final bool busy;

  @override
  State<SearchForm> createState() => _SearchFormState();
}

class _SearchFormState extends State<SearchForm> with AppAccess {
  late String _origin = widget.initial?.origin ?? 'PP';
  late String _destination = widget.initial?.destination ?? 'SR';
  late String _date = widget.initial?.date ?? localDate(1);
  late String _returnDate = widget.initial?.returnDate ?? '';
  late int _travelers = widget.initial?.travelers ?? 1;

  @override
  void initState() {
    super.initState();
    app.loadStations();
  }

  List<Choice> get _stations => [
    for (final s in app.stations)
      (value: '${s['code']}', label: '${app.place(s['display_name'], s['display_name_km'])} (${s['code']})'),
  ];

  void _submit() => widget.onSearch(
    SearchRequest(
      origin: _origin,
      destination: _destination,
      date: _date,
      returnDate: _returnDate,
      travelers: _travelers,
      promoCode: widget.initial?.promoCode ?? '',
    ),
  );

  @override
  Widget build(BuildContext context) {
    final roundTrip = _returnDate.isNotEmpty;
    final p = context.colors;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Segmented(
          value: roundTrip,
          options: [(false, tr('One-Way')), (true, tr('Round-Trip'))],
          onChanged: (v) => setState(() => _returnDate = v ? (roundTrip ? _returnDate : addDays(_date, 2)) : ''),
        ),
        const SizedBox(height: 14),
        Stack(
          alignment: Alignment.centerRight,
          children: [
            Material(
              color: p.muted,
              borderRadius: BorderRadius.circular(16),
              clipBehavior: Clip.antiAlias,
              child: Column(
                children: [
                  for (final (i, (label, icon, value, pick)) in [
                    (tr('Departing From'), Icons.trip_origin_rounded, _origin, (String v) => _origin = v),
                    (tr('Going To'), Icons.location_on_rounded, _destination, (String v) => _destination = v),
                  ].indexed) ...[
                    if (i > 0) const Divider(indent: 46, endIndent: 64),
                    Padding(
                      padding: const EdgeInsets.only(right: 52),
                      child: SelectField(
                        label: label,
                        icon: icon,
                        value: value,
                        choices: _stations,
                        flat: true,
                        onChanged: (v) => setState(() => pick(v)),
                      ),
                    ),
                  ],
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: IconButton(
                tooltip: tr('Swap stations'),
                style: IconButton.styleFrom(
                  fixedSize: const Size.square(46),
                  backgroundColor: p.card,
                  foregroundColor: p.primary,
                  shadowColor: const Color(0x3310172A),
                  elevation: 3,
                ),
                icon: const Icon(Icons.swap_vert_rounded),
                onPressed: () => setState(() {
                  final from = _origin;
                  _origin = _destination;
                  _destination = from;
                }),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: DateField(
                label: tr('Departure Date'),
                icon: Icons.calendar_month_rounded,
                value: _date,
                firstDate: localDate(),
                onChanged: (v) => setState(() {
                  _date = v;
                  if (roundTrip && _returnDate.compareTo(v) < 0) _returnDate = v;
                }),
              ),
            ),
            if (roundTrip) ...[
              const SizedBox(width: 10),
              Expanded(
                child: DateField(
                  label: tr('Return Date'),
                  icon: Icons.event_repeat_rounded,
                  value: _returnDate,
                  firstDate: _date,
                  onChanged: (v) => setState(() => _returnDate = v),
                ),
              ),
            ],
          ],
        ),
        const SizedBox(height: 10),
        _TravelerCount(value: _travelers, onChanged: (v) => setState(() => _travelers = v)),
        const SizedBox(height: 16),
        AppButton(
          label: widget.busy ? tr('Searching...') : tr('Search Buses'),
          icon: Icons.search_rounded,
          wide: true,
          busy: widget.busy,
          onPressed: _submit,
        ),
      ],
    );
  }
}

/// One to five travelers, with a minus and a plus button.
class _TravelerCount extends StatelessWidget {
  const _TravelerCount({required this.value, required this.onChanged});

  final int value;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    Widget button(IconData icon, String label, int next) => IconButton(
      tooltip: label,
      style: IconButton.styleFrom(
        fixedSize: const Size.square(42),
        backgroundColor: p.card,
        foregroundColor: p.primary,
        disabledForegroundColor: p.mutedText.withValues(alpha: 0.5),
      ),
      icon: Icon(icon, size: 20),
      onPressed: next < 1 || next > 5 ? null : () => onChanged(next),
    );
    return Container(
      constraints: const BoxConstraints(minHeight: 62),
      padding: const EdgeInsets.fromLTRB(14, 6, 8, 6),
      decoration: BoxDecoration(color: p.muted, borderRadius: BorderRadius.circular(16)),
      child: Row(
        children: [
          Icon(Icons.group_rounded, size: 20, color: p.primary),
          const SizedBox(width: 12),
          Expanded(
            child: Text(context.tr('Travelers'), style: text.labelMedium!.copyWith(color: p.mutedText)),
          ),
          button(Icons.remove_rounded, context.tr('Fewer travelers'), value - 1),
          SizedBox(
            width: 34,
            child: Semantics(
              liveRegion: true,
              child: Text('$value', textAlign: TextAlign.center, style: text.titleMedium),
            ),
          ),
          button(Icons.add_rounded, context.tr('More travelers'), value + 1),
        ],
      ),
    );
  }
}
