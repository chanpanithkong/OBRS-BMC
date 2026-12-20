import 'package:material_ui/material_ui.dart';

import '../core/app_state.dart';
import '../core/theme.dart';
import '../models/booking_flow.dart';
import 'ui.dart';

/// A card in two parts with a tear line and a round notch on each side, like a paper ticket.
class TicketCard extends StatelessWidget {
  const TicketCard({
    super.key,
    required this.top,
    required this.bottom,
    this.topGradient,
    this.selected = false,
    this.padding = const EdgeInsets.all(18),
  });

  final Widget top;
  final Widget bottom;
  final Gradient? topGradient;
  final bool selected;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final line = selected
        ? BorderSide(color: p.primary, width: 2)
        : dark
        ? BorderSide(color: p.border)
        : BorderSide.none;
    Widget part(Widget child, _TicketPart shape, {Gradient? gradient, bool dashes = false}) => Container(
      width: double.infinity,
      decoration: ShapeDecoration(
        color: gradient == null ? p.card : null,
        gradient: gradient,
        shape: shape,
        shadows: p.shadow,
      ),
      child: CustomPaint(
        foregroundPainter: dashes ? _Dashes(p.border) : null,
        child: Padding(padding: padding, child: child),
      ),
    );
    return Column(
      children: [
        part(top, _TicketPart(isTop: true, side: line), gradient: topGradient),
        part(bottom, _TicketPart(isTop: false, side: line), dashes: true),
      ],
    );
  }
}

class _TicketPart extends ShapeBorder {
  const _TicketPart({required this.isTop, required this.side});

  static const corner = Radius.circular(22);
  static const notch = Radius.circular(9);

  final bool isTop;
  final BorderSide side;

  /// The outline, from one notch round the closed end to the other. The tear line itself has no border.
  Path _outline(Rect r) => isTop
      ? (Path()
          ..moveTo(r.left + notch.x, r.bottom)
          ..arcToPoint(Offset(r.left, r.bottom - notch.y), radius: notch, clockwise: false)
          ..lineTo(r.left, r.top + corner.y)
          ..arcToPoint(Offset(r.left + corner.x, r.top), radius: corner)
          ..lineTo(r.right - corner.x, r.top)
          ..arcToPoint(Offset(r.right, r.top + corner.y), radius: corner)
          ..lineTo(r.right, r.bottom - notch.y)
          ..arcToPoint(Offset(r.right - notch.x, r.bottom), radius: notch, clockwise: false))
      : (Path()
          ..moveTo(r.right - notch.x, r.top)
          ..arcToPoint(Offset(r.right, r.top + notch.y), radius: notch, clockwise: false)
          ..lineTo(r.right, r.bottom - corner.y)
          ..arcToPoint(Offset(r.right - corner.x, r.bottom), radius: corner)
          ..lineTo(r.left + corner.x, r.bottom)
          ..arcToPoint(Offset(r.left, r.bottom - corner.y), radius: corner)
          ..lineTo(r.left, r.top + notch.y)
          ..arcToPoint(Offset(r.left + notch.x, r.top), radius: notch, clockwise: false));

  @override
  EdgeInsetsGeometry get dimensions => EdgeInsets.zero;

  @override
  Path getOuterPath(Rect rect, {TextDirection? textDirection}) => _outline(rect)..close();

  @override
  Path getInnerPath(Rect rect, {TextDirection? textDirection}) => getOuterPath(rect);

  @override
  void paint(Canvas canvas, Rect rect, {TextDirection? textDirection}) {
    if (side.style != BorderStyle.none) canvas.drawPath(_outline(rect), side.toPaint());
  }

  @override
  ShapeBorder scale(double t) => this;
}

class _Dashes extends CustomPainter {
  const _Dashes(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = 1.5;
    for (var x = 16.0; x < size.width - 16; x += 9) {
      canvas.drawLine(Offset(x, 0), Offset(x + 5, 0), paint);
    }
  }

  @override
  bool shouldRepaint(_Dashes old) => old.color != color;
}

/// The line between two stops: a dot, a bus and a dot, with the travel time above it.
class RouteLine extends StatelessWidget {
  const RouteLine({super.key, this.label, this.color, this.lineColor});

  final String? label;
  final Color? color;
  final Color? lineColor;

  @override
  Widget build(BuildContext context) {
    final p = context.colors;
    final accent = color ?? p.primary;
    final dot = Container(
      width: 8,
      height: 8,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: Border.all(color: accent, width: 2),
      ),
    );
    final line = Expanded(child: Container(height: 1.5, color: lineColor ?? p.border));
    return ExcludeSemantics(
      excluding: label == null,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10),
        child: Column(
          children: [
            if (label != null)
              FittedBox(
                fit: BoxFit.scaleDown,
                child: Text(label!, style: Theme.of(context).textTheme.labelSmall!.copyWith(color: p.mutedText)),
              ),
            const SizedBox(height: 3),
            Row(
              children: [
                dot,
                line,
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                  child: Icon(Icons.directions_bus_rounded, size: 18, color: accent),
                ),
                line,
                dot,
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// The chosen bus on a dark card: from, to, date and, once chosen, the seats.
class TripHeader extends StatelessWidget {
  const TripHeader({super.key, required this.trip, this.direction, this.seats = const []});

  final TripChoice trip;
  final String? direction;
  final List<SeatPick> seats;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final soft = text.labelMedium!.copyWith(color: const Color(0xFFCBD5E1));
    final code = text.headlineSmall!.copyWith(color: Colors.white);
    Widget place(String name) => ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 84),
      child: FittedBox(fit: BoxFit.scaleDown, child: Text(name, style: code)),
    );
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(gradient: Palette.night, borderRadius: BorderRadius.circular(22)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text([?direction, friendlyDate(context, trip.date)].join(' · '), style: soft)),
              const SizedBox(width: 8),
              Text(trip.serviceCode, style: soft),
            ],
          ),
          const SizedBox(height: 6),
          Row(
            children: [
              place(trip.origin),
              Expanded(
                child: RouteLine(color: Palette.glow, lineColor: Colors.white.withValues(alpha: 0.28)),
              ),
              place(trip.destination),
            ],
          ),
          if (seats.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text('${context.tr('Seats')}: ${seats.map((s) => s.label).join(', ')}', style: soft),
          ],
        ],
      ),
    );
  }
}
