import 'dart:convert';

import 'package:flutter/services.dart';

enum AppLang {
  en('English'),
  km('ភាសាខ្មែរ'),
  zh('中文');

  const AppLang(this.label);
  final String label;
}

/// English text is the key, as on the website. `km.json` and `zh.json` are copies of the
/// website's files; `app_km.json` and `app_zh.json` hold the sentences only this app uses.
class Translations {
  Translations(this._words);

  final Map<AppLang, Map<String, String>> _words;

  static Future<Translations> load([AssetBundle? bundle]) async {
    final assets = bundle ?? rootBundle;
    Future<Map<String, String>> read(String name) async =>
        (jsonDecode(await assets.loadString('assets/locales/$name.json')) as Map).cast<String, String>();
    return Translations({
      for (final lang in [AppLang.km, AppLang.zh])
        lang: {...await read(lang.name), ...await read('app_${lang.name}')},
    });
  }

  String text(String key, AppLang lang) {
    if (lang == AppLang.en || key.isEmpty) return key;
    final words = _words[lang]!;
    final clean = key.trim();
    return words[clean] ?? words[clean.toUpperCase().replaceAll(RegExp(r'\s+'), '_')] ?? key;
  }

  String status(String status, AppLang lang) {
    final clean = status.replaceAll('_', ' ');
    if (lang == AppLang.en) return clean;
    final words = _words[lang]!;
    return words[status.toUpperCase().replaceAll(RegExp(r'\s+'), '_')] ?? words[status] ?? text(clean, lang);
  }
}
