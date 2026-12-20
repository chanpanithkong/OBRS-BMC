import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';

import '../core/api_client.dart';
import '../core/app_state.dart';
import '../models/booking_flow.dart';
import 'ui.dart';

/// Loads the printable ticket and hands it to the phone's share sheet: save, print or send.
class PdfButton extends StatefulWidget {
  const PdfButton({super.key, required this.ticket, required this.label, this.small = false, this.wide = false});

  final Json ticket;
  final String label;
  final bool small;
  final bool wide;

  @override
  State<PdfButton> createState() => _PdfButtonState();
}

class _PdfButtonState extends State<PdfButton> with AppAccess {
  bool _busy = false;

  Future<void> _share(String artifactId) async {
    // An iPad opens the share sheet next to the button
    final box = context.findRenderObject() as RenderBox?;
    final origin = box == null ? null : box.localToGlobal(Offset.zero) & box.size;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    try {
      final bytes = await api.download('/artifacts/$artifactId/pdf', query: {'locale': app.lang.name});
      final name = '${widget.ticket['serial']}_rev${widget.ticket['revision']}.pdf';
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile.fromData(bytes, mimeType: 'application/pdf', name: name)],
          fileNameOverrides: [name],
          sharePositionOrigin: origin,
        ),
      );
    } catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(explain(e, 'The PDF could not be opened. Try again.'))));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final artifact = jsonList(widget.ticket['artifacts']).firstOrNull;
    if (artifact == null) return const SizedBox.shrink();
    return AppButton(
      label: widget.label,
      icon: Icons.picture_as_pdf_outlined,
      kind: ButtonKind.outline,
      small: widget.small,
      wide: widget.wide,
      busy: _busy,
      onPressed: () => _share('${artifact['id']}'),
    );
  }
}
