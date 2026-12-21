import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/config.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/booking_lookup.dart';
import '../widgets/code_sign_in.dart';
import '../widgets/contact_code.dart';
import '../widgets/page_frame.dart';
import '../widgets/server_address.dart';
import '../widgets/ui.dart';
import 'account_screen.dart';

enum _View { account, password, booking, reset }

class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key});

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> with AppAccess {
  _View _view = _View.account;
  final _email = TextEditingController();
  final _password = TextEditingController();
  List<Json> _operators = const [];
  String _operatorCode = 'PP01';
  bool _demo = false;
  bool _busy = false;
  String _problem = '';
  String _notice = '';

  @override
  void initState() {
    super.initState();
    _loadOperators();
    if (!kReleaseMode) _checkDemo();
  }

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _loadOperators() async {
    try {
      final items = jsonList((await api.get('/public/operators', auth: false))['items']);
      if (!mounted || items.isEmpty) return;
      setState(() {
        _operators = items;
        if (!items.any((o) => o['operator_code'] == _operatorCode)) _operatorCode = '${items.first['operator_code']}';
      });
    } on ApiException {
      // Signing in reports the problem
    }
  }

  /// A production server answers 404.
  Future<void> _checkDemo() async {
    try {
      await api.get('/auth/demo-totp', auth: false);
      if (mounted) setState(() => _demo = true);
    } on ApiException {
      // Not a demo server
    }
  }

  Future<void> _signIn() async {
    if (_email.text.trim().isEmpty || _password.text.isEmpty) {
      return setState(() => _problem = tr('Enter your email and password.'));
    }
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _problem = _notice = '';
    });
    try {
      final res = await api.post('/auth/login', {
        'operator_code': _operatorCode,
        'email': _email.text.trim(),
        'password': _password.text,
      }, false);
      if (res['principal_type'] != 'passenger') {
        if (mounted) setState(() => _problem = tr('This app is for passengers. Staff sign in on the operator website.'));
        return;
      }
      await app.signIn(res);
      app.openTab(AppTab.trips);
    } catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'That did not work. Try again.'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return PageFrame(
      title: tr('Passenger Sign In'),
      children: [
        if (_view == _View.reset)
          Section(
            title: tr('Forgot Your Password?'),
            child: _PasswordReset(
              operatorCode: _operatorCode,
              email: _email.text.trim(),
              onBack: () => setState(() => _view = _View.password),
              onDone: (email) => setState(() {
                _view = _View.password;
                _email.text = email;
                _password.clear();
                _problem = '';
                _notice = tr('Password changed. Sign in with the new one.');
              }),
            ),
          )
        else ...[
          Segmented(
            value: _view == _View.booking ? _View.booking : _View.account,
            options: [(_View.account, tr('Passenger Account')), (_View.booking, tr('Find by PNR'))],
            onChanged: (v) => setState(() => _view = v),
          ),
          if (_view == _View.booking)
            Section(
              title: tr('Find My Booking'),
              description: tr('Enter the booking code (PNR) from your email or SMS'),
              child: const BookingLookup(),
            )
          else if (_view == _View.account)
            Section(
              title: tr('Sign in or create an account'),
              description: tr('We send you a code. No password needed.'),
              child: Column(
                children: [
                  CodeSignIn(onSignedIn: () => app.openTab(AppTab.trips)),
                  const SizedBox(height: 4),
                  TextButton(
                    onPressed: () => setState(() => _view = _View.password),
                    child: Text(tr('Sign in with a password')),
                  ),
                ],
              ),
            )
          else
            Section(
              title: tr('Sign in with a password'),
              child: AutofillGroup(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (_notice.isNotEmpty) ...[Notice(_notice, tone: Tone.success), const SizedBox(height: 12)],
                    if (_operators.length > 1) ...[
                      SelectField(
                        label: tr('Bus Operator'),
                        value: _operatorCode,
                        choices: [
                          for (final o in _operators)
                            (
                              value: '${o['operator_code']}',
                              label: app.place(o['display_name'], o['display_name_km']),
                            ),
                        ],
                        onChanged: (v) => setState(() => _operatorCode = v),
                      ),
                      const SizedBox(height: 12),
                    ],
                    AppField(
                      label: tr('Account Email'),
                      controller: _email,
                      hint: 'name@example.com',
                      keyboard: TextInputType.emailAddress,
                      autofill: const [AutofillHints.username],
                    ),
                    const SizedBox(height: 12),
                    AppField(
                      label: tr('Password'),
                      controller: _password,
                      password: true,
                      autofill: const [AutofillHints.password],
                      onSubmitted: _signIn,
                    ),
                    Align(
                      alignment: Alignment.centerRight,
                      child: TextButton(
                        onPressed: () => setState(() => _view = _View.reset),
                        child: Text(tr('Forgot password?')),
                      ),
                    ),
                    if (_problem.isNotEmpty) ...[Notice(_problem), const SizedBox(height: 12)],
                    AppButton(
                      label: _busy ? tr('Verifying...') : tr('Sign In'),
                      icon: Icons.login,
                      wide: true,
                      busy: _busy,
                      onPressed: _signIn,
                    ),
                    if (!kReleaseMode && _demo) ...[
                      const SizedBox(height: 10),
                      AppButton(
                        label: tr('Sample Traveler Account'),
                        kind: ButtonKind.outline,
                        wide: true,
                        onPressed: () {
                          _email.text = 'passenger@pp01.obrs.kh';
                          _password.text = 'Obrs@2026!';
                          _signIn();
                        },
                      ),
                    ],
                    const SizedBox(height: 10),
                    Text(
                      tr('You can buy a ticket without an account.'),
                      textAlign: TextAlign.center,
                      style: text.bodySmall,
                    ),
                  ],
                ),
              ),
            ),
        ],
        const AppSettings(),
        if (AppConfig.canChangeServer) const ServerAddress(),
      ],
    );
  }
}

