import 'package:flutter/services.dart';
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

  void _search(Object? origin, Object? destination, {String promo = ''}) =>
      app.search(SearchRequest(origin: '$origin', destination: '$destination', date: localDate(1), promoCode: promo));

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
      header: _Hero(
        child: Section(child: SearchForm(onSearch: app.search)),
      ),
      children: [
        if (_failed)
          Notice(
            tr(ApiClient.noConnection),
            child: AppButton(label: tr('Try Again'), small: true, kind: ButtonKind.outline, onPressed: _load),
          )
        else if (store == null)
          const LoadingCards(height: 160),
        if (deals.isNotEmpty) ...[
          _Heading(tr('Flash Sale'), tr('Limited promotional fares on daily express departures.')),
          _Carousel([for (final deal in deals) _deal(deal, rate)]),
        ],
        if (places.isNotEmpty) ...[
          _Heading(
            tr('Explore Trending Places'),
            tr('Click any destination to view live departures and available seats.'),
          ),
          _Carousel([for (final place in places) _destination(place)]),
        ],
        for (final (title, crossBorder) in [
          (tr('Domestic Routes — Cambodia'), false),
          (tr('Regional & Cross-Border Routes'), true),
        ])
          if (routes.any((r) => (r['is_cross_border'] == true) == crossBorder))
            Section(
              title: title,
              child: Material(
                type: MaterialType.transparency,
                child: Column(
                  children: [
                    for (final r in routes.where((r) => (r['is_cross_border'] == true) == crossBorder)) _route(r),
                  ],
                ),
              ),
            ),
        Section(
          title: tr('Why Travel With Us'),
          child: LayoutBuilder(
            builder: (context, box) => Wrap(
              spacing: 12,
              runSpacing: 18,
              children: [
                for (final (icon, label) in _reasons)
                  SizedBox(
                    width: (box.maxWidth - 12) / 2,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        IconTile(icon),
                        const SizedBox(height: 8),
                        Text(tr(label), style: text.titleSmall),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
        if (operator['phone'] != null || operator['email'] != null)
          Section(
            title: tr('Contact Us'),
            child: Material(
              type: MaterialType.transparency,
              child: Column(
                children: [
                  if (operator['phone'] != null)
                    _contact(
                      Icons.phone_rounded,
                      '${operator['phone']}',
                      Uri(scheme: 'tel', path: '${operator['phone']}'.replaceAll(RegExp(r'[^\d+]'), '')),
                    ),
                  if (operator['email'] != null)
                    _contact(
                      Icons.mail_rounded,
                      '${operator['email']}',
                      Uri(scheme: 'mailto', path: '${operator['email']}'),
                    ),
                ],
              ),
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
    final off = before > sale ? ((1 - sale / before) * 100).round() : 0;
    return Container(
      width: 270,
      margin: const EdgeInsets.only(right: 14),
      padding: const EdgeInsets.all(18),
      decoration: p.surface(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  [
                    if (deal['pickup_date'] != null) friendlyDate(context, '${deal['pickup_date']}'),
                    '${deal['departure_local_time'] ?? ''}',
                  ].join(' · '),
                  style: text.labelMedium!.copyWith(color: p.mutedText),
                ),
              ),
              if (off > 0)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(color: Palette.brand, borderRadius: BorderRadius.circular(20)),
                  child: Text('-$off%', style: text.labelMedium!.copyWith(color: Colors.white)),
                ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            '${_place(deal['origin_name'], deal['origin_name_km'])} → ${_place(deal['dest_name'], deal['dest_name_km'])}',
            style: text.titleMedium,
          ),
          if (deal['promo_code'] != null) Text('${tr('Promo Code')}: ${deal['promo_code']}', style: text.bodySmall),
          // Gives way when the text turns out a little taller than measured (Khmer and ៛ use other fonts)
          const Expanded(child: SizedBox(height: 14)),
          Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(formatMoney(sale), style: text.headlineSmall!.copyWith(color: p.primary)),
              if (before > sale)
                Text(formatMoney(before), style: text.bodySmall!.copyWith(decoration: TextDecoration.lineThrough)),
              Text(formatMoney(sale * rate, 'KHR'), style: text.bodySmall),
            ],
          ),
          const SizedBox(height: 12),
          AppButton(label: tr('Book Now'), small: true, wide: true, onPressed: () => _openDeal(deal)),
        ],
      ),
    );
  }

  /// A tall picture card. Places without a picture get their colour.
  Widget _destination(Json dest) {
    final text = Theme.of(context).textTheme;
    final media = _places[dest['dest_code']];
    final base = media?.color ?? Palette.navy;
    final picture = media?.image;
    return Container(
      width: 236,
      margin: const EdgeInsets.only(right: 14),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: LinearGradient(
          begin: Alignment.topRight,
          end: Alignment.bottomLeft,
          colors: [Color.lerp(base, Colors.white, 0.28)!, base],
        ),
        image: picture == null ? null : DecorationImage(image: AssetImage(picture), fit: BoxFit.cover),
      ),
      clipBehavior: Clip.antiAlias,
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            stops: const [0.15, 0.75],
            colors: [
              Colors.transparent,
              Colors.black.withValues(alpha: picture == null ? 0.25 : 0.82),
            ],
          ),
        ),
        child: Material(
          type: MaterialType.transparency,
          child: InkWell(
            onTap: () => _search(dest['primary_origin_code'], dest['dest_code']),
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 5),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.45),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(
                      tr(media?.tag ?? (dest['is_cross_border'] == true ? tx('Cross-Border') : tx('Popular Route'))),
                      style: text.labelSmall!.copyWith(color: Colors.white),
                    ),
                  ),
                  // Gives way when the text turns out a little taller than measured (Khmer and ៛ use other fonts)
                  const Expanded(child: SizedBox(height: 110)),
                  Text(
                    _place(dest['display_name'], dest['display_name_km']),
                    style: text.titleLarge!.copyWith(color: Colors.white),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    media == null ? '${dest['boarding_address'] ?? ''}' : tr(media.text),
                    style: text.bodySmall!.copyWith(color: const Color(0xFFE2E8F0)),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${tr('From')} ${formatMoney(dest['from_usd'])}',
                          style: text.titleSmall!.copyWith(color: Palette.glow),
                        ),
                      ),
                      Text(
                        formatDuration(dest['duration_minutes']),
                        style: text.labelMedium!.copyWith(color: Colors.white),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _route(Json r) {
    final text = Theme.of(context).textTheme;
    final p = context.colors;
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: () => _search(r['origin_code'], r['dest_code']),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 9),
        child: Row(
          children: [
            const IconTile(Icons.directions_bus_rounded),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${_place(r['origin_name'], r['origin_name_km'])} → ${_place(r['dest_name'], r['dest_name_km'])}',
                    style: text.titleSmall,
                  ),
                  Text(formatDuration(r['duration_minutes']), style: text.bodySmall),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Text(formatMoney(r['starting_fare_usd']), style: text.titleSmall!.copyWith(color: p.primary)),
            Icon(Icons.chevron_right_rounded, color: p.mutedText),
          ],
        ),
      ),
    );
  }

  Widget _contact(IconData icon, String label, Uri link) => ListTile(
    contentPadding: EdgeInsets.zero,
    leading: IconTile(icon),
    title: Text(label, style: Theme.of(context).textTheme.titleSmall),
    onTap: () => launchUrl(link),
  );
}

