import 'package:material_ui/material_ui.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../core/config.dart';
import '../core/format.dart';
import '../core/i18n.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import '../widgets/page_frame.dart';
import '../widgets/server_address.dart';
import '../widgets/ui.dart';
import 'sign_in_screen.dart';

class AccountScreen extends StatelessWidget {
  const AccountScreen({super.key});

  @override
  Widget build(BuildContext context) =>
      context.app.signedIn ? _Account(key: ValueKey(context.app.principalType)) : const SignInScreen();
}

/// Language and light/dark. Useful with and without an account.
class AppSettings extends StatelessWidget {
  const AppSettings({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    return Section(
      title: app.tr('App Settings'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          FieldLabel(app.tr('Language')),
          Segmented(value: app.lang, options: [for (final l in AppLang.values) (l, l.label)], onChanged: app.setLang),
          const SizedBox(height: 14),
          FieldLabel(app.tr('Appearance')),
          Segmented(
            value: app.themeMode,
            options: [
              (ThemeMode.system, app.tr('Same as phone')),
              (ThemeMode.light, app.tr('Light')),
              (ThemeMode.dark, app.tr('Dark')),
            ],
            onChanged: app.setThemeMode,
          ),
        ],
      ),
    );
  }
}

class _Account extends StatefulWidget {
  const _Account({super.key});

  @override
  State<_Account> createState() => _AccountState();
}

