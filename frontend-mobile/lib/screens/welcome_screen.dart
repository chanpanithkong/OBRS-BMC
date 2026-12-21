import 'package:flutter/services.dart' show SystemUiOverlayStyle;
import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/i18n.dart';
import '../core/theme.dart';
import '../widgets/code_sign_in.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';

/// The first start: a visual welcome & language picker, then passwordless sign-in (which can be skipped).
class WelcomeScreen extends StatefulWidget {
  const WelcomeScreen({super.key});

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> with AppAccess {
  bool _signIn = false;

  /// The account is open; leaving now would lose the sign-in.
  bool _confirmed = false;

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_signIn,
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop && !_confirmed) setState(() => _signIn = false);
    },
    child: PageFrame(
      key: ValueKey(_signIn),
      header: _WelcomeHero(
        step: _signIn ? 1 : 0,
        eyebrow: _signIn ? tr('Quick Sign In') : tr('Cambodia Express Travel'),
        title: _signIn ? tr('Sign in or create an account') : tr('Travel across Cambodia in comfort'),
        text: _signIn
            ? tr('Keep your tickets and trips together. No password needed.')
            : tr('Phnom Penh · Siem Reap · Kampot · Sihanoukville'),
        imageAsset: _signIn ? 'assets/images/dest-kampot.jpg' : 'assets/images/dest-siem-reap.jpg',
        showHighlights: !_signIn,
        onBack: _signIn && !_confirmed ? () => setState(() => _signIn = false) : null,
      ),
      children: _signIn ? _signInStep() : _languageStep(context),
    ),
  );

  List<Widget> _languageStep(BuildContext context) {
    final p = context.colors;
    final styles = Theme.of(context).textTheme;
    return [
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.translate_rounded, size: 18, color: p.primary),
              const SizedBox(width: 8),
              Expanded(child: Text(tr('Choose your language'), style: styles.titleMedium)),
            ],
          ),
          const SizedBox(height: 3),
          Text(tr('You can change it at any time.'), style: styles.bodySmall),
          const SizedBox(height: 14),
          for (final (i, lang) in AppLang.values.indexed) ...[
            if (i > 0) const SizedBox(height: 10),
            _LanguageTile(
              lang: lang,
              selected: app.lang == lang,
              onTap: () => app.setLang(lang),
            ),
          ],
        ],
      ),
      AppButton(
        label: tr('Continue'),
        icon: Icons.arrow_forward_rounded,
        wide: true,
        onPressed: () {
          app.setLang(app.lang); // also remembers a language taken over from the phone
          setState(() => _signIn = true);
        },
      ),
      Center(
        child: Wrap(
          alignment: WrapAlignment.center,
          spacing: 14,
          runSpacing: 6,
          children: [
            _TrustPill(icon: Icons.airline_seat_recline_extra, label: tr('VIP Reclining Seats'), color: p.mutedText, style: styles.labelSmall!),
            _TrustPill(icon: Icons.qr_code_2, label: tr('Instant KHQR & E-Ticket'), color: p.mutedText, style: styles.labelSmall!),
            _TrustPill(icon: Icons.headset_mic_outlined, label: tr('24/7 Customer Service'), color: p.mutedText, style: styles.labelSmall!),
          ],
        ),
      ),
    ];
  }

  List<Widget> _signInStep() => [
    Section(
      child: CodeSignIn(onConfirmed: () => setState(() => _confirmed = true), onSignedIn: app.finishWelcome),
    ),
    if (!_confirmed) ...[
      AppButton(label: tr('Skip for now'), kind: ButtonKind.outline, wide: true, onPressed: app.finishWelcome),
      Center(
        child: Text(
          tr('You can buy a ticket without an account.'),
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ),
    ],
  ];
}

class _WelcomeHero extends StatelessWidget {
  const _WelcomeHero({
    required this.step,
    required this.eyebrow,
    required this.title,
    required this.text,
    required this.imageAsset,
    required this.showHighlights,
    this.onBack,
  });