/// Cards in a row that slides sideways, all as high as the highest.
class _Carousel extends StatelessWidget {
  const _Carousel(this.cards);

  final List<Widget> cards;

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    scrollDirection: Axis.horizontal,
    clipBehavior: Clip.none,
    child: IntrinsicHeight(
      child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: cards),
    ),
  );
}

class _Heading extends StatelessWidget {
  const _Heading(this.title, this.subtitle);

  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(header: true, child: Text(title, style: Theme.of(context).textTheme.titleLarge)),
        const SizedBox(height: 2),
        Text(subtitle, style: Theme.of(context).textTheme.bodySmall),
      ],
    ),
  );
}

/// The picture at the top of the home page, with the search card lying over its lower edge.
class _Hero extends StatelessWidget {
  const _Hero({required this.child});

  static const _round = BorderRadius.vertical(bottom: Radius.circular(32));

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Stack(
        children: [
          Positioned.fill(
            bottom: 130,
            child: Container(
              decoration: const BoxDecoration(
                borderRadius: _round,
                image: DecorationImage(
                  image: AssetImage('assets/images/dest-siem-reap.jpg'),
                  fit: BoxFit.cover,
                  alignment: Alignment.topCenter,
                ),
              ),
              foregroundDecoration: BoxDecoration(
                borderRadius: _round,
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Palette.navy.withValues(alpha: 0.7), Palette.navy.withValues(alpha: 0.9)],
                ),
              ),
            ),
          ),
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 640),
              child: Padding(
                padding: EdgeInsets.fromLTRB(16, MediaQuery.paddingOf(context).top + 10, 16, 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const BrandMark(size: 38),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            app.tr('ICT BMC Express'),
                            overflow: TextOverflow.ellipsis,
                            style: text.titleMedium!.copyWith(color: Colors.white),
                          ),
                        ),
                        const LanguageButton(onDark: true),
                        const SizedBox(width: 6),
                        IconButton(
                          tooltip: app.tr('Toggle Theme'),
                          style: IconButton.styleFrom(
                            fixedSize: const Size.square(38),
                            backgroundColor: Colors.white.withValues(alpha: 0.16),
                            foregroundColor: Colors.white,
                          ),
                          onPressed: () => app.setThemeMode(dark ? ThemeMode.light : ThemeMode.dark),
                          icon: Icon(dark ? Icons.light_mode_rounded : Icons.dark_mode_rounded, size: 19),
                        ),
                      ],
                    ),
                    const SizedBox(height: 28),
                    Text(
                      app.tr("Cambodia's Trusted Intercity Bus Network"),
                      style: text.labelMedium!.copyWith(color: Palette.glow),
                    ),
                    const SizedBox(height: 6),
                    Semantics(
                      header: true,
                      child: Text(
                        app.tr('Travel Across Cambodia in Comfort & Safety'),
                        style: text.headlineMedium!.copyWith(color: Colors.white),
                      ),
                    ),
                    const SizedBox(height: 24),
                    child,
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
