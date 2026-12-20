/// Money, dates and times written the way the website writes them.
library;

String _grouped(String digits) => digits.replaceAllMapped(RegExp(r'\B(?=(\d{3})+$)'), (_) => ',');

double toNumber(Object? value) => double.tryParse('${value ?? 0}') ?? 0;

String formatMoney(Object? amount, [String? currency]) {
  final value = toNumber(amount);
  if (currency == 'KHR') return '៛${_grouped('${value.round()}')}';
  final parts = value.toStringAsFixed(2).split('.');
  return '\$${_grouped(parts[0])}.${parts[1]}';
}

String formatDualMoney(Object? usd, num rateKhr) =>
    '${formatMoney(usd)} · ${formatMoney(toNumber(usd) * rateKhr, 'KHR')}';

/// Hours ahead of UTC. The countries the buses serve have no summer time.
Duration _offsetOf(String? zone) => switch (zone) {
  'UTC' || 'Etc/UTC' => Duration.zero,
  'Asia/Singapore' || 'Asia/Kuala_Lumpur' || 'Asia/Shanghai' => const Duration(hours: 8),
  _ => const Duration(hours: 7), // Phnom Penh, Bangkok, Ho Chi Minh City, Vientiane
};

String _two(int n) => '$n'.padLeft(2, '0');

String isoDate(DateTime d) => '${d.year}-${_two(d.month)}-${_two(d.day)}';

/// Clock time in the operator's zone, so a traveler abroad still reads Cambodian time.
String formatClock(String? iso, [String? zone]) {
  final at = DateTime.tryParse(iso ?? '');
  if (at == null) return '—';
  final local = at.toUtc().add(_offsetOf(zone));
  return '${_two(local.hour)}:${_two(local.minute)}';
}

String formatDateTime(String? iso, [String? zone]) {
  final at = DateTime.tryParse(iso ?? '');
  if (at == null) return '—';
  return '${isoDate(at.toUtc().add(_offsetOf(zone)))} ${formatClock(iso, zone)}';
}

/// Today's date (YYYY-MM-DD) in the operator's zone, moved by a number of days.
String localDate([int offsetDays = 0, String? zone]) =>
    isoDate(DateTime.now().toUtc().add(_offsetOf(zone) + Duration(days: offsetDays)));

String addDays(String date, int days) => isoDate(DateTime.parse('${date}T00:00:00Z').add(Duration(days: days)));

String formatDuration(Object? minutes) {
  final total = toNumber(minutes).round().clamp(0, 1 << 30);
  return '${total ~/ 60}h ${_two(total % 60)}m';
}

/// "VIP" stays; "STANDARD" becomes "Standard".
String seatClassName(String code) =>
    code.length <= 3 ? code : '${code[0].toUpperCase()}${code.substring(1).toLowerCase()}';