  final int step;
  final String eyebrow;
  final String title;
  final String text;
  final String imageAsset;
  final bool showHighlights;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final styles = Theme.of(context).textTheme;
    return AnnotatedRegion(
      value: SystemUiOverlayStyle.light,
      child: ClipRect(
        child: Stack(
          children: [
            // Photographic Cambodia backdrop
            Positioned.fill(
              child: Image.asset(
                imageAsset,
                fit: BoxFit.cover,
                alignment: Alignment.center,
                errorBuilder: (_, _, _) => const DecoratedBox(decoration: BoxDecoration(gradient: Palette.night)),
              ),
            ),
            // Deep midnight-to-warm editorial gradient scrim for crisp contrast
            Positioned.fill(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    stops: const [0.0, 0.45, 1.0],
                    colors: [
                      Palette.navy.withValues(alpha: 0.72),
                      Palette.navy.withValues(alpha: 0.58),
                      const Color(0xFF0B1226).withValues(alpha: 0.94),
                    ],
                  ),
                ),
              ),
            ),
            // Subtle warm sunset glow orb in the corner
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
            SafeArea(
              bottom: false,
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 640),
                  child: Padding(
                    padding: EdgeInsets.fromLTRB(20, 14, 20, showHighlights ? 28 : 26),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            if (onBack != null)
                              Material(
                                color: Colors.white.withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(10),
                                clipBehavior: Clip.antiAlias,
                                child: IconButton(
                                  tooltip: MaterialLocalizations.of(context).backButtonTooltip,
                                  icon: const Icon(Icons.arrow_back_rounded, color: Colors.white),
                                  onPressed: onBack,
                                ),
                              )
                            else
                              Flexible(
                                child: Container(
                                  padding: const EdgeInsets.fromLTRB(6, 6, 12, 6),
                                  decoration: BoxDecoration(
                                    color: Colors.white.withValues(alpha: 0.14),
                                    borderRadius: BorderRadius.circular(24),
                                    border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      const BrandMark(size: 30),
                                      const SizedBox(width: 8),
                                      Flexible(
                                        child: Text(
                                          'ICT BMC Express',
                                          overflow: TextOverflow.ellipsis,
                                          style: styles.labelLarge!.copyWith(color: Colors.white, letterSpacing: -0.2),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            const SizedBox(width: 10),
                            Semantics(
                              label: '${step + 1} / 2',
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                decoration: BoxDecoration(
                                  color: Colors.black.withValues(alpha: 0.28),
                                  borderRadius: BorderRadius.circular(20),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    for (var i = 0; i < 2; i++)
                                      AnimatedContainer(
                                        duration: const Duration(milliseconds: 220),
                                        width: i == step ? 22 : 7,
                                        height: 7,
                                        margin: EdgeInsets.only(left: i == 0 ? 0 : 5),
                                        decoration: BoxDecoration(
                                          color: i == step ? Palette.glow : Colors.white38,
                                          borderRadius: BorderRadius.circular(4),
                                        ),
                                      ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                        SizedBox(height: showHighlights ? 44 : 28),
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
                              Icon(
                                step == 0 ? Icons.explore_rounded : Icons.bolt_rounded,
                                size: 14,
                                color: Palette.glow,
                              ),
                              const SizedBox(width: 6),
                              Flexible(
                                child: Text(
                                  eyebrow,
                                  style: styles.labelSmall!.copyWith(color: Palette.glow, letterSpacing: 0.2),
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 12),
                        Text(title, style: styles.headlineMedium!.copyWith(color: Colors.white)),
                        const SizedBox(height: 8),
                        if (showHighlights)
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                            decoration: BoxDecoration(
                              color: Colors.white.withValues(alpha: 0.12),
                              borderRadius: BorderRadius.circular(12),
                              border: Border.all(color: Colors.white.withValues(alpha: 0.16)),
                            ),
                            child: Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                const Icon(Icons.route_rounded, size: 16, color: Palette.glow),
                                const SizedBox(width: 8),
                                Flexible(
                                  child: Text(
                                    text,
                                    style: styles.labelMedium!.copyWith(color: const Color(0xFFF1F5F9)),
                                  ),
                                ),
                              ],
                            ),
                          )
                        else
                          Text(text, style: styles.bodyMedium!.copyWith(color: const Color(0xFFE2E8F0))),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _LanguageTile extends StatelessWidget {
  const _LanguageTile({required this.lang, required this.selected, required this.onTap});

  final AppLang lang;
  final bool selected;
  final VoidCallback onTap;

  String get _subtitle => switch (lang) {
    AppLang.en => 'International · USD / KHR',
    AppLang.km => 'កម្ពុជា · Khmer',
    AppLang.zh => '简体中文 · Chinese',
  };

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final styles = Theme.of(context).textTheme;
    return Material(
      color: selected ? p.accent : p.card,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(20),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: selected ? p.primary : p.border,
              width: selected ? 1.8 : 1,
            ),
            boxShadow: selected ? null : p.shadow,
          ),
          child: Row(
            children: [
              _LangFlagBadge(lang: lang),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(lang.label, style: styles.titleMedium!.copyWith(color: p.text)),
                    const SizedBox(height: 1),
                    Text(_subtitle, style: styles.bodySmall),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              AnimatedContainer(
                duration: const Duration(milliseconds: 180),
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: selected ? Palette.brand : Colors.transparent,
                  shape: BoxShape.circle,
                  border: Border.all(color: selected ? Palette.brand : p.border, width: 1.6),
                ),
                child: selected ? const Icon(Icons.check_rounded, size: 17, color: Colors.white) : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _LangFlagBadge extends StatelessWidget {
  const _LangFlagBadge({required this.lang});

  final AppLang lang;

  @override
  Widget build(BuildContext context) => ClipOval(
    child: SizedBox(
      width: 40,
      height: 40,
      child: CustomPaint(painter: _FlagPainter(lang)),
    ),
  );
}

class _FlagPainter extends CustomPainter {
  const _FlagPainter(this.lang);

  final AppLang lang;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;
    final paint = Paint()..isAntiAlias = true;
    switch (lang) {
      case AppLang.km:
        // Cambodia flag: blue top/bottom, crimson center, white stylized temple silhouette
        paint.color = const Color(0xFF032EA1);
        canvas.drawRect(Rect.fromLTWH(0, 0, w, h), paint);
        paint.color = const Color(0xFFE00025);
        canvas.drawRect(Rect.fromLTWH(0, h * 0.26, w, h * 0.48), paint);
        paint.color = Colors.white;
        // Three-tower Angkor silhouette
        canvas.drawRect(Rect.fromLTWH(w * 0.28, h * 0.50, w * 0.44, h * 0.14), paint);
        canvas.drawRect(Rect.fromLTWH(w * 0.45, h * 0.34, w * 0.10, h * 0.18), paint);
        canvas.drawRect(Rect.fromLTWH(w * 0.33, h * 0.40, w * 0.08, h * 0.12), paint);
        canvas.drawRect(Rect.fromLTWH(w * 0.59, h * 0.40, w * 0.08, h * 0.12), paint);
      case AppLang.en:
        // UK / English Union Jack simplified geometric emblem
        paint.color = const Color(0xFF012169);
        canvas.drawRect(Rect.fromLTWH(0, 0, w, h), paint);
        final whiteDiag = Paint()
          ..color = Colors.white
          ..strokeWidth = w * 0.16
          ..isAntiAlias = true;
        canvas.drawLine(Offset.zero, Offset(w, h), whiteDiag);
        canvas.drawLine(Offset(w, 0), Offset(0, h), whiteDiag);
        final redDiag = Paint()
          ..color = const Color(0xFFC8102E)
          ..strokeWidth = w * 0.07
          ..isAntiAlias = true;
        canvas.drawLine(Offset.zero, Offset(w, h), redDiag);
        canvas.drawLine(Offset(w, 0), Offset(0, h), redDiag);
        paint.color = Colors.white;
        canvas.drawRect(Rect.fromLTWH(0, h * 0.37, w, h * 0.26), paint);
        canvas.drawRect(Rect.fromLTWH(w * 0.37, 0, w * 0.26, h), paint);
        paint.color = const Color(0xFFC8102E);
        canvas.drawRect(Rect.fromLTWH(0, h * 0.42, w, h * 0.16), paint);
        canvas.drawRect(Rect.fromLTWH(w * 0.42, 0, w * 0.16, h), paint);
      case AppLang.zh:
        // China flag: crimson field with gold stars
        paint.color = const Color(0xFFDE2910);
        canvas.drawRect(Rect.fromLTWH(0, 0, w, h), paint);
        paint.color = const Color(0xFFFFDE00);
        canvas.drawCircle(Offset(w * 0.34, h * 0.38), w * 0.13, paint);
        canvas.drawCircle(Offset(w * 0.56, h * 0.24), w * 0.045, paint);
        canvas.drawCircle(Offset(w * 0.64, h * 0.34), w * 0.045, paint);
        canvas.drawCircle(Offset(w * 0.64, h * 0.46), w * 0.045, paint);
        canvas.drawCircle(Offset(w * 0.56, h * 0.55), w * 0.045, paint);
    }
  }

  @override
  bool shouldRepaint(covariant _FlagPainter old) => old.lang != lang;
}

class _TrustPill extends StatelessWidget {
  const _TrustPill({required this.icon, required this.label, required this.color, required this.style});

  final IconData icon;
  final String label;
  final Color color;
  final TextStyle style;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Icon(icon, size: 15, color: Palette.brand),
      const SizedBox(width: 5),
      Flexible(child: Text(label, style: style.copyWith(color: color))),
    ],
  );
}
