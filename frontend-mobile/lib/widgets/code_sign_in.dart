import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/dial_codes.dart';
import '../core/theme.dart';
import 'contact_code.dart';
import 'ui.dart';

enum _Step { contact, code, name }

/// Signs in, or opens an account, with a code sent to a phone number or email address. No password.
class CodeSignIn extends StatefulWidget {
  const CodeSignIn({super.key, this.onConfirmed, this.onSignedIn});

  /// The code was right: only the name is still asked.
  final VoidCallback? onConfirmed;
  final VoidCallback? onSignedIn;

  @override
  State<CodeSignIn> createState() => _CodeSignInState();
}

class _CodeSignInState extends State<CodeSignIn> with AppAccess {
  _Step _step = _Step.contact;
  bool _byPhone = true;
  String _country = 'KH';
  final _phone = TextEditingController();
  final _email = TextEditingController();
  final _code = TextEditingController();
  final _name = TextEditingController();

  String _contact = '';
  String _challengeId = '';
  String _preview = '';
  String _problem = '';
  bool _busy = false;
  int _wait = 0;
  Timer? _timer;

  /// The confirmed sign-in of a new passenger, kept until the name is given or skipped.
  Json _auth = const {};

  @override
  void dispose() {
    _timer?.cancel();
    for (final c in [_phone, _email, _code, _name]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _run(Future<void> Function() work, String fallback) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _problem = '';
    });
    try {
      await work();
    } on ApiException catch (e) {
      if (mounted) setState(() => _problem = explain(e, fallback));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _send() async {
    final dial = dialCodes.firstWhere((c) => c.code == _country).dial;
    final email = _email.text.trim();
    final contact = _byPhone
        ? fullPhone(dial, _phone.text)
        : RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(email)
        ? email
        : null;
    if (contact == null) {
      return setState(
        () => _problem = _byPhone
            ? tr('Please enter a valid phone number (at least 8 digits).')
            : tr('Please enter a valid email address.'),
      );
    }
    await _run(() async {
      final res = await api.post('/auth/passenger/code', {'contact': contact}, false);
      if (!mounted) return;
      _timer?.cancel();
      setState(() {
        _contact = '${res['contact'] ?? contact}';
        _challengeId = '${res['challenge_id']}';
        _preview = '${res['challenge_code_preview'] ?? ''}';
        _code.clear();
        _step = _Step.code;
        _wait = 30;
      });
      _timer = Timer.periodic(const Duration(seconds: 1), (t) {
        setState(() => _wait--);
        if (_wait <= 0) t.cancel();
      });
    }, 'Failed to send verification code.');
  }

  Future<void> _confirm() async {
    if (_code.text.length != 6) return setState(() => _problem = tr('Please enter the 6-digit verification code.'));
    await _run(() async {
      final auth = await api.post('/auth/passenger/verify', {
        'challenge_id': _challengeId,
        'code': _code.text,
        'locale': app.lang.name,
      }, false);
      if (!mounted) return;
      _auth = auth;
      if ('${(auth['user'] as Json?)?['full_name'] ?? ''}'.isEmpty) {
        setState(() => _step = _Step.name);
        widget.onConfirmed?.call();
      } else {
        await _finish();
      }
    }, 'Incorrect or expired verification code.');
  }

  /// May remove this form from the screen: nothing of it is used afterwards.
  Future<void> _finish([String name = '']) async {
    final done = widget.onSignedIn;
    await app.signIn(_auth, fullName: name);
    done?.call();
  }

  void _changeContact() => setState(() {
    _step = _Step.contact;
    _problem = '';
  });

  @override
  Widget build(BuildContext context) => AutofillGroup(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ...switch (_step) {
          _Step.contact => _contactStep(),
          _Step.code => _codeStep(context),
          _Step.name => _nameStep(),
        },
        if (_problem.isNotEmpty) ...[const SizedBox(height: 12), Notice(_problem)],
      ],
    ),
  );

  List<Widget> _contactStep() => [
    Segmented(
      value: _byPhone,
      options: [(true, tr('Phone')), (false, tr('Email'))],
      onChanged: (v) => setState(() {
        _byPhone = v;
        _problem = '';
      }),
    ),
    const SizedBox(height: 14),
    if (_byPhone) ...[
      SelectField(
        label: tr('Country'),
        icon: Icons.public_rounded,
        value: _country,
        choices: [for (final c in dialCodes) (value: c.code, label: '${tr(c.name)}  +${c.dial}')],
        onChanged: (v) => setState(() => _country = v),
      ),
      const SizedBox(height: 12),
    ],
    AppField(
      // A new field, so the phone shows the right keyboard
      key: ValueKey(_byPhone),
      label: _byPhone ? tr('Phone Number') : tr('Email Address'),
      controller: _byPhone ? _phone : _email,
      hint: _byPhone ? '12 345 678' : 'name@example.com',
      keyboard: _byPhone ? TextInputType.phone : TextInputType.emailAddress,
      autofill: [_byPhone ? AutofillHints.telephoneNumber : AutofillHints.email],
      onSubmitted: _send,
    ),
    const SizedBox(height: 14),
    AppButton(label: tr('Send Code'), icon: Icons.sms_outlined, wide: true, busy: _busy, onPressed: _send),
  ];

  List<Widget> _codeStep(BuildContext context) => [
    Text(tr('We sent a 6-digit code to'), style: Theme.of(context).textTheme.bodySmall),
    Text(_contact, style: Theme.of(context).textTheme.titleMedium),
    const SizedBox(height: 14),
    AppField(
      label: tr('Verification code'),
      controller: _code,
      code: true,
      hint: '123456',
      onChanged: (v) => v.length == 6 ? _confirm() : null,
      onSubmitted: _confirm,
    ),
    if (_preview.isNotEmpty) DemoCode(_preview),
    const SizedBox(height: 14),
    AppButton(label: tr('Confirm Code'), icon: Icons.check_rounded, wide: true, busy: _busy, onPressed: _confirm),
    const SizedBox(height: 6),
    Wrap(
      spacing: 8,
      children: [
        TextButton(onPressed: _busy ? null : _changeContact, child: Text(tr('Change Contact'))),
        TextButton(
          onPressed: _wait > 0 || _busy ? null : _send,
          child: Text(_wait > 0 ? '${tr('Send Again')} ($_wait)' : tr('Send Again')),
        ),
      ],
    ),
  ];

  List<Widget> _nameStep() => [
    Notice(_contact, title: tr('Welcome! Your account is ready.'), tone: Tone.success),
    const SizedBox(height: 14),
    AppField(
      label: tr('Your name, as on your ticket'),
      controller: _name,
      words: true,
      hint: 'Sok Dara',
      autofill: const [AutofillHints.name],
      onSubmitted: () => _run(() => _finish(_name.text.trim()), 'That did not work. Try again.'),
    ),
    const SizedBox(height: 14),
    AppButton(
      label: tr('Continue'),
      icon: Icons.arrow_forward_rounded,
      wide: true,
      busy: _busy,
      onPressed: () => _run(() => _finish(_name.text.trim()), 'That did not work. Try again.'),
    ),
  ];
}
