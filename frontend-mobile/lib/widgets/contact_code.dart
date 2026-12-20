import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/theme.dart';
import 'ui.dart';

/// Confirms an email address or phone number with a 6-digit code.
class ContactCode extends StatefulWidget {
  const ContactCode({
    super.key,
    required this.channel,
    required this.contact,
    required this.verified,
    required this.onVerified,
    required this.onReset,
  });

  /// `email` or `sms`.
  final String channel;
  final String contact;
  final bool verified;

  /// Gets the sign-in the server gives for the confirmed contact.
  final Future<void> Function(String contact, String channel, Json auth) onVerified;
  final VoidCallback onReset;

  @override
  State<ContactCode> createState() => _ContactCodeState();
}

class _ContactCodeState extends State<ContactCode> with AppAccess {
  late String _channel = widget.channel;
  late final _contact = TextEditingController(text: widget.contact);
  final _code = TextEditingController();
  String _challengeId = '';
  String _preview = '';
  String _problem = '';
  bool _sending = false;
  bool _checking = false;
  int _wait = 0;
  Timer? _timer;

  @override
  void dispose() {
    _timer?.cancel();
    _contact.dispose();
    _code.dispose();
    super.dispose();
  }

  void _forgetCode() {
    _challengeId = '';
    _preview = '';
    _code.clear();
  }

  String _checkContact() {
    final value = _contact.text.trim();
    if (value.isEmpty) return tr('Please enter your email address or phone number.');
    if (_channel == 'email') {
      return RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(value) ? '' : tr('Please enter a valid email address.');
    }
    return value.replaceAll(RegExp(r'\D'), '').length >= 8
        ? ''
        : tr('Please enter a valid phone number (at least 8 digits).');
  }

  Future<void> _send() async {
    final problem = _checkContact();
    setState(() => _problem = problem);
    if (problem.isNotEmpty) return;
    setState(() => _sending = true);
    try {
      final res = await api.post('/auth/challenge', {
        'contact_value': _contact.text.trim(),
        'channel': _channel,
        'action': 'checkout',
      }, false);
      if (!mounted) return;
      setState(() {
        _forgetCode();
        _challengeId = '${res['challenge_id'] ?? ''}';
        _preview = '${res['challenge_code_preview'] ?? ''}';
        _wait = 30;
      });
      _timer?.cancel();
      _timer = Timer.periodic(const Duration(seconds: 1), (t) {
        setState(() => _wait--);
        if (_wait <= 0) t.cancel();
      });
    } catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'Failed to send verification code.'));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _confirm() async {
    if (_code.text.length != 6) return setState(() => _problem = tr('Please enter the 6-digit verification code.'));
    setState(() {
      _checking = true;
      _problem = '';
    });
    try {
      final auth = await api.post('/auth/challenge', {'challenge_id': _challengeId, 'code': _code.text}, false);
      await widget.onVerified(_contact.text.trim(), _channel, auth);
      if (mounted) setState(_forgetCode);
    } catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'Incorrect or expired verification code.'));
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final email = _channel == 'email';
    if (widget.verified) {
      return Notice(
        widget.contact,
        title: email ? tr('Email confirmed') : tr('Phone number confirmed'),
        tone: Tone.success,
        child: AppButton(
          label: tr('Change Contact'),
          small: true,
          kind: ButtonKind.outline,
          onPressed: () {
            setState(_forgetCode);
            widget.onReset();
          },
        ),
      );
    }
    final p = context.colors;
    final text = Theme.of(context).textTheme;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: p.muted.withValues(alpha: 0.4),
        border: Border.all(color: p.border),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(tr('Confirm Your Contact'), style: text.titleSmall),
          const SizedBox(height: 10),
          Segmented(
            value: _channel,
            options: [('email', tr('Email')), ('sms', tr('Phone'))],
            onChanged: (v) => setState(() {
              if (v == _channel) return;
              _channel = v;
              _contact.clear();
              _forgetCode();
              _problem = '';
            }),
          ),
          const SizedBox(height: 12),
          AppField(
            // A new field, so the phone shows the right keyboard
            key: ValueKey(_channel),
            label: email ? tr('Traveler Email Address') : tr('Traveler Phone Number'),
            controller: _contact,
            hint: email ? 'name@example.com' : '+855 ...',
            keyboard: email ? TextInputType.emailAddress : TextInputType.phone,
            autofill: [email ? AutofillHints.email : AutofillHints.telephoneNumber],
            onChanged: (_) {
              if (_challengeId.isNotEmpty) setState(_forgetCode);
            },
            onSubmitted: _send,
          ),
          const SizedBox(height: 10),
          AppButton(
            label: _wait > 0
                ? '${tr('Send Again')} ($_wait)'
                : _challengeId.isEmpty
                ? tr('Send Code')
                : tr('Send Again'),
            icon: Icons.send_outlined,
            kind: _challengeId.isEmpty ? ButtonKind.primary : ButtonKind.outline,
            wide: true,
            busy: _sending,
            onPressed: _wait > 0 ? null : _send,
          ),
          if (_challengeId.isNotEmpty) ...[
            const SizedBox(height: 14),
            AppField(
              label: email
                  ? tr('Enter the 6-digit code sent to your email:')
                  : tr('Enter the 6-digit code sent via SMS to your phone:'),
              controller: _code,
              code: true,
              hint: '123456',
              onChanged: (_) => setState(() {}),
              onSubmitted: _confirm,
            ),
            if (_preview.isNotEmpty) DemoCode(_preview),
            const SizedBox(height: 10),
            AppButton(
              label: _checking ? tr('Verifying...') : tr('Confirm Code'),
              icon: Icons.key_outlined,
              wide: true,
              busy: _checking,
              onPressed: _code.text.length == 6 ? _confirm : null,
            ),
          ],
          if (_problem.isNotEmpty) ...[const SizedBox(height: 12), Notice(_problem)],
        ],
      ),
    );
  }
}

/// The code itself. Only a demo server sends it along.
class DemoCode extends StatelessWidget {
  const DemoCode(this.code, {super.key});

  final String code;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(top: 6),
    child: SelectableText(
      '${context.tr('Demo code')}: $code',
      style: Theme.of(context).textTheme.labelMedium!.copyWith(color: context.colors.info),
    ),
  );
}