/// In two steps: a code to the account's email, then a new password with that code.
class _PasswordReset extends StatefulWidget {
  const _PasswordReset({required this.operatorCode, required this.email, required this.onBack, required this.onDone});

  final String operatorCode;
  final String email;
  final VoidCallback onBack;
  final ValueChanged<String> onDone;

  @override
  State<_PasswordReset> createState() => _PasswordResetState();
}

class _PasswordResetState extends State<_PasswordReset> with AppAccess {
  late final _email = TextEditingController(text: widget.email);
  final _code = TextEditingController();
  final _password = TextEditingController();
  final _repeat = TextEditingController();
  String _challengeId = '';
  String _preview = '';
  String _problem = '';
  bool _busy = false;

  @override
  void dispose() {
    for (final c in [_email, _code, _password, _repeat]) {
      c.dispose();
    }
    super.dispose();
  }

  String _check() {
    if (_email.text.trim().isEmpty) return tr('Please enter a valid email address.');
    if (_challengeId.isEmpty) return '';
    if (_code.text.length != 6) return tr('Please enter the 6-digit verification code.');
    if (_password.text.length < 8) return tr('The new password needs 8 characters or more.');
    if (_password.text != _repeat.text) return tr('The two passwords are not the same.');
    return '';
  }

  Future<void> _submit() async {
    final problem = _check();
    setState(() => _problem = problem);
    if (problem.isNotEmpty) return;
    setState(() => _busy = true);
    try {
      if (_challengeId.isEmpty) {
        final res = await api.post('/auth/password/forgot', {
          'operator_code': widget.operatorCode,
          'email': _email.text.trim(),
          'principal_type': 'passenger',
        }, false);
        if (!mounted) return;
        setState(() {
          _challengeId = '${res['challenge_id']}';
          _preview = '${res['challenge_code_preview'] ?? ''}';
        });
      } else {
        await api.post('/auth/password/reset', {
          'operator_code': widget.operatorCode,
          'challenge_id': _challengeId,
          'code': _code.text,
          'new_password': _password.text,
        }, false);
        if (mounted) widget.onDone(_email.text.trim());
      }
    } catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'That did not work. Try again.'));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final sent = _challengeId.isNotEmpty;
    const gap = SizedBox(height: 12);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          sent
              ? tr('If this email has an account, a 6-digit code is on its way. Enter it with your new password.')
              : tr('We send a 6-digit code to your account email.'),
          style: Theme.of(context).textTheme.bodySmall,
        ),
        gap,
        AppField(
          label: tr('Account Email'),
          controller: _email,
          enabled: !sent,
          hint: 'name@example.com',
          keyboard: TextInputType.emailAddress,
          autofill: const [AutofillHints.username],
        ),
        if (sent) ...[
          gap,
          AppField(label: tr('6-Digit Code'), controller: _code, code: true, hint: '123456'),
          if (_preview.isNotEmpty) DemoCode(_preview),
          gap,
          AppField(
            label: tr('New Password (8 characters or more)'),
            controller: _password,
            password: true,
            autofill: const [AutofillHints.newPassword],
          ),
          gap,
          AppField(
            label: tr('Repeat New Password'),
            controller: _repeat,
            password: true,
            autofill: const [AutofillHints.newPassword],
            onSubmitted: _submit,
          ),
        ],
        if (_problem.isNotEmpty) ...[gap, Notice(_problem)],
        const SizedBox(height: 14),
        AppButton(
          label: _busy
              ? tr('Please wait...')
              : sent
              ? tr('Save New Password')
              : tr('Send Code'),
          icon: Icons.key_outlined,
          wide: true,
          busy: _busy,
          onPressed: _submit,
        ),
        TextButton(onPressed: widget.onBack, child: Text(tr('Back to Sign In'))),
      ],
    );
  }
}
