import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/search_form.dart';
import '../widgets/ui.dart';
import 'seats_screen.dart';

/// What the website shows for each place. Others get a plain colour and their address.
final _places = {
  'SR': (
    tag: tx('Most Popular'),
    text: tx('Angkor Wat & Cultural Heritage'),
    image: 'assets/images/dest-siem-reap.jpg',
    color: const Color(0xFF451A03),
  ),
  'KPT': (
    tag: tx('Scenic Escape'),
    text: tx('Riverside Sunsets & Bokor Views'),
    image: 'assets/images/dest-kampot.jpg',
    color: const Color(0xFF042F2E),
  ),
  'SHV': (
    tag: tx('Coastal Pier'),
    text: tx('Expressway Direct · Coastal Piers'),
    image: null,
    color: const Color(0xFF082F49),
  ),
  'BTB': (
    tag: tx('Heritage'),
    text: tx('Colonial Riverfront & Countryside'),
    image: null,
    color: const Color(0xFF1C1917),
  ),
  'KPC': (tag: tx('Mekong Route'), text: tx('Mekong Riverside Gateway'), image: null, color: const Color(0xFF022C22)),
  'PPT': (
    tag: tx('Border Express'),
    text: tx('Western Border Express Corridor'),
    image: null,
    color: const Color(0xFF1E1B4B),
  ),
};

