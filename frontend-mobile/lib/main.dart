import 'package:flutter/widgets.dart';

import 'app.dart';
import 'core/api_client.dart';
import 'core/app_state.dart';
import 'core/config.dart';
import 'core/i18n.dart';
import 'core/storage.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final storage = await DeviceStorage.open();
  final app = AppState(
    api: ApiClient(serverUrl: AppConfig.serverUrl, storage: storage),
    storage: storage,
    translations: await Translations.load(),
  );
  await app.start();
  runApp(ObrsApp(state: app));
}
