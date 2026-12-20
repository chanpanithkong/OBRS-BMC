import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/format.dart';
import '../core/theme.dart';

/// A titled card, like `Section` on the website. Texts are passed in already translated.
class Section extends StatelessWidget {
  const Section({super.key, this.title, this.description, this.action, required this.child});

  final String? title;
  final String? description;
  final Widget? action;
  final Widget child;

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
          if (title != null) ...[
            Row(
              children: [
                Expanded(
                  child: Semantics(header: true, child: Text(title!, style: text.titleMedium)),
                ),
                ?action,
              ],
            ),
            if (description != null) ...[const SizedBox(height: 2), Text(description!, style: text.bodySmall)],
            const SizedBox(height: 14),
          ],
          child,
        ],
      ),
    );
  }
}

enum ButtonKind { primary, secondary, outline, danger }

class AppButton extends StatelessWidget {
  const AppButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.kind = ButtonKind.primary,
    this.small = false,
    this.wide = false,
    this.busy = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final ButtonKind kind;
  final bool small;
  final bool wide;

  /// Shows a spinner and ignores taps while the work is running.
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final (Color bg, Color fg, Color? side) = switch (kind) {
      ButtonKind.primary => (Palette.brand, Colors.white, null),
      ButtonKind.secondary => (p.accent, p.primary, null),
      ButtonKind.outline => (p.card, p.text, p.border),
      ButtonKind.danger => (const Color(0xFFE11D48), Colors.white, null),
    };
    return FilledButton(
      onPressed: busy ? null : onPressed,
      style: FilledButton.styleFrom(
        backgroundColor: bg,
        foregroundColor: fg,
        disabledBackgroundColor: p.muted,
        disabledForegroundColor: p.mutedText,
        side: side == null ? null : BorderSide(color: side),
        minimumSize: Size(wide ? double.infinity : 0, small ? 42 : 54),
        padding: EdgeInsets.symmetric(horizontal: small ? 16 : 22, vertical: 8),
        textStyle: small ? text.labelMedium : text.labelLarge,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(small ? 13 : 17)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          if (busy)
            const SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2))
          else if (icon != null)
            Icon(icon, size: small ? 16 : 19),
          if (busy || icon != null) const SizedBox(width: 8),
          Flexible(child: Text(label, textAlign: TextAlign.center)),
        ],
      ),
    );
  }
}

class StatusBadge extends StatelessWidget {
  const StatusBadge(this.label, {super.key, this.tone = Tone.neutral, this.dot = false});

  final String label;
  final Tone tone;
  final bool dot;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(color: p.soft(tone), borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (dot) ...[
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(color: p.fg(tone), shape: BoxShape.circle),
            ),
            const SizedBox(width: 5),
          ],
          Flexible(
            child: Text(
              label.isEmpty ? label : label[0].toUpperCase() + label.substring(1),
              style: Theme.of(context).textTheme.labelSmall!.copyWith(color: p.fg(tone)),
            ),
          ),
        ],
      ),
    );
  }
}

/// A coloured message. Screen readers read it out when it appears.
class Notice extends StatelessWidget {
  const Notice(this.text, {super.key, this.tone = Tone.danger, this.icon, this.title, this.child});

  final String text;
  final String? title;
  final Tone tone;
  final IconData? icon;
  final Widget? child;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final styles = Theme.of(context).textTheme;
    final color = p.fg(tone);
    return Semantics(
      liveRegion: true,
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: p.soft(tone), borderRadius: BorderRadius.circular(18)),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.only(top: 1, right: 10),
              child: Icon(
                icon ??
                    switch (tone) {
                      Tone.success => Icons.check_circle_rounded,
                      Tone.info || Tone.primary => Icons.info_rounded,
                      _ => Icons.error_rounded,
                    },
                size: 21,
                color: color,
              ),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (title != null) Text(title!, style: styles.titleSmall!.copyWith(color: color)),
                  Text(
                    text,
                    style: styles.bodySmall!.copyWith(color: color, fontWeight: FontWeight.w500),
                  ),
                  if (child != null) ...[const SizedBox(height: 10), child!],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState(this.message, {super.key, this.icon = Icons.inbox_outlined, this.action});

  final String message;
  final IconData icon;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 20),
    child: SizedBox(
      width: double.infinity,
      child: Column(
        children: [
          IconTile(icon, size: 68, round: true),
          const SizedBox(height: 14),
          Text(message, textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall),
          if (action != null) ...[const SizedBox(height: 14), action!],
        ],
      ),
    ),
  );
}

