import 'package:material_ui/material_ui.dart';

import 'i18n.dart';

enum Tone { neutral, primary, success, warning, danger, info }

/// The website's colours (frontend-web/src/app/globals.css).
class Palette extends ThemeExtension<Palette> {
  const Palette({
    required this.background,
    required this.text,
    required this.card,
    required this.muted,
    required this.mutedText,
    required this.border,
    required this.primary,
    required this.accent,
    required this.success,
    required this.successSoft,
    required this.warning,
    required this.warningSoft,
    required this.danger,
    required this.dangerSoft,
    required this.info,
    required this.infoSoft,
  });

  static const brand = Color(0xFFEA580C);
  static const navy = Color(0xFF0F172A);

  static const light = Palette(
    background: Color(0xFFF8FAFC),
    text: Color(0xFF0F172A),
    card: Color(0xFFFFFFFF),
    muted: Color(0xFFF1F5F9),
    mutedText: Color(0xFF64748B),
    border: Color(0xFFE2E8F0),
    primary: Color(0xFF2563EB),
    accent: Color(0xFFEFF6FF),
    success: Color(0xFF047857),
    successSoft: Color(0xFFECFDF5),
    warning: Color(0xFFB45309),
    warningSoft: Color(0xFFFFFBEB),
    danger: Color(0xFFE11D48),
    dangerSoft: Color(0xFFFFF1F2),
    info: Color(0xFF0369A1),
    infoSoft: Color(0xFFF0F9FF),
  );

  static const dark = Palette(
    background: Color(0xFF090E1A),
    text: Color(0xFFF1F5F9),
    card: Color(0xFF111827),
    muted: Color(0xFF1E293B),
    mutedText: Color(0xFF94A3B8),
    border: Color(0xFF334155),
    primary: Color(0xFF3B82F6),
    accent: Color(0xFF1E3A8A),
    success: Color(0xFF34D399),
    successSoft: Color(0xFF064E3B),
    warning: Color(0xFFFBBF24),
    warningSoft: Color(0xFF78350F),
    danger: Color(0xFFFDA4AF),
    dangerSoft: Color(0xFF881337),
    info: Color(0xFF38BDF8),
    infoSoft: Color(0xFF0C4A6E),
  );

  final Color background, text, card, muted, mutedText, border, primary, accent;
  final Color success, successSoft, warning, warningSoft, danger, dangerSoft, info, infoSoft;

  Color fg(Tone tone) => switch (tone) {
    Tone.neutral => mutedText,
    Tone.primary => this == dark ? const Color(0xFFBFDBFE) : primary,
    Tone.success => success,
    Tone.warning => warning,
    Tone.danger => danger,
    Tone.info => info,
  };

  Color soft(Tone tone) => switch (tone) {
    Tone.neutral => muted,
    Tone.primary => accent,
    Tone.success => successSoft,
    Tone.warning => warningSoft,
    Tone.danger => dangerSoft,
    Tone.info => infoSoft,
  };

  @override
  Palette copyWith() => this;

  @override
  Palette lerp(Palette? other, double t) => t < 0.5 || other == null ? this : other;
}

extension PaletteContext on BuildContext {
  Palette get colors => Theme.of(this).extension<Palette>()!;
}

/// Same grouping of statuses as the website's badges.
Tone statusTone(Object? status) => switch ('$status'.toLowerCase()) {
  'confirmed' || 'completed' || 'captured' || 'paid' || 'issued' || 'boarded' || 'active' => Tone.success,
  'pending' || 'held' || 'requested' || 'queued' || 'open' => Tone.warning,
  'cancelled' || 'expired' || 'failed' || 'rejected' || 'void' || 'revoked' => Tone.danger,
  'boarding' || 'departed' || 'approved' || 'submitted' => Tone.info,
  _ => Tone.neutral,
};

ThemeData buildTheme(Brightness brightness, AppLang lang) {
  final p = brightness == Brightness.dark ? Palette.dark : Palette.light;
  // Khmer stacks vowels above and below the line, so it needs more room between lines
  final height = lang == AppLang.km ? 1.6 : 1.4;
  TextStyle style(double size, FontWeight weight) =>
      TextStyle(fontSize: size, fontWeight: weight, height: height, letterSpacing: 0, color: p.text);
  final text = TextTheme(
    headlineMedium: style(26, FontWeight.w800),
    headlineSmall: style(22, FontWeight.w800),
    titleLarge: style(19, FontWeight.w700),
    titleMedium: style(16, FontWeight.w700),
    titleSmall: style(14, FontWeight.w700),
    bodyLarge: style(16, FontWeight.w400),
    bodyMedium: style(14.5, FontWeight.w400),
    bodySmall: style(13, FontWeight.w400).copyWith(color: p.mutedText),
    labelLarge: style(15, FontWeight.w600),
    labelMedium: style(13, FontWeight.w600),
    labelSmall: style(11.5, FontWeight.w600),
  );
  OutlineInputBorder border(Color color, [double width = 1]) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(12),
    borderSide: BorderSide(color: color, width: width),
  );
  return ThemeData(
    useMaterial3: true,
    brightness: brightness,
    extensions: [p],
    scaffoldBackgroundColor: p.background,
    colorScheme: ColorScheme.fromSeed(seedColor: p.primary, brightness: brightness).copyWith(
      primary: p.primary,
      onPrimary: Colors.white,
      surface: p.card,
      // Sheets, menus, dialogs and the calendar
      surfaceContainerLow: p.card,
      surfaceContainer: p.card,
      surfaceContainerHigh: p.card,
      surfaceContainerHighest: p.muted,
      onSurface: p.text,
      error: p.danger,
      outline: p.border,
    ),
    textTheme: text,
    dividerTheme: DividerThemeData(color: p.border, space: 1, thickness: 1),
    appBarTheme: AppBarTheme(
      backgroundColor: p.card,
      foregroundColor: p.text,
      surfaceTintColor: Colors.transparent,
      titleTextStyle: text.titleMedium,
      shape: Border(bottom: BorderSide(color: p.border)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: p.card,
      surfaceTintColor: Colors.transparent,
      indicatorColor: Palette.brand.withValues(alpha: 0.14),
      iconTheme: WidgetStateProperty.resolveWith(
        (s) => IconThemeData(color: s.contains(WidgetState.selected) ? Palette.brand : p.mutedText),
      ),
      labelTextStyle: WidgetStateProperty.resolveWith(
        (s) => text.labelSmall!.copyWith(color: s.contains(WidgetState.selected) ? Palette.brand : p.mutedText),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: p.card,
      isDense: true,
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
      hintStyle: text.bodyMedium!.copyWith(color: p.mutedText),
      border: border(p.border),
      enabledBorder: border(p.border),
      disabledBorder: border(p.border),
      focusedBorder: border(p.primary, 1.6),
      errorBorder: border(p.danger),
      focusedErrorBorder: border(p.danger, 1.6),
    ),
  );
}
