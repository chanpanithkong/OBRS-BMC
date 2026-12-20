import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/i18n.dart';
import '../core/theme.dart';

final bookingSteps = [tx('Search'), tx('Choose Seats'), tx('Price'), tx('Payment'), tx('Boarding Pass')];

/// The bar at the top of every page: title, language and light/dark.
class AppTopBar extends StatelessWidget implements PreferredSizeWidget {
  const AppTopBar({super.key, this.title, this.step});

  /// Without a title the company name is shown.
  final String? title;

  /// Place in the booking steps (0 = search), or null on other pages.
  final int? step;

  @override
  Size get preferredSize => Size.fromHeight(kToolbarHeight + (step == null ? 0 : 44));

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final p = context.colors;
    final dark = Theme.of(context).brightness == Brightness.dark;
    return AppBar(
      // Asks about this page itself: another one may be open on top of it
      titleSpacing: (ModalRoute.of(context)?.isFirst ?? true) ? 16 : 0,
      title: title != null
          ? Text(title!)
          : Row(
              children: [
                const BrandMark(),
                const SizedBox(width: 10),
                Flexible(child: Text(app.tr('ICT BMC Express'), overflow: TextOverflow.ellipsis)),
              ],
            ),
      actions: [
        PopupMenuButton<AppLang>(
          tooltip: app.tr('Switch Language'),
          initialValue: app.lang,
          onSelected: app.setLang,
          itemBuilder: (_) => [for (final l in AppLang.values) PopupMenuItem(value: l, child: Text(l.label))],
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 12),
            child: Row(
              children: [
                Icon(Icons.language, size: 20, color: p.mutedText),
                const SizedBox(width: 4),
                Text(app.lang.name.toUpperCase(), style: Theme.of(context).textTheme.labelMedium),
              ],
            ),
          ),
        ),
        IconButton(
          tooltip: app.tr('Toggle Theme'),
          onPressed: () => app.setThemeMode(dark ? ThemeMode.light : ThemeMode.dark),
          icon: Icon(dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined, color: p.mutedText),
        ),
        const SizedBox(width: 4),
      ],
      bottom: step == null ? null : PreferredSize(preferredSize: const Size.fromHeight(44), child: _StepBar(step!)),
    );
  }
}

class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.size = 34});

  final double size;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: dark ? Palette.brand : Palette.navy,
        borderRadius: BorderRadius.circular(size * 0.3),
      ),
      child: Icon(
        Icons.directions_bus_rounded,
        size: size * 0.6,
        color: dark ? Colors.white : const Color(0xFFF97316),
      ),
    );
  }
}

class _StepBar extends StatelessWidget {
  const _StepBar(this.step);

  final int step;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    return Semantics(
      label: '${step + 1} / ${bookingSteps.length}: ${context.tr(bookingSteps[step])}',
      excludeSemantics: true,
      child: Container(
        height: 44,
        padding: const EdgeInsets.symmetric(horizontal: 16),
        color: p.muted.withValues(alpha: 0.5),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            for (final (i, label) in bookingSteps.indexed)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
                decoration: BoxDecoration(
                  color: i == step
                      ? Palette.brand
                      : i < step
                      ? p.successSoft
                      : null,
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Row(
                  children: [
                    if (i < step)
                      Icon(Icons.check, size: 14, color: p.success)
                    else
                      Text(
                        '${i + 1}',
                        style: text.labelSmall!.copyWith(color: i == step ? Colors.white : p.mutedText),
                      ),
                    // A phone has room for one name: the step you are on
                    if (i == step) ...[
                      const SizedBox(width: 6),
                      Text(context.tr(label), style: text.labelSmall!.copyWith(color: Colors.white)),
                    ],
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// A scrolling page with an optional bar that always stays in view at the bottom.
class PageFrame extends StatelessWidget {
  const PageFrame({
    super.key,
    this.title,
    this.step,
    this.subtitle,
    this.onRefresh,
    this.bottom,
    this.controller,
    required this.children,
  });

  final String? title;
  final String? subtitle;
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
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 640),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (subtitle != null) ...[
                  Text(subtitle!, style: Theme.of(context).textTheme.bodySmall),
                  const SizedBox(height: 14),
                ],
                for (final (i, child) in children.indexed) ...[if (i > 0) const SizedBox(height: 14), child],
              ],
            ),
          ),
        ),
      ),
    );
    return Scaffold(
      appBar: AppTopBar(title: title, step: step),
      body: onRefresh == null ? page : RefreshIndicator(onRefresh: onRefresh!, child: page),
      bottomNavigationBar: bottom == null
          ? null
          : Material(
              color: context.colors.card,
              shape: Border(top: BorderSide(color: context.colors.border)),
              child: SafeArea(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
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