/// Grey blocks while a list is loading, gently fading in and out.
class LoadingCards extends StatefulWidget {
  const LoadingCards({super.key, this.count = 3, this.height = 130});

  final int count;
  final double height;

  @override
  State<LoadingCards> createState() => _LoadingCardsState();
}

class _LoadingCardsState extends State<LoadingCards> with SingleTickerProviderStateMixin {
  late final _pulse = AnimationController(vsync: this, duration: const Duration(milliseconds: 900), value: 1);

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    MediaQuery.disableAnimationsOf(context) ? _pulse.value = 1 : _pulse.repeat(reverse: true);
  }

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Semantics(
    label: context.tr('Loading...'),
    child: FadeTransition(
      opacity: _pulse.drive(Tween(begin: 0.45, end: 1)),
      child: Column(
        children: [
          for (var i = 0; i < widget.count; i++)
            Container(
              height: widget.height,
              margin: const EdgeInsets.only(bottom: 12),
              decoration: BoxDecoration(
                color: Color.alphaBlend(context.colors.border.withValues(alpha: 0.6), context.colors.muted),
                borderRadius: BorderRadius.circular(22),
              ),
            ),
        ],
      ),
    ),
  );
}

/// A local time on a ticket ("2026-12-21 08:00 +07") as people say it: "Mon, Dec 21 · 08:00".
String friendlyTime(BuildContext context, Object? local) {
  final m = RegExp(r'^(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d)').firstMatch('${local ?? ''}');
  return m == null ? '${local ?? ''}' : '${friendlyDate(context, m[1]!)} · ${m[2]}';
}

/// An icon on a soft coloured tile.
class IconTile extends StatelessWidget {
  const IconTile(this.icon, {super.key, this.tone = Tone.primary, this.size = 44, this.round = false});

  final IconData icon;
  final Tone tone;
  final double size;
  final bool round;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      color: context.colors.soft(tone),
      borderRadius: BorderRadius.circular(round ? size / 2 : size * 0.32),
    ),
    child: Icon(icon, size: size * 0.48, color: context.colors.fg(tone)),
  );
}

/// A date as people say it, for example "Mon, Dec 21".
String friendlyDate(BuildContext context, String iso) {
  final date = DateTime.tryParse(iso);
  return date == null ? iso : MaterialLocalizations.of(context).formatMediumDate(date);
}

class FieldLabel extends StatelessWidget {
  const FieldLabel(this.label, {super.key, this.icon});

  final String label;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Row(
      children: [
        if (icon != null) ...[Icon(icon, size: 15, color: context.colors.primary), const SizedBox(width: 6)],
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.labelMedium!.copyWith(color: context.colors.mutedText)),
        ),
      ],
    ),
  );
}

/// A labelled text box.
class AppField extends StatefulWidget {
  const AppField({
    super.key,
    required this.label,
    required this.controller,
    this.hint,
    this.keyboard,
    this.password = false,
    this.enabled = true,
    this.capitals = false,
    this.code = false,
    this.words = false,
    this.autofill,
    this.onChanged,
    this.onSubmitted,
  });

  final String label;
  final TextEditingController controller;
  final String? hint;
  final TextInputType? keyboard;
  final bool password;
  final bool enabled;

  /// Turns everything into capital letters (booking and promo codes).
  final bool capitals;

  /// A 6-digit code.
  final bool code;

  /// Starts each word with a capital letter (names).
  final bool words;
  final Iterable<String>? autofill;
  final ValueChanged<String>? onChanged;
  final VoidCallback? onSubmitted;

  @override
  State<AppField> createState() => _AppFieldState();
}

class _AppFieldState extends State<AppField> {
  bool _hidden = true;

