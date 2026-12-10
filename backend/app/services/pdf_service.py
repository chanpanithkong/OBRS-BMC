"""PDF & QR Ticket / Receipt / Manifest / A4 Report Generator (Appendix K, FR-081, FR-082, NFR-26)."""

import io
from pathlib import Path
from typing import Any

from fpdf import FPDF
import segno


UNICODE_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/khmeros/KhmerOS.ttf",
    "/usr/share/fonts/truetype/khmeros/KhmerOSsys.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansKhmer-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    r"C:\Windows\Fonts\LeelawUI.ttf",
    r"C:\Windows\Fonts\KhmerUI.ttf",
    r"C:\Windows\Fonts\arialuni.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
]


def _configure_font(pdf: FPDF) -> str:
    for cand in UNICODE_FONT_CANDIDATES:
        if Path(cand).exists():
            try:
                pdf.add_font("UniFont", "", cand)
                pdf.add_font("UniFont", "B", cand)
                return "UniFont"
            except Exception:
                continue
    return "Helvetica"


def _safe_text(text: Any, font_name: str) -> str:
    s = str(text if text is not None else "")
    if font_name != "Helvetica":
        return s
    return s.encode("latin-1", errors="replace").decode("latin-1")


def generate_qr_png_bytes(opaque_credential: str) -> bytes:
    qr = segno.make(opaque_credential, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=6, border=2)
    return buf.getvalue()


