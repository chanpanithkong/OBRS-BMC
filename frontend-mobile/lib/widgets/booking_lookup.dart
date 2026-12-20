import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../screens/booking_screen.dart';
import 'contact_code.dart';
import 'ui.dart';

/// Opens a booking by its code. A visitor first proves it is theirs with a code sent to its contact.
class BookingLookup extends StatefulWidget {
  const BookingLookup({super.key});

  @override
  State<BookingLookup> createState() => _BookingLookupState();
}

class _BookingLookupState extends State<BookingLookup> with AppAccess {
  final _pnr = TextEditingController();
  final _contact = TextEditingController();
  final _code = TextEditingController();

  /// `id`, the `pnr` it was asked for, and on a demo server the code itself.
  ({String id, String pnr, String preview})? _challenge;
  bool _otherBooking = false;
  bool _busy = false;
  String _problem = '';

  bool get _needsCode => !app.signedIn || _otherBooking;
  String get _wanted => _pnr.text.trim().toUpperCase();
  bool get _codeSent => _challenge != null && _challenge!.pnr == _wanted;

  @override
  void dispose() {
    _pnr.dispose();
    _contact.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final pnr = _wanted;
    if (pnr.isEmpty) return setState(() => _problem = tr('Enter the booking code.'));
    if (_needsCode && _contact.text.trim().isEmpty) {
      return setState(() => _problem = tr('Please enter your email address or phone number.'));
    }
    FocusScope.of(context).unfocus();
    // Signing the guest in rebuilds the page this form is on, so keep the way to the next page
    final navigator = Navigator.of(context);
    final withCode = _needsCode;
    setState(() {
      _busy = true;
      _problem = '';
    });
    try {
      if (withCode && !_codeSent) {
        final res = await api.post('/auth/challenge', {
          'pnr': pnr,
          'contact_value': _contact.text.trim(),
          'action': 'retrieve',
        }, false);
        if (!mounted) return;
        setState(() {
          _code.clear();
          _challenge = (id: '${res['challenge_id']}', pnr: pnr, preview: '${res['challenge_code_preview'] ?? ''}');
        });
        return;
      }
      if (withCode) {
        final auth = await api.post('/auth/challenge', {'challenge_id': _challenge!.id, 'code': _code.text}, false);
        await app.signIn(auth, guestContact: _contact.text.trim());
      }
      final booking = await app.retrieveBooking(pnr);
      if (mounted) {
        setState(() {
          _challenge = null;
          _otherBooking = false;
        });
      }
      unawaited(
        navigator.push(
          MaterialPageRoute<void>(
            builder: (_) => BookingScreen(pnr: pnr, booking: booking),
          ),
        ),
      );
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        // A guest is signed in for one booking only; another one needs its own code
        if (!withCode && app.principalType == 'guest' && !e.unreachable) {
          _otherBooking = true;
          _problem = tr('Enter the email or phone number of this booking to open it.');
        } else {
          _problem = explain(e, 'The booking could not be opened.');
        }
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      AppField(
        label: tr('Booking Code (PNR)'),
        controller: _pnr,
        capitals: true,
        hint: 'OB7K4M',
        onChanged: (_) => setState(() {}),
        onSubmitted: _needsCode ? null : _submit,
      ),
      if (_needsCode) ...[
        const SizedBox(height: 12),
        AppField(
          label: tr('Booking Contact (Email or Phone)'),
          controller: _contact,
          hint: 'name@example.com',
          keyboard: TextInputType.emailAddress,
          onChanged: (_) => setState(() => _challenge = null),
          onSubmitted: _submit,
        ),
      ],
      if (_needsCode && _codeSent) ...[
        const SizedBox(height: 12),
        AppField(
          label: tr('6-Digit Code'),
          controller: _code,
          code: true,
          hint: '123456',
          onChanged: (_) => setState(() {}),
          onSubmitted: _submit,
        ),
        const SizedBox(height: 4),
        Text(
          tr('If the booking and contact match, we have sent you a code.'),
          style: Theme.of(context).textTheme.bodySmall,
        ),
        TextButton(onPressed: () => setState(() => _challenge = null), child: Text(tr('Send a new code'))),
        if (_challenge!.preview.isNotEmpty) DemoCode(_challenge!.preview),
      ],
      if (_problem.isNotEmpty) ...[const SizedBox(height: 12), Notice(_problem)],
      const SizedBox(height: 14),
      AppButton(
        label: _busy
            ? tr('Please wait...')
            : _needsCode && !_codeSent
            ? tr('Send Code')
            : tr('Open Booking'),
        icon: Icons.search,
        wide: true,
        busy: _busy,
        onPressed: _needsCode && _codeSent && _code.text.length != 6 ? null : _submit,
      ),
    ],
  );
}