  @override
  Widget build(BuildContext context) {
    final w = widget;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ExcludeSemantics(child: FieldLabel(w.label)),
        Semantics(
          label: w.label,
          child: TextField(
            controller: w.controller,
            enabled: w.enabled,
            obscureText: w.password && _hidden,
            autocorrect: false,
            enableSuggestions: !w.password && !w.capitals && !w.code,
            keyboardType: w.code ? TextInputType.number : w.keyboard,
            textCapitalization: w.capitals
                ? TextCapitalization.characters
                : w.words
                ? TextCapitalization.words
                : TextCapitalization.none,
            textInputAction: w.onSubmitted == null ? TextInputAction.next : TextInputAction.done,
            autofillHints: w.code ? const [AutofillHints.oneTimeCode] : w.autofill,
            inputFormatters: [
              if (w.code) ...[FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(6)],
              if (w.capitals) _CapitalsFormatter(),
            ],
            onChanged: w.onChanged,
            onSubmitted: w.onSubmitted == null ? null : (_) => w.onSubmitted!(),
            decoration: InputDecoration(
              hintText: w.hint,
              suffixIcon: w.password
                  ? IconButton(
                      tooltip: _hidden ? context.tr('Show password') : context.tr('Hide password'),
                      icon: Icon(_hidden ? Icons.visibility_outlined : Icons.visibility_off_outlined, size: 20),
                      onPressed: () => setState(() => _hidden = !_hidden),
                    )
                  : null,
            ),
          ),
        ),
      ],
    );
  }
}

class _CapitalsFormatter extends TextInputFormatter {
  @override
  TextEditingValue formatEditUpdate(TextEditingValue oldValue, TextEditingValue newValue) =>
      newValue.copyWith(text: newValue.text.toUpperCase());
}

typedef Choice = ({String value, String label});

/// Looks like a text box and opens a list from the bottom of the screen.
class SelectField extends StatelessWidget {
  const SelectField({
    super.key,
    required this.label,
    required this.value,
    required this.choices,
    required this.onChanged,
    this.icon,
    this.enabled = true,
    this.flat = false,
  });

  final bool flat;
  final String label;
  final IconData? icon;
  final String value;
  final List<Choice> choices;
  final ValueChanged<String> onChanged;
  final bool enabled;

  Future<void> _open(BuildContext context) async {
    final picked = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      showDragHandle: true,
      builder: (_) => _ChoiceSheet(title: label, value: value, choices: choices),
    );
    if (picked != null) onChanged(picked);
  }

  @override
  Widget build(BuildContext context) => _PickerBox(
    label: label,
    icon: icon,
    text: choices.where((c) => c.value == value).firstOrNull?.label,
    hint: context.tr('Choose'),
    trailing: flat ? null : Icons.keyboard_arrow_down_rounded,
    flat: flat,
    onTap: enabled && choices.isNotEmpty ? () => _open(context) : null,
  );
}

class _PickerBox extends StatelessWidget {
  const _PickerBox({
    required this.label,
    required this.text,
    required this.hint,
    required this.trailing,
    required this.onTap,
    this.icon,
    this.onClear,
    this.flat = false,
  });

  final String label;
  final IconData? icon;
  final String? text;
  final String hint;
  final IconData? trailing;
  final VoidCallback? onTap;
  final VoidCallback? onClear;