def render_ticket_pdf(snapshot: dict[str, Any], locale: str = "en") -> bytes:
    """Appendix K & FR-081/FR-082: Render printable A4 boarding ticket purely from frozen issued snapshot."""
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    font = _configure_font(pdf)

    # Header banner
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(12, 12, 186, 26, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(font, "B", 15)
    pdf.set_xy(18, 16)
    title = "ICT BMC — OFFICIAL BOARDING PASS" if locale == "en" else "ICT BMC — សំបុត្រឡើងជិះរថយន្តក្រុងផ្លូវការ"
    pdf.cell(120, 8, _safe_text(title, font))
    pdf.set_font(font, "", 10)
    pdf.set_xy(18, 26)
    op_label = f"Operator: {snapshot.get('operator_name', snapshot.get('operator_code', 'PP01'))}"
    pdf.cell(120, 6, _safe_text(op_label, font))

    pdf.set_xy(145, 17)
    pdf.set_font(font, "B", 14)
    pdf.cell(48, 8, _safe_text(f"PNR: {snapshot.get('pnr', '')}", font), align="R")
    pdf.set_xy(145, 26)
    pdf.set_font(font, "", 9)
    pdf.cell(
        48,
        6,
        _safe_text(f"Serial: {snapshot.get('serial', '')} (Rev {snapshot.get('revision', 1)})", font),
        align="R",
    )

    pdf.set_text_color(15, 23, 42)
    y = 46
    rows = [
        ("Traveler / អ្នកដំណើរ", snapshot.get("traveler_name", "")),
        ("Seat / កៅអី", f"{snapshot.get('seat_label', '')} ({snapshot.get('seat_class', 'STANDARD')})"),
        ("Service & Route / ជើងរថយន្ត", f"{snapshot.get('service_code', '')} · {snapshot.get('route_code', '')}"),
        ("Journey Date / កាលបរិច្ឆេទ", snapshot.get("pickup_local_date", snapshot.get("service_date", ""))),
        (
            "Pickup Station / ចំណតឡើងជិះ",
            f"{snapshot.get('from_station_code', '')} — {snapshot.get('from_station_name', '')}",
        ),
        ("Pickup Address / អាសយដ្ឋានចំណត", snapshot.get("from_boarding_address", "")),
        ("Scheduled Departure / ម៉ោងចេញដំណើរ", snapshot.get("departure_local", snapshot.get("departure_at", ""))),
        (
            "Drop-off Station / ចំណតចុះ",
            f"{snapshot.get('to_station_code', '')} — {snapshot.get('to_station_name', '')}",
        ),
        ("Scheduled Arrival / ម៉ោងទៅដល់", snapshot.get("arrival_local", snapshot.get("arrival_at", ""))),
        (
            "Fare Paid / តម្លៃសំបុត្រ",
            f"{snapshot.get('currency', 'USD')} {snapshot.get('fare', '0.00')} (Rate: 1 USD = {snapshot.get('rate_snapshot', '4000')} KHR)",
        ),
        ("Policy Version / គោលការណ៍", f"v{snapshot.get('policy_version', 1)} (Cutoff {snapshot.get('cutoff_minutes', 60)}m)"),
    ]

    for label, value in rows:
        pdf.set_xy(16, y)
        pdf.set_font(font, "B", 10)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(58, 8, _safe_text(label, font))
        pdf.set_font(font, "", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(85, 8, _safe_text(value, font))
        y += 9

    # Opaque QR code (FR-079: zero passenger phone/email inside QR)
    opaque_cred = snapshot.get("opaque_credential", f"OBRS1.{snapshot.get('serial', 'TKT')}")
    try:
        qr_bytes = generate_qr_png_bytes(opaque_cred)
        pdf.image(io.BytesIO(qr_bytes), x=152, y=48, w=42, h=42)
        pdf.set_xy(148, 92)
        pdf.set_font(font, "", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(50, 5, _safe_text("Opaque Boarding QR (No PII)", font), align="C")
    except Exception:
        pass

    pdf.set_draw_color(203, 213, 225)
    pdf.line(14, y + 6, 196, y + 6)
    pdf.set_xy(16, y + 10)
    pdf.set_font(font, "", 8)
    pdf.set_text_color(100, 116, 139)
    pdf.multi_cell(
        178,
        5,
        _safe_text(
            "Present this boarding pass and valid identification at the designated boarding address prior to cutoff. "
            "Historical station and fare terms are preserved from the issued snapshot.",
            font,
        ),
    )

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def render_thermal_receipt_pdf(receipt_data: dict[str, Any]) -> bytes:
    """80mm Thermal Counter Cash / Cancellation Receipt (Appendix K, NFR-26, NFR-29)."""
    pdf = FPDF(orientation="P", unit="mm", format=(80, 180))
    pdf.set_margins(5, 5, 5)
    pdf.set_auto_page_break(auto=True, margin=5)
    pdf.add_page()
    font = _configure_font(pdf)

    pdf.set_font(font, "B", 11)
    pdf.cell(70, 6, _safe_text("ICT BMC STATION RECEIPT", font), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(font, "", 8)
    for k, v in receipt_data.items():
        pdf.cell(70, 5, _safe_text(f"{k}: {v}", font), new_x="LMARGIN", new_y="NEXT")
    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def render_report_pdf(
    report_code: str,
    title: str,
    metadata_line: str,
    columns: list[str],
    rows: list[dict[str, Any]],
) -> bytes:
    """Standardized A4 Landscape Enterprise Report PDF."""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    font = _configure_font(pdf)

    pdf.set_fill_color(15, 23, 42)
    pdf.rect(10, 10, 277, 20, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(font, "B", 13)
    pdf.set_xy(15, 13)
    pdf.cell(260, 7, _safe_text(f"{report_code} — {title}", font))
    pdf.set_font(font, "", 9)
    pdf.set_xy(15, 21)
    pdf.cell(260, 6, _safe_text(metadata_line, font))

    pdf.set_text_color(15, 23, 42)
    pdf.set_xy(10, 35)
    col_count = max(len(columns), 1)
    col_w = 277.0 / col_count

    pdf.set_fill_color(241, 245, 249)
    pdf.set_font(font, "B", 8)
    for col in columns:
        pdf.cell(col_w, 8, _safe_text(col, font)[:28], border=1, fill=True)
    pdf.ln(8)

    pdf.set_font(font, "", 8)
    for r in rows[:500]:
        for col in columns:
            val = r.get(col, "")
            pdf.cell(col_w, 7, _safe_text(val, font)[:30], border=1)
        pdf.ln(7)

    if not rows:
        pdf.cell(277, 8, _safe_text("No matching records at specified cutoff.", font), border=1, align="C")

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")
