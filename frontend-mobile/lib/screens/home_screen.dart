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
          _Heading(
            tr('Flash Sale'),
            tr('Limited promotional fares on daily express departures.'),
            icon: Icons.local_fire_department_rounded,
          ),
          _Carousel([for (final deal in deals) _deal(deal, rate)]),
        ],
        if (places.isNotEmpty) ...[
          _Heading(
            tr('Explore Trending Places'),
            tr('Click any destination to view live departures and available seats.'),
            icon: Icons.explore_rounded,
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
                    for (final (i, r) in routes.where((r) => (r['is_cross_border'] == true) == crossBorder).indexed) ...[
                      if (i > 0) const Divider(height: 1),
                      _route(r),
                    ],
                  ],
                ),
              ),
            ),
        _WhyTravelCard(
          brand: tr('ICT BMC Express'),
          title: tr('Why Travel With Us'),
          reasons: [for (final (icon, label) in _reasons) (icon, tr(label))],
        ),
        _ContactCard(
          title: tr('Contact Us'),
          subtitle: tr('24/7 Customer Service'),
          phone: operator['phone'] == null ? null : '${operator['phone']}',
          email: operator['email'] == null ? null : '${operator['email']}',
          telegramLabel: tr('Telegram'),
          facebookLabel: tr('Facebook'),
          telegramUrl: '${operator['telegram_url'] ?? 'https://t.me/ictbmcexpress'}',
          facebookUrl: '${operator['facebook_url'] ?? 'https://facebook.com/ictbmcexpress'}',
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
      width: 276,
      margin: const EdgeInsets.only(right: 14),
      decoration: p.surface(),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            color: p.accent,
            child: Row(
              children: [
                Icon(Icons.schedule_rounded, size: 15, color: p.primary),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    [
                      if (deal['pickup_date'] != null) friendlyDate(context, '${deal['pickup_date']}'),
                      '${deal['departure_local_time'] ?? ''}',
                    ].join(' · '),
                    overflow: TextOverflow.ellipsis,
                    style: text.labelMedium!.copyWith(color: p.primary),
                  ),
                ),
                if (off > 0) ...[
                  const SizedBox(width: 8),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                    decoration: BoxDecoration(color: Palette.brand, borderRadius: BorderRadius.circular(20)),
                    child: Text('-$off%', style: text.labelSmall!.copyWith(color: Colors.white)),
                  ),
                ],
              ],
            ),
          ),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${_place(deal['origin_name'], deal['origin_name_km'])} → ${_place(deal['dest_name'], deal['dest_name_km'])}',
                    style: text.titleMedium,
                  ),
                  if (deal['promo_code'] != null) ...[
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                      decoration: BoxDecoration(
                        color: p.muted,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: p.border),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.local_offer_outlined, size: 13, color: p.primary),
                          const SizedBox(width: 5),
                          Flexible(
                            child: Text(
                              '${tr('Promo Code')}: ${deal['promo_code']}',
                              overflow: TextOverflow.ellipsis,
                              style: text.labelSmall!.copyWith(color: p.text),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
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
                  AppButton(
                    label: tr('Book Now'),
                    icon: Icons.arrow_forward_rounded,
                    small: true,
                    wide: true,
                    onPressed: () => _openDeal(deal),
                  ),
                ],
              ),
            ),
          ),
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
      width: 244,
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
            stops: const [0.1, 0.55, 1.0],
            colors: [
              Colors.black.withValues(alpha: 0.12),
              Colors.black.withValues(alpha: picture == null ? 0.18 : 0.42),
              Colors.black.withValues(alpha: picture == null ? 0.55 : 0.88),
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
                      color: Colors.black.withValues(alpha: 0.48),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
                    ),
                    child: Text(
                      tr(media?.tag ?? (dest['is_cross_border'] == true ? tx('Cross-Border') : tx('Popular Route'))),
                      style: text.labelSmall!.copyWith(color: Colors.white),
                    ),
                  ),
                  // Gives way when the text turns out a little taller than measured (Khmer and ៛ use other fonts)
                  const Expanded(child: SizedBox(height: 112)),
                  Text(
                    _place(dest['display_name'], dest['display_name_km']),
                    style: text.titleLarge!.copyWith(color: Colors.white),
                  ),
                  const SizedBox(height: 3),
                  Text(
                    media == null ? '${dest['boarding_address'] ?? ''}' : tr(media.text),
                    style: text.bodySmall!.copyWith(color: const Color(0xFFE2E8F0)),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Flexible(
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                          decoration: BoxDecoration(
                            color: Palette.brand,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            '${tr('From')} ${formatMoney(dest['from_usd'])}',
                            overflow: TextOverflow.ellipsis,
                            style: text.labelSmall!.copyWith(color: Colors.white),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.16),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(Icons.schedule_rounded, size: 13, color: Colors.white),
                            const SizedBox(width: 4),
                            Text(
                              formatDuration(dest['duration_minutes']),
                              style: text.labelSmall!.copyWith(color: Colors.white),
                            ),
                          ],
                        ),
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
        padding: const EdgeInsets.symmetric(vertical: 11),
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
                  const SizedBox(height: 2),
                  Row(
                    children: [
                      Icon(Icons.schedule_rounded, size: 13, color: p.mutedText),
                      const SizedBox(width: 4),
                      Flexible(child: Text(formatDuration(r['duration_minutes']), style: text.bodySmall)),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(color: p.accent, borderRadius: BorderRadius.circular(10)),
              child: Text(formatMoney(r['starting_fare_usd']), style: text.labelMedium!.copyWith(color: p.primary)),
            ),
            const SizedBox(width: 4),
            Icon(Icons.chevron_right_rounded, color: p.mutedText),
          ],
        ),
      ),
    );
  }

}

