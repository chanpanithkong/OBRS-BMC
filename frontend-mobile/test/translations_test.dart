import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:obrs_mobile/core/api_client.dart';

/// Every text in the code that a passenger can see: tr('…'), tx('…') and the fallback of explain(…, '…').
Set<String> textsInCode() {
  const single = r"'((?:[^'\\$]|\\.)*)'";
  const double = r'"((?:[^"\\$]|\\.)*)"';
  final calls = [
    RegExp('\\b(?:tr|tx)\\(\\s*(?:$single|$double)\\s*,?\\s*\\)'),
    RegExp('\\bexplain\\(\\s*\\w+,\\s*(?:$single|$double)'),
    RegExp('\\}, (?:$single|$double)\\);'), // _run(() async { … }, 'fallback')
  ];
  final texts = <String>{};
  for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
    if (!file.path.endsWith('.dart')) continue;
    final code = file.readAsStringSync();
    for (final call in calls) {
      for (final m in call.allMatches(code)) {
        texts.add((m[1] ?? m[2])!.replaceAllMapped(RegExp(r'\\(.)'), (e) => e[1]!));
      }
    }
  }
  return texts;
}

void main() {
  final texts = {...textsInCode(), ApiClient.noConnection};

  test('finds the texts', () => expect(texts.length, greaterThan(150)));

  for (final lang in ['km', 'zh']) {
    test('every text has a $lang translation', () {
      final known = {
        for (final name in [lang, 'app_$lang'])
          ...(jsonDecode(File('assets/locales/$name.json').readAsStringSync()) as Map).keys,
      };
      expect((texts.difference(known).toList()..sort()).join('\n'), isEmpty);
    });
  }
}
