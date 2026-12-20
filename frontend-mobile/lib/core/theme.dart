import 'package:material_ui/material_ui.dart';

import 'i18n.dart';

enum Tone { neutral, primary, success, warning, danger, info }

/// One accent (the brand's orange) on calm neutrals. Dark blue is for headers and tickets.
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

  /// Dark enough for white text on it (4.6 : 1).
  static const brand = Color(0xFFD04508);

  /// The same orange for use on dark blue and on pictures.
  static const glow = Color(0xFFFDBA74);
  static const navy = Color(0xFF0B1226);
  static const night = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [Color(0xFF0B1226), Color(0xFF1D2B53)],
  );

  static const light = Palette(
    background: Color(0xFFF5F6FA),
    text: Color(0xFF10172A),
    card: Color(0xFFFFFFFF),
    muted: Color(0xFFF0F2F7),
    mutedText: Color(0xFF5B667A),
    border: Color(0xFFE4E8F0),
    primary: Color(0xFFC2410C),
    accent: Color(0xFFFFF1E8),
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
    background: Color(0xFF080C17),
    text: Color(0xFFF1F5F9),
    card: Color(0xFF131A2B),
    muted: Color(0xFF1D2639),
    mutedText: Color(0xFF94A3B8),
    border: Color(0xFF273247),
    primary: Color(0xFFFB923C),
    accent: Color(0xFF3A2013),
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
    Tone.primary => primary,
    Tone.success => success,
    Tone.warning => warning,
    Tone.danger => danger,
    Tone.info => info,
  };

  /// A card lifts off the page with a shadow; in the dark a thin line does that.
  BoxDecoration surface({double radius = 22, Color? color}) => BoxDecoration(
    color: color ?? card,
    borderRadius: BorderRadius.circular(radius),
    border: this == dark ? Border.all(color: border) : null,
    boxShadow: shadow,
  );

  List<BoxShadow> get shadow => this == dark
      ? const []
      : const [
          BoxShadow(color: Color(0x0F10172A), blurRadius: 24, offset: Offset(0, 8)),
          BoxShadow(color: Color(0x0A10172A), blurRadius: 3, offset: Offset(0, 1)),
        ];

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
  // Big Latin letters look better closer together; Khmer and Chinese do not
  TextStyle style(double size, FontWeight weight) => TextStyle(
    fontSize: size,
    fontWeight: weight,
    height: lang == AppLang.km ? height : (size >= 19 ? 1.25 : height),
    letterSpacing: lang == AppLang.en && size >= 19 ? -0.4 : 0,
    color: p.text,
  );
  final text = TextTheme(
    headlineMedium: style(30, FontWeight.w800),
    headlineSmall: style(25, FontWeight.w800),
    titleLarge: style(21, FontWeight.w700),
    titleMedium: style(16.5, FontWeight.w700),
    titleSmall: style(14, FontWeight.w700),
    bodyLarge: style(16, FontWeight.w400),
    bodyMedium: style(14.5, FontWeight.w400),
    bodySmall: style(13, FontWeight.w400).copyWith(color: p.mutedText),
    labelLarge: style(15, FontWeight.w600),
    labelMedium: style(13, FontWeight.w600),
    labelSmall: style(12, FontWeight.w600),
  );
  OutlineInputBorder border(Color color, [double width = 1]) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(16),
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
      backgroundColor: p.background,
      foregroundColor: p.text,
      surfaceTintColor: Colors.transparent,
      scrolledUnderElevation: 0,
      centerTitle: false,
      titleTextStyle: text.titleLarge,
    ),
    bottomSheetTheme: const BottomSheetThemeData(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
    ),
    dialogTheme: DialogThemeData(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      titleTextStyle: text.titleLarge,
      contentTextStyle: text.bodyMedium,
    ),
    popupMenuTheme: PopupMenuThemeData(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      textStyle: text.bodyMedium,
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 66,
      elevation: 0,
      backgroundColor: Colors.transparent,
      surfaceTintColor: Colors.transparent,
      indicatorColor: p.accent,
      iconTheme: WidgetStateProperty.resolveWith(
        (s) => IconThemeData(size: 23, color: s.contains(WidgetState.selected) ? p.primary : p.mutedText),
      ),
      labelTextStyle: WidgetStateProperty.resolveWith(
        (s) =>
            text.labelSmall!.copyWith(fontSize: 11, color: s.contains(WidgetState.selected) ? p.primary : p.mutedText),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: p.muted,
      isDense: true,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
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
