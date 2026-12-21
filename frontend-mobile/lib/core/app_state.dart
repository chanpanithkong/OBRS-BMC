import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:material_ui/material_ui.dart' show ThemeMode;

import '../models/booking_flow.dart';
import 'api_client.dart';
import 'config.dart';
import 'i18n.dart';
import 'storage.dart';

enum AppTab { home, search, trips, ticket, account }

/// Who is signed in, language and theme, and the purchase in progress.
class AppState extends ChangeNotifier {
  AppState({required this.api, required this.storage, required this.translations}) {
    api.onSessionEnded = _clearSession;
    final server = storage.read(_serverKey);
    if (AppConfig.canChangeServer && server != null) api.serverUrl = server;
    final languages = AppLang.values.asNameMap();
    lang =
        languages[storage.read(_langKey)] ??
        languages[WidgetsBinding.instance.platformDispatcher.locale.languageCode] ??
        AppLang.en;
    welcomed = storage.read(_welcomedKey) != null;
    themeMode = ThemeMode.values.asNameMap()[storage.read(_themeKey)] ?? ThemeMode.system;
  }

  static const _serverKey = 'obrs_server';
  static const _welcomedKey = 'obrs_welcomed';
  static const _langKey = 'obrs_locale';
  static const _themeKey = 'obrs_theme';
  static const _profileKey = 'obrs_profile';
  static const _lastBookingKey = 'obrs_last_booking';
  static const _checkoutKey = 'obrs_checkout';
  static const _paymentKey = 'obrs_pending_payment';

  final ApiClient api;
  final AppStorage storage;
  final Translations translations;

  late AppLang lang;
  late ThemeMode themeMode;

  /// False on the first start: the app then asks for the language and offers to sign in.
  late bool welcomed;

  /// `passenger`, `guest` (opened one booking with a code) or null.
  String? principalType;
  Json? user;
  Json? operator;

  /// The booking opened last. Its tickets can be shown without internet.
  Json? lastBooking;
  Checkout? checkout;

  /// `intent_id`, `url`: a payment started on the bank's page whose result is not known yet.
  Json? pendingPayment;

  AppTab tab = AppTab.home;

  /// Places to travel between, once loaded.
  List<Json> stations = const [];

  /// The last search started from another page.
  SearchRequest? searchRequest;

  /// Goes up whenever the list of bookings may have changed.
  int bookingsVersion = 0;

  bool get signedIn => principalType != null;
  bool get isPassenger => principalType == 'passenger';
  String? get zone => operator?['default_zone'] as String?;

  String tr(String key) => translations.text(key, lang);
  String trStatus(Object? status) => translations.status('${status ?? ''}', lang);

  /// The Khmer name of a place when there is one, else the translated English name.
  String place(Object? name, Object? nameKm) =>
      lang == AppLang.km && nameKm is String && nameKm.isNotEmpty ? nameKm : tr('${name ?? ''}');

  /// Shows what the phone remembers at once, then checks it with the server.
  Future<void> start() async {
    await api.loadTokens();
    lastBooking = storage.readJson(_lastBookingKey);
    pendingPayment = storage.readJson(_paymentKey);
    try {
      final saved = storage.readJson(_checkoutKey);
      checkout = saved == null ? null : Checkout.fromJson(saved);
    } catch (_) {
      await saveCheckout(null); // written by another version of the app
    }
    if (!api.hasToken) return;
    welcomed = true; // signed in with a version that had no welcome
    final profile = storage.readJson(_profileKey);
    if (profile != null) _applyProfile(profile);
    unawaited(refreshProfile());
  }

  Future<void> refreshProfile() async {
    if (!api.hasToken) return;
    try {
      final me = await api.get('/auth/me');
      if (me['principal_type'] == 'staff') return _clearSession();
      // For a guest the server only knows "Verified Guest"; keep the contact that was typed
      if (me['principal_type'] == 'guest' && user != null) me['user'] = user;
      _applyProfile(me);
      await _saveProfile();
      notifyListeners();
    } on ApiException catch (e) {
      // Only a refused session signs out; a missing connection does not
      if (e.refused) _clearSession();
    }
  }

  void finishWelcome() {
    welcomed = true;
    unawaited(storage.write(_welcomedKey, 'yes'));
    notifyListeners();
  }

