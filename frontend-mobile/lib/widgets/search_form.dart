import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/format.dart';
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
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Segmented(
          value: roundTrip,
          options: [(false, tr('One-Way')), (true, tr('Round-Trip'))],
          onChanged: (v) => setState(() => _returnDate = v ? (roundTrip ? _returnDate : addDays(_date, 2)) : ''),
        ),
        const SizedBox(height: 14),
        Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: Column(
                children: [
                  SelectField(
                    label: tr('Departing From'),
                    icon: Icons.near_me_outlined,
                    value: _origin,
                    choices: _stations,
                    onChanged: (v) => setState(() => _origin = v),
                  ),
                  const SizedBox(height: 12),
                  SelectField(
                    label: tr('Going To'),
                    icon: Icons.place_outlined,
                    value: _destination,
                    choices: _stations,
                    onChanged: (v) => setState(() => _destination = v),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Padding(
              padding: const EdgeInsets.only(bottom: 34),
              child: IconButton.outlined(
                tooltip: tr('Swap stations'),
                icon: const Icon(Icons.swap_vert),
                onPressed: () => setState(() {
                  final from = _origin;
                  _origin = _destination;
                  _destination = from;
                }),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: DateField(
                label: tr('Departure Date'),
                icon: Icons.calendar_month_outlined,
                value: _date,
                firstDate: localDate(),
                onChanged: (v) => setState(() {
                  _date = v;
                  if (roundTrip && _returnDate.compareTo(v) < 0) _returnDate = v;
                }),
              ),
            ),
            if (roundTrip) ...[
              const SizedBox(width: 12),
              Expanded(
                child: DateField(
                  label: tr('Return Date'),
                  icon: Icons.calendar_month_outlined,
                  value: _returnDate,
                  firstDate: _date,
                  onChanged: (v) => setState(() => _returnDate = v),
                  onClear: () => setState(() => _returnDate = ''),
                ),
              ),
            ],
          ],
        ),
        const SizedBox(height: 12),
        SelectField(
          label: tr('Travelers'),
          icon: Icons.group_outlined,
          value: '$_travelers',
          choices: [
            for (final (i, label) in [
              tr('1 Traveler'),
              tr('2 Travelers'),
              tr('3 Travelers'),
              tr('4 Travelers'),
              tr('5 Travelers'),
            ].indexed)
              (value: '${i + 1}', label: label),
          ],
          onChanged: (v) => setState(() => _travelers = int.parse(v)),
        ),
        const SizedBox(height: 16),
        AppButton(
          label: widget.busy ? tr('Searching...') : tr('Search Buses'),
          icon: Icons.search,
          kind: ButtonKind.brand,
          wide: true,
          busy: widget.busy,
          onPressed: _submit,
        ),
      ],
    );
  }
}
