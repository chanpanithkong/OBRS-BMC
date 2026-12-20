import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/config.dart';
import 'ui.dart';

/// Which server the app talks to. Shown in test builds only, see [AppConfig.canChangeServer].
class ServerAddress extends StatelessWidget {
  const ServerAddress({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    return Section(
      title: app.tr('Server address'),
      description: app.tr('Only test versions of the app show this.'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(app.api.serverUrl, style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: 12),
          AppButton(
            label: app.tr('Change server'),
            icon: Icons.dns_outlined,
            kind: ButtonKind.outline,
            onPressed: () => showDialog<void>(context: context, builder: (_) => const _ServerDialog()),
          ),
        ],
      ),
    );
  }
}

class _ServerDialog extends StatefulWidget {
  const _ServerDialog();

  @override
  State<_ServerDialog> createState() => _ServerDialogState();
}

class _ServerDialogState extends State<_ServerDialog> with AppAccess {
  late final _address = TextEditingController(text: api.serverUrl);
  bool _busy = false;
  String _problem = '';

  @override
  void dispose() {
    _address.dispose();
    super.dispose();
  }

  Future<void> _connect() async {
    if (_busy) return;
    final url = AppConfig.parseServer(_address.text);
    if (url == null) {
      return setState(() => _problem = tr('Enter an address such as 192.168.1.10:8080'));
    }
    setState(() {
      _busy = true;
      _problem = '';
    });
    final found = await api.answersAt(url);
    if (!mounted) return; // closed while checking: keep the old server
    if (!found) {
      return setState(() {
        _busy = false;
        _problem = tr('No booking server answers there. Check the address, and that the phone is on the same Wi-Fi.');
      });
    }
    final messenger = ScaffoldMessenger.of(context);
    final done = tr('Connected to the server');
    Navigator.pop(context);
    await app.changeServer(url);
    messenger.showSnackBar(SnackBar(content: Text(done)));
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(tr('Change server')),
    content: SizedBox(
      width: 400,
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            AppField(
              label: tr('Server address'),
              controller: _address,
              hint: '192.168.1.10:8080',
              keyboard: TextInputType.url,
              enabled: !_busy,
              onSubmitted: _connect,
            ),
            const SizedBox(height: 12),
            Text(
              tr('You are signed out, and the ticket saved on this phone is removed.'),
              style: Theme.of(context).textTheme.bodySmall,
            ),
            if (_problem.isNotEmpty) ...[const SizedBox(height: 12), Notice(_problem)],
          ],
        ),
      ),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: Text(tr('Cancel'))),
      TextButton(onPressed: _busy ? null : _connect, child: Text(_busy ? tr('Checking…') : tr('Connect'))),
    ],
  );
}