  /// Takes the answer of a sign-in or of a confirmed contact code.
  Future<void> signIn(Json auth, {String? guestContact, String fullName = ''}) async {
    await api.setTokens(auth['access_token'] as String?, auth['refresh_token'] as String?);
    _applyProfile(
      guestContact == null
          ? auth
          : {
              ...auth,
              'principal_type': 'guest',
              'user': {'email': guestContact, 'full_name': guestContact},
            },
    );
    if (fullName.isNotEmpty) {
      try {
        final saved = await api.patch('/accounts/${user!['id']}', {
          'full_name': fullName,
          'row_version': user!['row_version'],
        });
        user = {...user!, ...saved};
      } on ApiException {
        // Signed in all the same; the name is asked again when buying a ticket
      }
    }
    await _saveProfile();
    bookingsVersion++;
    notifyListeners();
    unawaited(refreshProfile());
  }

  Future<void> signOut() async {
    try {
      await api.post('/auth/logout');
    } on ApiException {
      // Without a connection the phone still forgets the account
    }
    _clearSession();
    lastBooking = null;
    await storage.write(_lastBookingKey, null);
    notifyListeners();
  }

  /// Nothing of the old server may reach the new one: not the sign-in, and not its bookings.
  Future<void> changeServer(String url) async {
    if (!AppConfig.canChangeServer || url == api.serverUrl) return;
    await api.setTokens(null, null);
    api.serverUrl = url;
    operator = null;
    lastBooking = null;
    stations = const [];
    searchRequest = null;
    _clearSession();
    await storage.write(_lastBookingKey, null);
    await storage.write(_serverKey, url);
  }

  void _applyProfile(Json data) {
    principalType = data['principal_type'] as String? ?? 'passenger';
    user = data['user'] as Json?;
    operator = data['operator'] as Json? ?? operator;
  }

  Future<void> _saveProfile() =>
      storage.writeJson(_profileKey, {'principal_type': principalType, 'user': user, 'operator': operator});

  /// The saved ticket stays: a sign-in may end on the server just before the passenger boards.
  void _clearSession() {
    principalType = null;
    user = null;
    checkout = null;
    pendingPayment = null;
    bookingsVersion++;
    unawaited(api.setTokens(null, null));
    for (final key in [_profileKey, _checkoutKey, _paymentKey]) {
      unawaited(storage.write(key, null));
    }
    notifyListeners();
  }

  void setLang(AppLang value) {
    lang = value;
    unawaited(storage.write(_langKey, value.name));
    notifyListeners();
  }

  void setThemeMode(ThemeMode value) {
    themeMode = value;
    unawaited(storage.write(_themeKey, value.name));
    notifyListeners();
  }

  void setOperator(Json? value) {
    operator = value ?? operator;
    notifyListeners();
  }

  void openTab(AppTab value) {
    tab = value;
    notifyListeners();
  }

  Future<void> loadStations() async {
    if (stations.isNotEmpty) return;
    try {
      stations = jsonList((await api.get('/public/stations', auth: false))['items']);
      notifyListeners();
    } on ApiException {
      // The next page that needs them asks again
    }
  }

  void search(SearchRequest request) {
    searchRequest = request;
    openTab(AppTab.search);
  }

  Future<Json> retrieveBooking(String pnr) async {
    final booking = await api.post('/bookings/retrieve', {'pnr': pnr});
    saveLastBooking(booking);
    return booking;
  }

  void saveLastBooking(Json booking) {
    lastBooking = booking;
    unawaited(storage.writeJson(_lastBookingKey, booking));
    notifyListeners();
  }

  void bookingsChanged() {
    bookingsVersion++;
    notifyListeners();
  }

  Future<void> saveCheckout(Checkout? value) async {
    checkout = value;
    await storage.writeJson(_checkoutKey, value?.toJson());
  }

  Future<void> savePendingPayment(Json? value) async {
    pendingPayment = value;
    await storage.writeJson(_paymentKey, value);
  }
}

class AppScope extends InheritedNotifier<AppState> {
  const AppScope({super.key, required AppState super.notifier, required super.child});
}

extension AppContext on BuildContext {
  /// Rebuilds the widget when the state changes. For use in `build`.
  AppState get app => dependOnInheritedWidgetOfExactType<AppScope>()!.notifier!;
  String tr(String key) => app.tr(key);
}

/// Gives a screen's state the app state, also after an `await`, and redraws it on changes.
mixin AppAccess<T extends StatefulWidget> on State<T> {
  late final AppState app = context.getInheritedWidgetOfExactType<AppScope>()!.notifier!;
  ApiClient get api => app.api;
  String tr(String key) => app.tr(key);

  /// The server's own sentence for a problem, translated when we have it.
  String explain(Object error, String fallback) =>
      tr(error is ApiException && error.message.isNotEmpty ? error.message : fallback);

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    context.app;
  }
}

/// Marks a sentence that is translated later, so the translation test finds it.
String tx(String text) => text;