final _reasons = [
  (Icons.verified_user_outlined, tx('Passenger Insurance')),
  (Icons.airline_seat_recline_extra, tx('VIP Reclining Seats')),
  (Icons.qr_code_2, tx('Instant KHQR & E-Ticket')),
  (Icons.usb, tx('Power & USB Charger')),
  (Icons.ac_unit, tx('Air Conditioned Fleet')),
  (Icons.headset_mic_outlined, tx('24/7 Customer Service')),
];

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with AppAccess {
  Json? _storefront;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final res = await api.get('/public/storefront', auth: false);
      if (!mounted) return;
      setState(() {
        _storefront = res;
        _failed = false;
      });
      if (app.operator == null) app.setOperator(res['operator'] as Json?);
      await app.loadStations();
    } on ApiException {
      if (mounted) setState(() => _failed = true);
    }
  }

  /// "Siem Reap Angkor Terminal" is just "Siem Reap" to a traveler.
  String _place(Object? name, Object? nameKm) => app.place(
    '${name ?? ''}'
        .replaceFirst(
          RegExp(
            r'\s+(Central|Angkor|Express|Bus|Riverside|Coastal)?\s*(Terminal|Station|Depot)$',
            caseSensitive: false,
          ),
          '',
        )
        .trim(),
    nameKm,
  );

  void _search(Object? origin, Object? destination, {String promo = ''}) => app.search(
    SearchRequest(origin: '$origin', destination: '$destination', date: localDate(1), promoCode: promo),
  );

  void _openDeal(Json deal) {
    final promo = '${deal['promo_code'] ?? ''}';
    final trip = TripChoice.fromDeal(deal);
    if (trip == null) return _search(deal['origin_code'], deal['dest_code'], promo: promo);
    Navigator.push(
      context,
      MaterialPageRoute<void>(
        builder: (_) => SeatsScreen(trip: trip, travelers: 1, promoCode: promo),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final store = _storefront;
    final deals = jsonList(store?['flash_deals']);
    final places = jsonList(store?['trending_destinations']);
    final routes = jsonList(store?['corridors']);
    final operator = store?['operator'] as Json? ?? const {};
    final rate = operator['exchange_rate_khr'] == null ? 4000 : toNumber(operator['exchange_rate_khr']);

    return PageFrame(
      onRefresh: _load,
      children: [
        const _Hero(),
        Section(child: SearchForm(onSearch: app.search)),
        if (_failed)
          Notice(
            tr(ApiClient.noConnection),
            child: AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _load),
          )
        else if (store == null)
          const LoadingCards(height: 160),
        if (deals.isNotEmpty) ...[
          _Heading(tr('Flash Sale'), tr('Limited promotional fares on daily express departures.')),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            clipBehavior: Clip.none,
            child: IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [for (final deal in deals) _deal(deal, rate)],
              ),
            ),
          ),
        ],
        if (places.isNotEmpty) ...[
          _Heading(
            tr('Explore Trending Places'),
            tr('Click any destination to view live departures and available seats.'),
          ),
          for (final place in places) _destination(place),
        ],
        for (final (title, crossBorder) in [
          (tr('Domestic Routes — Cambodia'), false),
          (tr('Regional & Cross-Border Routes'), true),
        ])
          if (routes.any((r) => (r['is_cross_border'] == true) == crossBorder))
            Section(
              title: title,
              child: Column(
                children: [
                  for (final r in routes.where((r) => (r['is_cross_border'] == true) == crossBorder))
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(
                        '${_place(r['origin_name'], r['origin_name_km'])} → '
                        '${_place(r['dest_name'], r['dest_name_km'])}',
                        style: text.titleSmall,
                      ),
                      subtitle: Text(
                        '${formatDuration(r['duration_minutes'])} · ${formatMoney(r['starting_fare_usd'])}',
                        style: text.bodySmall,
                      ),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => _search(r['origin_code'], r['dest_code']),
                    ),
                ],
              ),
            ),
        Section(
          title: tr('Why Travel With Us'),
          child: Column(
            children: [
              for (final (icon, label) in _reasons)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 7),
                  child: Row(
                    children: [
                      Icon(icon, size: 21, color: Palette.brand),
                      const SizedBox(width: 12),
                      Expanded(child: Text(tr(label), style: text.titleSmall)),
                    ],
                  ),
                ),
            ],
          ),
        ),
        if (operator['phone'] != null || operator['email'] != null)
          Section(
            title: tr('Contact Us'),
            child: Column(
              children: [
                if (operator['phone'] != null)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.phone_outlined, color: Palette.brand),
                    title: Text('${operator['phone']}', style: text.titleSmall),
                    onTap: () => launchUrl(
                      Uri(scheme: 'tel', path: '${operator['phone']}'.replaceAll(RegExp(r'[^\d+]'), '')),
                    ),
                  ),
                if (operator['email'] != null)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.mail_outline, color: Palette.brand),
                    title: Text('${operator['email']}', style: text.titleSmall),
                    onTap: () => launchUrl(Uri(scheme: 'mailto', path: '${operator['email']}')),
                  ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _deal(Json deal, num rate) {
    final text = Theme.of(context).textTheme;
    final p = context.colors;
    final sale = toNumber(deal['sale_usd']);
    final before = toNumber(deal['orig_usd']);
    return Container(
      width: 260,
      margin: const EdgeInsets.only(right: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: p.card,
        border: Border.all(color: p.border),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              StatusBadge('${deal['origin_code']} → ${deal['dest_code']}'),
              const Spacer(),
              const Icon(Icons.schedule, size: 15, color: Palette.brand),
              const SizedBox(width: 4),
              Text('${deal['departure_local_time'] ?? ''}', style: text.labelMedium),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            '${_place(deal['origin_name'], deal['origin_name_km'])} → ${_place(deal['dest_name'], deal['dest_name_km'])}',
            style: text.titleSmall,
          ),
          Text(
            [
              if (deal['promo_code'] != null) '${tr('Promo Code')}: ${deal['promo_code']}',
              if (deal['pickup_date'] != null) '${deal['pickup_date']}',
            ].join(' · '),
            style: text.bodySmall,
          ),
          const Spacer(),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(formatMoney(sale), style: text.titleLarge!.copyWith(color: Palette.brand)),
              if (before > sale)
                Text(
                  formatMoney(before),
                  style: text.bodySmall!.copyWith(decoration: TextDecoration.lineThrough),
                ),
              Text(formatMoney(sale * rate, 'KHR'), style: text.bodySmall),
            ],
          ),
          const SizedBox(height: 10),
          AppButton(
            label: tr('Book Now'),
            small: true,
            wide: true,
            kind: ButtonKind.brand,
            onPressed: () => _openDeal(deal),
          ),
        ],
      ),
    );
  }

  Widget _destination(Json dest) {
    final text = Theme.of(context).textTheme;
    final media = _places[dest['dest_code']];
    final white = text.bodySmall!.copyWith(color: Colors.white);
    return Material(
      color: media?.color ?? Palette.navy,
      borderRadius: BorderRadius.circular(16),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => _search(dest['primary_origin_code'], dest['dest_code']),
        child: Ink(
          decoration: media?.image == null
              ? null
              : BoxDecoration(
                  image: DecorationImage(
                    image: AssetImage(media!.image!),
                    fit: BoxFit.cover,
                    colorFilter: ColorFilter.mode(Colors.black.withValues(alpha: 0.45), BlendMode.darken),
                  ),
                ),
          child: Container(
            constraints: BoxConstraints(minHeight: media?.image == null ? 0 : 180),
            padding: const EdgeInsets.all(16),
            alignment: Alignment.bottomLeft,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${tr(media?.tag ?? (dest['is_cross_border'] == true ? tx('Cross-Border') : tx('Popular Route')))} · '
                  '${dest['primary_origin_code']} → ${dest['dest_code']}',
                  style: text.labelSmall!.copyWith(color: const Color(0xFFFDBA74)),
                ),
                Text(
                  _place(dest['display_name'], dest['display_name_km']),
                  style: text.titleLarge!.copyWith(color: Colors.white),
                ),
                Text(media == null ? '${dest['boarding_address'] ?? ''}' : tr(media.text), style: white),
                const SizedBox(height: 4),
                Text(
                  '${formatDuration(dest['duration_minutes'])} · ${tr('From')} ${formatMoney(dest['from_usd'])}',
                  style: text.labelMedium!.copyWith(color: Colors.white),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.title, this.subtitle);

  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 8),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(header: true, child: Text(title, style: Theme.of(context).textTheme.titleLarge)),
        Text(subtitle, style: Theme.of(context).textTheme.bodySmall),
      ],
    ),
  );
}

class _Hero extends StatelessWidget {
  const _Hero();

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: const Color(0xFF0B132B),
        borderRadius: BorderRadius.circular(18),
        image: const DecorationImage(
          image: AssetImage('assets/images/dest-siem-reap.jpg'),
          fit: BoxFit.cover,
          opacity: 0.4,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            context.tr("Cambodia's Trusted Intercity Bus Network"),
            style: text.labelSmall!.copyWith(color: const Color(0xFFFDBA74)),
          ),
          const SizedBox(height: 8),
          Text(
            context.tr('Travel Across Cambodia in Comfort & Safety'),
            style: text.headlineSmall!.copyWith(color: Colors.white),
          ),
          const SizedBox(height: 8),
          Text(
            context.tr(
              'Instant seat selection, real-time schedules, KHQR & card payments, and digital QR boarding passes.',
            ),
            style: text.bodySmall!.copyWith(color: const Color(0xFFE2E8F0)),
          ),
        ],
      ),
    );
  }
}
