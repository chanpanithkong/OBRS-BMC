import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/i18n.dart';
import '../core/theme.dart';

final bookingSteps = [tx('Search'), tx('Choose Seats'), tx('Price'), tx('Payment'), tx('Boarding Pass')];

/// The bar at the top of a page: title, language and, while booking, the progress.
class AppTopBar extends StatelessWidget implements PreferredSizeWidget {
  const AppTopBar({super.key, required this.title, this.step});

  final String title;

  /// Place in the booking steps (0 = search), or null on other pages.
  final int? step;

  @override
  Size get preferredSize => Size.fromHeight(kToolbarHeight + (step == null ? 0 : 38));

  @override
  Widget build(BuildContext context) => AppBar(
    // Asks about this page itself: another one may be open on top of it
    titleSpacing: (ModalRoute.of(context)?.isFirst ?? true) ? 20 : 0,
    title: FittedBox(fit: BoxFit.scaleDown, child: Text(title)),
    actions: const [LanguageButton(), SizedBox(width: 12)],
    bottom: step == null ? null : PreferredSize(preferredSize: const Size.fromHeight(38), child: _StepBar(step!)),
  );
}

class LanguageButton extends StatelessWidget {
  const LanguageButton({super.key, this.onDark = false});

  /// On the dark header of the home page.
  final bool onDark;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final p = context.colors;
    final color = onDark ? Colors.white : p.text;
    return PopupMenuButton<AppLang>(
      tooltip: app.tr('Switch Language'),
      initialValue: app.lang,
      onSelected: app.setLang,
      borderRadius: BorderRadius.circular(22),
      itemBuilder: (_) => [for (final l in AppLang.values) PopupMenuItem(value: l, child: Text(l.label))],
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 5),
        child: Container(
          height: 38,
          padding: const EdgeInsets.symmetric(horizontal: 12),
          decoration: BoxDecoration(
            color: onDark ? Colors.white.withValues(alpha: 0.16) : p.card,
            borderRadius: BorderRadius.circular(19),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.language_rounded, size: 18, color: color),
              const SizedBox(width: 6),
              Text(app.lang.name.toUpperCase(), style: Theme.of(context).textTheme.labelMedium!.copyWith(color: color)),
            ],
          ),
        ),
      ),
    );
  }
}

class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.size = 34});

  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(color: Palette.brand, borderRadius: BorderRadius.circular(size * 0.32)),
    child: Icon(Icons.directions_bus_rounded, size: size * 0.6, color: Colors.white),
  );
}

class _StepBar extends StatelessWidget {
  const _StepBar(this.step);

  final int step;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme.labelSmall!;
    final place = '${step + 1} / ${bookingSteps.length}';
    return Semantics(
      label: '$place: ${context.tr(bookingSteps[step])}',
      excludeSemantics: true,
      child: SizedBox(
        height: 38,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 20),
          child: Column(
            children: [
              Row(
                children: [
                  for (var i = 0; i < bookingSteps.length; i++) ...[
                    if (i > 0) const SizedBox(width: 5),
                    Expanded(
                      child: Container(
                        height: 5,
                        decoration: BoxDecoration(
                          color: i <= step ? Palette.brand : p.border,
                          borderRadius: BorderRadius.circular(3),
                        ),
                      ),
                    ),
                  ],
                ],
              ),
              Expanded(
                child: Row(
                  children: [
                    Expanded(
                      child: FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerLeft,
                        child: Text(context.tr(bookingSteps[step]), style: text.copyWith(color: p.primary)),
                      ),
                    ),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Text(place, style: text.copyWith(color: p.mutedText)),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A scrolling page with an optional bar that always stays in view at the bottom.
class PageFrame extends StatelessWidget {
  const PageFrame({
    super.key,
    this.title = '',
    this.step,
    this.subtitle,
    this.header,
    this.onRefresh,
    this.bottom,
    this.controller,
    required this.children,
  });

  final String title;
  final String? subtitle;

  /// Takes the place of the top bar and reaches up behind the phone's status bar.
  final Widget? header;
  final int? step;
  final Future<void> Function()? onRefresh;
  final Widget? bottom;
  final ScrollController? controller;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    // One child, so that moving to a message works even when it is far off the screen
    final page = SingleChildScrollView(
      controller: controller,
      physics: const AlwaysScrollableScrollPhysics(),
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      // As wide as the screen, so that the page sits in the middle of a tablet or browser
      child: SizedBox(
        width: double.infinity,
        child: Column(
          children: [
            ?header,
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 640),
              child: Padding(
                padding: EdgeInsets.fromLTRB(
                  16,
                  header == null ? 8 : 20,
                  16,
                  // The floating tab bar lies over the page
                  28 + (bottom == null ? MediaQuery.paddingOf(context).bottom : 0),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (subtitle != null) ...[
                      Text(subtitle!, style: Theme.of(context).textTheme.bodySmall),
                      const SizedBox(height: 16),
                    ],
                    for (final (i, child) in children.indexed) ...[if (i > 0) const SizedBox(height: 16), child],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
    return Scaffold(
      appBar: header != null ? null : AppTopBar(title: title, step: step),
      body: onRefresh == null ? page : RefreshIndicator(onRefresh: onRefresh!, child: page),
      bottomNavigationBar: bottom == null
          ? null
          : DecoratedBox(
              decoration: context.colors
                  .surface(radius: 0)
                  .copyWith(borderRadius: const BorderRadius.vertical(top: Radius.circular(26))),
              child: SafeArea(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(18, 16, 18, 14),
                  child: Center(
                    heightFactor: 1,
                    child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 640), child: bottom),
                  ),
                ),
              ),
            ),
    );
  }
}
