import 'package:material_ui/material_ui.dart';

import 'core/app_state.dart';
import 'core/theme.dart';
import 'screens/account_screen.dart';
import 'screens/home_screen.dart';
import 'screens/payment_result_screen.dart';
import 'screens/search_screen.dart';
import 'screens/ticket_screen.dart';
import 'screens/trips_screen.dart';
import 'screens/welcome_screen.dart';

class ObrsApp extends StatelessWidget {
  const ObrsApp({super.key, required this.state});

  final AppState state;

  @override
  Widget build(BuildContext context) => AppScope(
    notifier: state,
    child: Builder(
      builder: (context) {
        final app = context.app;
        return MaterialApp(
          title: 'ICT BMC Express',
          debugShowCheckedModeBanner: false,
          locale: Locale(app.lang.name),
          supportedLocales: const [Locale('en'), Locale('km'), Locale('zh')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          theme: buildTheme(Brightness.light, app.lang),
          darkTheme: buildTheme(Brightness.dark, app.lang),
          themeMode: app.themeMode,
          // Another server: every page starts again
          home: app.welcomed ? MainShell(key: ValueKey(app.api.serverUrl)) : const WelcomeScreen(),
        );
      },
    ),
  );
}

/// The five main pages. Each is built on its first visit and then keeps its place.
class MainShell extends StatefulWidget {
  const MainShell({super.key});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> with AppAccess {
  final Set<AppTab> _visited = {};

  @override
  void initState() {
    super.initState();
    // The app was closed while the passenger was paying at the bank
    final payment = app.pendingPayment;
    if (payment != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) Navigator.push(context, PaymentResultScreen.route(payment));
      });
    }
  }

  Widget _page(AppTab tab) => switch (tab) {
    AppTab.home => const HomeScreen(),
    AppTab.search => SearchScreen(key: ValueKey(app.searchRequest), request: app.searchRequest),
    AppTab.trips => TripsScreen(key: ValueKey(app.bookingsVersion)),
    AppTab.ticket => TicketScreen(key: ValueKey(app.principalType)),
    AppTab.account => const AccountScreen(),
  };

  @override
  Widget build(BuildContext context) {
    _visited.add(app.tab);
    NavigationDestination item(IconData icon, IconData selected, String label) =>
        NavigationDestination(icon: Icon(icon), selectedIcon: Icon(selected), label: label);
    return PopScope(
      canPop: app.tab == AppTab.home,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) app.openTab(AppTab.home);
      },
      child: Scaffold(
        // Pages scroll on behind the floating bar
        extendBody: true,
        body: IndexedStack(
          index: app.tab.index,
          children: [for (final tab in AppTab.values) _visited.contains(tab) ? _page(tab) : const SizedBox.shrink()],
        ),
        bottomNavigationBar: _FloatingBar(
          child: NavigationBar(
            selectedIndex: app.tab.index,
            onDestinationSelected: (i) => app.openTab(AppTab.values[i]),
            destinations: [
              item(Icons.home_outlined, Icons.home_rounded, tr('Home')),
              item(Icons.search_rounded, Icons.search_rounded, tr('Search')),
              item(Icons.confirmation_number_outlined, Icons.confirmation_number, tr('My Trips')),
              item(Icons.qr_code_2, Icons.qr_code_2, tr('Ticket')),
              item(Icons.person_outline_rounded, Icons.person_rounded, tr('Account')),
            ],
          ),
        ),
      ),
    );
  }
}

class _FloatingBar extends StatelessWidget {
  const _FloatingBar({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => SafeArea(
    top: false,
    minimum: const EdgeInsets.fromLTRB(12, 0, 12, 12),
    child: Center(
      heightFactor: 1,
      child: Container(
        constraints: const BoxConstraints(maxWidth: 520),
        decoration: context.colors.surface(radius: 26),
        clipBehavior: Clip.antiAlias,
        child: child,
      ),
    ),
  );
}