class _WhyTravelCard extends StatelessWidget {
  const _WhyTravelCard({required this.brand, required this.title, required this.reasons});

  final String brand;
  final String title;
  final List<(IconData, String)> reasons;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return ClipRRect(
      borderRadius: BorderRadius.circular(24),
      child: Stack(
        children: [
          Positioned.fill(child: const DecoratedBox(decoration: BoxDecoration(gradient: Palette.night))),
          Positioned(
            top: -40,
            right: -30,
            child: IgnorePointer(
              child: Container(
                width: 170,
                height: 170,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [Palette.brand.withValues(alpha: 0.34), Colors.transparent],
                  ),
                ),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: Palette.brand.withValues(alpha: 0.24),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: Palette.glow.withValues(alpha: 0.4)),
                  ),
                  child: Text(brand, style: text.labelSmall!.copyWith(color: Palette.glow)),
                ),
                const SizedBox(height: 10),
                Semantics(header: true, child: Text(title, style: text.titleLarge!.copyWith(color: Colors.white))),
                const SizedBox(height: 16),
                LayoutBuilder(
                  builder: (context, box) => Wrap(
                    spacing: 10,
                    runSpacing: 10,
                    children: [
                      for (final (icon, label) in reasons)
                        Container(
                          width: (box.maxWidth - 10) / 2,
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.08),
                            borderRadius: BorderRadius.circular(18),
                            border: Border.all(color: Colors.white.withValues(alpha: 0.12)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Container(
                                width: 38,
                                height: 38,
                                decoration: BoxDecoration(
                                  color: Palette.brand.withValues(alpha: 0.24),
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Icon(icon, size: 20, color: Palette.glow),
                              ),
                              const SizedBox(height: 10),
                              Text(label, style: text.titleSmall!.copyWith(color: Colors.white)),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _ContactCard extends StatelessWidget {
  const _ContactCard({
    required this.title,
    required this.subtitle,
    required this.phone,
    required this.email,
    required this.telegramLabel,
    required this.facebookLabel,
    required this.telegramUrl,
    required this.facebookUrl,
  });

  final String title;
  final String subtitle;
  final String? phone;
  final String? email;
  final String telegramLabel;
  final String facebookLabel;
  final String telegramUrl;
  final String facebookUrl;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: p.surface(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const IconTile(Icons.headset_mic_rounded),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Semantics(header: true, child: Text(title, style: text.titleMedium)),
                    Text(subtitle, style: text.bodySmall),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          if (phone != null) ...[
            _DirectContactTile(
              icon: Icons.phone_rounded,
              value: phone!,
              onTap: () => launchUrl(Uri(scheme: 'tel', path: phone!.replaceAll(RegExp(r'[^\d+]'), ''))),
            ),
            const SizedBox(height: 8),
          ],
          if (email != null) ...[
            _DirectContactTile(
              icon: Icons.mail_rounded,
              value: email!,
              onTap: () => launchUrl(Uri(scheme: 'mailto', path: email!)),
            ),
            const SizedBox(height: 8),
          ],
          _DirectContactTile(
            icon: Icons.send_rounded,
            value: telegramLabel,
            onTap: () => launchUrl(Uri.parse(telegramUrl), mode: LaunchMode.externalApplication),
          ),
          const SizedBox(height: 8),
          _DirectContactTile(
            icon: Icons.facebook_rounded,
            value: facebookLabel,
            onTap: () => launchUrl(Uri.parse(facebookUrl), mode: LaunchMode.externalApplication),
          ),
        ],
      ),
    );
  }
}

class _DirectContactTile extends StatelessWidget {
  const _DirectContactTile({required this.icon, required this.value, required this.onTap});

  final IconData icon;
  final String value;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    return Material(
      color: p.muted,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          child: Row(
            children: [
              Icon(icon, size: 19, color: p.primary),
              const SizedBox(width: 12),
              Expanded(child: Text(value, style: text.titleSmall)),
              Icon(Icons.arrow_outward_rounded, size: 17, color: p.mutedText),
            ],
          ),
        ),
      ),
    );
  }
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
  const _Heading(this.title, this.subtitle, {this.icon});

  final String title;
  final String subtitle;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (icon != null) ...[
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(color: p.accent, borderRadius: BorderRadius.circular(12)),
              child: Icon(icon, size: 20, color: p.primary),
            ),
            const SizedBox(width: 11),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Semantics(header: true, child: Text(title, style: text.titleLarge)),
                const SizedBox(height: 2),
                Text(subtitle, style: text.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// The square picture banner at the top of the home page, with the search card lying over its lower edge.
class _Hero extends StatelessWidget {
  const _Hero({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final text = Theme.of(context).textTheme;
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Stack(
        children: [
          Positioned.fill(
            bottom: 130,
            child: Container(
              decoration: const BoxDecoration(
                image: DecorationImage(
                  image: AssetImage('assets/images/dest-siem-reap.jpg'),
                  fit: BoxFit.cover,
                  alignment: Alignment.topCenter,
                ),
              ),
              foregroundDecoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  stops: const [0.0, 0.5, 1.0],
                  colors: [
                    Palette.navy.withValues(alpha: 0.72),
                    Palette.navy.withValues(alpha: 0.58),
                    Palette.navy.withValues(alpha: 0.94),
                  ],
                ),
              ),
            ),
          ),
          Positioned(
            top: -36,
            right: -28,
            child: IgnorePointer(
              child: Container(
                width: 160,
                height: 160,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: RadialGradient(
                    colors: [Palette.brand.withValues(alpha: 0.32), Colors.transparent],
                  ),
                ),
              ),
            ),
          ),
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 640),
              child: Padding(
                padding: EdgeInsets.fromLTRB(16, MediaQuery.paddingOf(context).top + 12, 16, 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: Container(
                            padding: const EdgeInsets.fromLTRB(6, 6, 14, 6),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.14),
                              borderRadius: BorderRadius.circular(24),
                              border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const BrandMark(size: 32),
                                const SizedBox(width: 9),
                                Flexible(
                                  child: Text(
                                    app.tr('ICT BMC Express'),
                                    overflow: TextOverflow.ellipsis,
                                    style: text.titleSmall!.copyWith(color: Colors.white),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 24),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                        color: Palette.brand.withValues(alpha: 0.24),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: Palette.glow.withValues(alpha: 0.45)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.explore_rounded, size: 14, color: Palette.glow),
                          const SizedBox(width: 6),
                          Flexible(
                            child: Text(
                              app.tr("Cambodia's Trusted Intercity Bus Network"),
                              style: text.labelSmall!.copyWith(color: Palette.glow),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                    Semantics(
                      header: true,
                      child: Text(
                        app.tr('Travel Across Cambodia in Comfort & Safety'),
                        style: text.headlineMedium!.copyWith(color: Colors.white),
                      ),
                    ),
                    const SizedBox(height: 22),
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
