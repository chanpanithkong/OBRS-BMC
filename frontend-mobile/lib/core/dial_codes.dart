import 'app_state.dart';

/// Countries most passengers come from. Any other number can be typed in full, starting with +.
final dialCodes = <({String code, String dial, String name})>[
  (code: 'KH', dial: '855', name: tx('Cambodia')),
  (code: 'TH', dial: '66', name: tx('Thailand')),
  (code: 'VN', dial: '84', name: tx('Vietnam')),
  (code: 'LA', dial: '856', name: tx('Laos')),
  (code: 'CN', dial: '86', name: tx('China')),
  (code: 'MY', dial: '60', name: tx('Malaysia')),
  (code: 'SG', dial: '65', name: tx('Singapore')),
  (code: 'ID', dial: '62', name: tx('Indonesia')),
  (code: 'PH', dial: '63', name: tx('Philippines')),
  (code: 'MM', dial: '95', name: tx('Myanmar')),
  (code: 'KR', dial: '82', name: tx('South Korea')),
  (code: 'JP', dial: '81', name: tx('Japan')),
  (code: 'IN', dial: '91', name: tx('India')),
  (code: 'AU', dial: '61', name: tx('Australia')),
  (code: 'US', dial: '1', name: tx('United States / Canada')),
  (code: 'GB', dial: '44', name: tx('United Kingdom')),
  (code: 'FR', dial: '33', name: tx('France')),
  (code: 'DE', dial: '49', name: tx('Germany')),
];

/// The number with its country code: `12 345 678` and `012 345 678` in Cambodia are both `+85512345678`.
/// Null when it cannot be a phone number.
String? fullPhone(String dial, String typed) {
  final text = typed.trim();
  var digits = text.replaceAll(RegExp(r'\D'), '');
  if (!text.startsWith('+')) digits = '$dial${digits.replaceFirst(RegExp('^0+'), '')}';
  return RegExp(r'^[1-9]\d{7,14}$').hasMatch(digits) ? '+$digits' : null;
}