class _AccountState extends State<_Account> with AppAccess {
  List<Json> _preferences = const [];
  List<Json> _sessions = const [];
  String _currentSession = '';
  final _oldPassword = TextEditingController();
  final _newPassword = TextEditingController();
  bool _savingPassword = false;
  ({Tone tone, String text})? _passwordMessage;
  String _problem = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _oldPassword.dispose();
    _newPassword.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final sessions = await api.get('/auth/sessions');
      final preferences = app.isPassenger
          ? await api.get('/preferences', query: {'page_size': '20'})
          : const <String, dynamic>{};
      if (!mounted) return;
      setState(() {
        _sessions = jsonList(sessions['items']).where((s) => s['revoked_at'] == null).toList();
        _currentSession = '${sessions['current_session_id'] ?? ''}';
        _preferences = jsonList(preferences['items']);
        _problem = '';
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _problem = explain(e, ApiClient.noConnection));
    }
  }

  Future<void> _do(Future<void> Function() work) async {
    try {
      await work();
      await _load();
    } on ApiException catch (e) {
      if (mounted) setState(() => _problem = explain(e, 'That did not work. Try again.'));
    }
  }

  Future<void> _savePassword() async {
    setState(() {
      _savingPassword = true;
      _passwordMessage = null;
    });
    ({Tone tone, String text}) message;
    try {
      await api.post('/auth/password', {'current_password': _oldPassword.text, 'new_password': _newPassword.text});
      _oldPassword.clear();
      _newPassword.clear();
      message = (tone: Tone.success, text: tr('Password updated successfully'));
    } catch (e) {
      message = (tone: Tone.danger, text: explain(e, 'That did not work. Try again.'));
    }
    if (!mounted) return;
    setState(() {
      _savingPassword = false;
      _passwordMessage = message;
    });
  }

  Future<void> _signOut() async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(context.tr('Sign Out')),
        content: Text(context.tr('The ticket saved on this phone is removed too. You can sign in again to see it.')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(context.tr('Cancel'))),
          TextButton(onPressed: () => Navigator.pop(context, true), child: Text(context.tr('Sign Out'))),
        ],
      ),
    );
    if (sure == true) await app.signOut();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final user = app.user ?? const {};
    final name = '${user['full_name'] ?? user['email'] ?? user['phone'] ?? ''}';
    final length = _newPassword.text.length;
    return PageFrame(
      title: tr('My Account'),
      onRefresh: _load,
      children: [
        if (_problem.isNotEmpty) Notice(_problem),
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(gradient: Palette.night, borderRadius: BorderRadius.circular(24)),
          child: Row(
            children: [
              Container(
                width: 60,
                height: 60,
                alignment: Alignment.center,
                decoration: const BoxDecoration(color: Palette.brand, shape: BoxShape.circle),
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(
                    name.isEmpty ? '?' : name.characters.first.toUpperCase(),
                    style: text.headlineSmall!.copyWith(color: Colors.white),
                  ),
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(name, style: text.titleLarge!.copyWith(color: Colors.white)),
                    for (final line in [
                      for (final contact in [user['email'], user['phone']])
                        if (contact != null && contact != name) '$contact',
                      if (!app.isPassenger) tr('Guest, without an account'),
                    ])
                      Text(line, style: text.bodySmall!.copyWith(color: const Color(0xFFCBD5E1))),
                  ],
                ),
              ),
            ],
          ),
        ),
        const AppSettings(),
        if (AppConfig.canChangeServer) const ServerAddress(),
        if (app.isPassenger)
          Section(
            title: tr('Communication & Alert Preferences'),
            child: Column(
              children: [
                Material(
                  type: MaterialType.transparency,
                  child: SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(tr('Mobile Push Notifications'), style: text.titleSmall),
                    subtitle: Text(tr('Boarding reminders and coach delay alerts'), style: text.bodySmall),
                    value: _preferences.any((p) => p['purpose'] == 'push_notifications' && p['allowed'] == true),
                    onChanged: (v) => _do(
                      () => api.post('/devices/push-token', {'enabled': v, 'platform': 'mobile'}),
                    ),
                  ),
                ),
                for (final pref in _preferences.where((p) => p['purpose'] != 'push_notifications'))
                  Material(
                    type: MaterialType.transparency,
                    child: SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(
                        pref['purpose'] == 'service'
                            ? tr('Service & Disruption Alerts')
                            : tr('Promotional Fare Offers'),
                        style: text.titleSmall,
                      ),
                      subtitle: Text(pref['channel'] == 'sms' ? tr('Phone') : tr('Email'), style: text.bodySmall),
                      value: pref['allowed'] == true,
                      onChanged: (v) => _do(
                        () =>
                            api.patch('/preferences/${pref['id']}', {'allowed': v, 'row_version': pref['row_version']}),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        if (app.isPassenger && user['has_password'] != false)
          Section(
            title: tr('Update Password'),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                AppField(
                  label: tr('Current Password'),
                  controller: _oldPassword,
                  password: true,
                  autofill: const [AutofillHints.password],
                  onChanged: (_) => setState(() {}),
                ),
                const SizedBox(height: 12),
                AppField(
                  label: tr('New Password (8 characters or more)'),
                  controller: _newPassword,
                  password: true,
                  autofill: const [AutofillHints.newPassword],
                  onChanged: (_) => setState(() {}),
                ),
                if (length > 0) ...[
                  const SizedBox(height: 8),
                  length >= 12
                      ? StatusBadge(tr('Strong'), tone: Tone.success)
                      : length >= 8
                      ? StatusBadge(tr('Good'), tone: Tone.info)
                      : StatusBadge(tr('Weak'), tone: Tone.warning),
                ],
                if (_passwordMessage != null) ...[
                  const SizedBox(height: 12),
                  Notice(_passwordMessage!.text, tone: _passwordMessage!.tone),
                ],
                const SizedBox(height: 14),
                AppButton(
                  label: tr('Update Password'),
                  icon: Icons.key_outlined,
                  busy: _savingPassword,
                  onPressed: length >= 8 && _oldPassword.text.isNotEmpty ? _savePassword : null,
                ),
              ],
            ),
          ),
        if (_sessions.isNotEmpty)
          Section(
            title: tr('Where You Are Signed In'),
            description: tr('Sign out a device you do not know'),
            child: Column(
              children: [
                for (final s in _sessions)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: Row(
                      children: [
                        const IconTile(Icons.devices_rounded, tone: Tone.neutral),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                s['id'] == _currentSession ? tr('This phone') : tr('Another device'),
                                style: text.titleSmall,
                              ),
                              Text(
                                [
                                  if (s['created_at'] != null) formatDateTime('${s['created_at']}', app.zone),
                                  if (s['ip_address'] != null) '${s['ip_address']}',
                                ].join(' · '),
                                style: text.bodySmall,
                              ),
                            ],
                          ),
                        ),
                        if (s['id'] != _currentSession)
                          AppButton(
                            label: tr('Sign Out'),
                            small: true,
                            kind: ButtonKind.outline,
                            onPressed: () => _do(() => api.post('/sessions/${s['id']}/logout')),
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        AppButton(
          label: tr('Sign Out'),
          icon: Icons.logout_rounded,
          kind: ButtonKind.outline,
          wide: true,
          onPressed: _signOut,
        ),
      ],
    );
  }
}
