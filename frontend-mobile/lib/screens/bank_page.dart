import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';

/// True when the bank sends the passenger back to the website's result page for this payment.
bool isBankReturn(Uri url, String intentId) =>
    url.path.endsWith('/checkout/return') && url.queryParameters['intent_id'] == intentId;

/// Shows the bank's own payment page and returns when the bank is done or the passenger closes it.
/// The result never comes from here: only the server knows it.
Future<void> openBankPage(BuildContext context, Json payment) async {
  final url = Uri.parse('${payment['url']}');
  final inApp = !kIsWeb && (defaultTargetPlatform == .android || defaultTargetPlatform == .iOS);
  if (!inApp) {
    await launchUrl(url, mode: LaunchMode.externalApplication);
    return;
  }
  await Navigator.push(
    context,
    MaterialPageRoute<void>(
      fullscreenDialog: true,
      builder: (_) => _BankPage(url: url, intentId: '${payment['intent_id']}'),
    ),
  );
}

class _BankPage extends StatefulWidget {
  const _BankPage({required this.url, required this.intentId});

  final Uri url;
  final String intentId;

  @override
  State<_BankPage> createState() => _BankPageState();
}

class _BankPageState extends State<_BankPage> with AppAccess {
  late final WebViewController _web;
  String _host = '';
  bool _loading = true;
  bool _closed = false;

  @override
  void initState() {
    super.initState();
    _host = widget.url.host;
    _web = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setNavigationDelegate(
        NavigationDelegate(
          onNavigationRequest: _decide,
          onPageStarted: (url) => setState(() {
            _loading = true;
            _host = Uri.tryParse(url)?.host ?? _host;
          }),
          onPageFinished: (_) => setState(() => _loading = false),
        ),
      )
      ..loadRequest(widget.url);
  }

  Future<NavigationDecision> _decide(NavigationRequest request) async {
    final url = Uri.tryParse(request.url);
    if (url == null) return NavigationDecision.prevent;
    if (isBankReturn(url, widget.intentId)) {
      if (mounted && !_closed) {
        _closed = true;
        Navigator.pop(context);
      }
      return NavigationDecision.prevent;
    }
    if (url.isScheme('http') || url.isScheme('https') || url.isScheme('about')) return NavigationDecision.navigate;
    // abamobilebank://, bakong:// and the like open the bank's app
    var opened = false;
    try {
      opened = await launchUrl(url, mode: LaunchMode.externalApplication);
    } catch (_) {
      opened = false;
    }
    if (!opened && mounted) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(tr('That bank app is not installed on this phone.'))));
    }
    return NavigationDecision.prevent;
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(tr('Payment')),
          // The passenger can see whose page this is before typing a card number
          Text(_host, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
      bottom: _loading
          ? const PreferredSize(preferredSize: Size.fromHeight(3), child: LinearProgressIndicator(minHeight: 3))
          : null,
    ),
    body: SafeArea(child: WebViewWidget(controller: _web)),
  );
}
