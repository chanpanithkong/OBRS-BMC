import 'package:flutter/services.dart' show SystemUiOverlayStyle;
import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/i18n.dart';
import '../core/theme.dart';
import '../widgets/code_sign_in.dart';
import '../widgets/page_frame.dart';
import '../widgets/ui.dart';

/// The first start: the language, then signing in, which can be skipped.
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
      header: _Header(
        step: _signIn ? 1 : 0,
        title: _signIn ? tr('Sign in or create an account') : tr('Choose your language'),
        text: _signIn
            ? tr('Keep your tickets and trips together. No password needed.')
            : tr('You can change it at any time.'),
        onBack: _signIn && !_confirmed ? () => setState(() => _signIn = false) : null,
      ),
      children: _signIn ? _signInStep() : _languageStep(context),
    ),
  );

  List<Widget> _languageStep(BuildContext context) => [
    for (final lang in AppLang.values)
      ChoiceCard(
        selected: app.lang == lang,
        onTap: () => app.setLang(lang),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: Row(
            children: [
              Expanded(child: Text(lang.label, style: Theme.of(context).textTheme.titleMedium)),
              Icon(
                app.lang == lang ? Icons.check_circle_rounded : Icons.circle_outlined,
                color: app.lang == lang ? context.colors.primary : context.colors.border,
              ),
            ],
          ),
        ),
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
  ];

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

class _Header extends StatelessWidget {
  const _Header({required this.step, required this.title, required this.text, this.onBack});

  final int step;
  final String title;
  final String text;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final styles = Theme.of(context).textTheme;
    return AnnotatedRegion(
      value: SystemUiOverlayStyle.light,
      child: Container(
        width: double.infinity,
        decoration: const BoxDecoration(
          gradient: Palette.night,
          borderRadius: BorderRadius.vertical(bottom: Radius.circular(32)),
        ),
        child: SafeArea(
          bottom: false,
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 640),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        if (onBack != null)
                          IconButton(
                            tooltip: MaterialLocalizations.of(context).backButtonTooltip,
                            icon: const Icon(Icons.arrow_back_rounded, color: Colors.white),
                            onPressed: onBack,
                          )
                        else
                          const BrandMark(size: 44),
                        const Spacer(),
                        Semantics(
                          label: '${step + 1} / 2',
                          child: Row(
                            children: [
                              for (var i = 0; i < 2; i++)
                                Container(
                                  width: i == step ? 24 : 8,
                                  height: 8,
                                  margin: const EdgeInsets.only(left: 6),
                                  decoration: BoxDecoration(
                                    color: i == step ? Palette.glow : Colors.white24,
                                    borderRadius: BorderRadius.circular(4),
                                  ),
                                ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 26),
                    Text(title, style: styles.headlineSmall!.copyWith(color: Colors.white)),
                    const SizedBox(height: 6),
                    Text(text, style: styles.bodyMedium!.copyWith(color: const Color(0xFFCBD5E1))),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