  /// Without its own background, for use inside a panel.
  final bool flat;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final styles = Theme.of(context).textTheme;
    return Semantics(
      button: true,
      child: Material(
        color: flat ? Colors.transparent : p.muted,
        borderRadius: BorderRadius.circular(16),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 62),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 8, 10, 8),
              child: Row(
                children: [
                  if (icon != null) ...[Icon(icon, size: 20, color: p.primary), const SizedBox(width: 12)],
                  Expanded(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(label, style: styles.labelSmall!.copyWith(color: p.mutedText)),
                        Text(
                          text ?? hint,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: styles.titleSmall!.copyWith(fontSize: 15, color: text == null ? p.mutedText : p.text),
                        ),
                      ],
                    ),
                  ),
                  if (onClear != null && text != null)
                    IconButton(
                      tooltip: context.tr('Clear'),
                      visualDensity: VisualDensity.compact,
                      icon: const Icon(Icons.close_rounded, size: 18),
                      onPressed: onClear,
                    )
                  else if (trailing != null)
                    Icon(trailing, size: 22, color: p.mutedText),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ChoiceSheet extends StatefulWidget {
  const _ChoiceSheet({required this.title, required this.value, required this.choices});

  final String title;
  final String value;
  final List<Choice> choices;

  @override
  State<_ChoiceSheet> createState() => _ChoiceSheetState();
}

class _ChoiceSheetState extends State<_ChoiceSheet> {
  String _filter = '';

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final shown = widget.choices.where((c) => c.label.toLowerCase().contains(_filter.toLowerCase())).toList();
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.7),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 10),
              child: Text(widget.title, style: Theme.of(context).textTheme.titleMedium),
            ),
            if (widget.choices.length > 8)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: TextField(
                  decoration: InputDecoration(hintText: context.tr('Search'), prefixIcon: const Icon(Icons.search)),
                  onChanged: (v) => setState(() => _filter = v),
                ),
              ),
            Flexible(
              child: ListView(
                shrinkWrap: true,
                children: [
                  for (final c in shown)
                    ListTile(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 22),
                      title: Text(c.label),
                      selected: c.value == widget.value,
                      selectedColor: p.primary,
                      trailing: c.value == widget.value ? const Icon(Icons.check_circle_rounded) : null,
                      onTap: () => Navigator.pop(context, c.value),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class DateField extends StatelessWidget {
  const DateField({
    super.key,
    required this.label,
    required this.value,
    required this.firstDate,
    required this.onChanged,
    this.icon,
    this.onClear,
  });

  final String label;
  final IconData? icon;

  /// YYYY-MM-DD, or empty.
  final String value;
  final String firstDate;
  final ValueChanged<String> onChanged;
  final VoidCallback? onClear;

  @override
  Widget build(BuildContext context) => _PickerBox(
    label: label,
    icon: icon,
    text: value.isEmpty ? null : friendlyDate(context, value),
    hint: context.tr('Choose a date'),
    trailing: null,
    onClear: onClear,
    onTap: () async {
      final first = DateTime.parse(firstDate);
      final current = value.isEmpty ? first : DateTime.parse(value);
      final picked = await showDatePicker(
        context: context,
        firstDate: first,
        lastDate: first.add(const Duration(days: 365)),
        initialDate: current.isBefore(first) ? first : current,
      );
      if (picked != null) onChanged(isoDate(picked));
    },
  );
}

/// Two or three options side by side.
class Segmented<T> extends StatelessWidget {
  const Segmented({super.key, required this.value, required this.options, required this.onChanged});

  final T value;
  final List<(T, String)> options;
  final ValueChanged<T> onChanged;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final dark = Theme.of(context).brightness == Brightness.dark;
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: Color.alphaBlend(p.border.withValues(alpha: 0.5), p.muted),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Row(
        children: [
          for (final (option, label) in options)
            Expanded(
              child: Semantics(
                button: true,
                selected: option == value,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 180),
                  decoration: BoxDecoration(
                    color: option != value
                        ? Colors.transparent
                        : dark
                        ? const Color(0xFF3A465E)
                        : p.card,
                    borderRadius: BorderRadius.circular(13),
                    boxShadow: option == value ? p.shadow : const [],
                  ),
                  child: Material(
                    type: MaterialType.transparency,
                    child: InkWell(
                      borderRadius: BorderRadius.circular(13),
                      onTap: () => onChanged(option),
                      child: Container(
                        constraints: const BoxConstraints(minHeight: 42),
                        alignment: Alignment.center,
                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                        child: Text(
                          label,
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.labelMedium!
                              .copyWith(color: option == value ? p.text : p.mutedText),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// Name on the left, value on the right.
class InfoRow extends StatelessWidget {
  const InfoRow(this.label, this.value, {super.key, this.strong = false, this.tone});

  final String label;
  final String value;
  final bool strong;
  final Tone? tone;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    final color = tone == null ? null : p.fg(tone!);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Text(label, style: (strong ? text.titleMedium : text.bodySmall)!.copyWith(color: color)),
          ),
          const SizedBox(width: 12),
          ConstrainedBox(
            constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.5),
            child: Text(
              value,
              textAlign: TextAlign.right,
              style: (strong ? text.titleMedium : text.titleSmall)!.copyWith(color: color),
            ),
          ),
        ],
      ),
    );
  }
}

/// One option out of several, as a card with a clear selected state.
class ChoiceCard extends StatelessWidget {
  const ChoiceCard({super.key, required this.selected, required this.onTap, required this.child});

  final bool selected;
  final VoidCallback? onTap;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    return Semantics(
      button: true,
      selected: selected,
      child: Opacity(
        opacity: onTap == null ? 0.5 : 1,
        child: Material(
          color: selected ? p.accent : p.card,
          shape: RoundedRectangleBorder(
            side: BorderSide(color: selected ? p.primary : p.border, width: selected ? 1.8 : 1),
            borderRadius: BorderRadius.circular(18),
          ),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onTap,
            child: Padding(padding: const EdgeInsets.all(15), child: child),
          ),
        ),
      ),
    );
  }
}
