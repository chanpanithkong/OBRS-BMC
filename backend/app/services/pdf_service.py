"""PDF & QR Ticket / Receipt / Manifest / A4 Report Generator (EN / KM / ZH Multi-Script Support)."""

import io
from pathlib import Path
import tempfile
from typing import Any

from fontTools.ttLib import TTFont
from fpdf import FPDF
import segno


UNICODE_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/khmeros/KhmerOS.ttf",
    "/usr/share/fonts/truetype/khmeros/KhmerOSsys.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansKhmer-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    r"C:\Windows\Fonts\KhmerOS.ttf",
    r"C:\Windows\Fonts\LeelawUI.ttf",
    r"C:\Windows\Fonts\KhmerUI.ttf",
    r"C:\Windows\Fonts\arialuni.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
]

CJK_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\arialuni.ttf",
]


def _resolve_ttf_path(cand: str) -> str | None:
    p = Path(cand)
    if not p.exists():
        return None
    if p.suffix.lower() == ".ttc":
        cached = Path(tempfile.gettempdir()) / f"obrs_font0_{p.stem}.ttf"
        if not cached.exists():
            try:
                TTFont(str(p), fontNumber=0).save(str(cached))
            except Exception:
                return None
        return str(cached)
    return str(p)


def _configure_fonts(pdf: FPDF) -> tuple[str, str | None]:
    base_font = "Helvetica"
    for cand in UNICODE_FONT_CANDIDATES:
        resolved = _resolve_ttf_path(cand)
        if resolved:
            try:
                pdf.add_font("UniFont", "", resolved)
                pdf.add_font("UniFont", "B", resolved)
                base_font = "UniFont"
                break
            except Exception:
                continue

    cjk_font: str | None = None
    for cand in CJK_FONT_CANDIDATES:
        resolved = _resolve_ttf_path(cand)
        if resolved:
            try:
                pdf.add_font("CJKFont", "", resolved)
                pdf.add_font("CJKFont", "B", resolved)
                cjk_font = "CJKFont"
                break
            except Exception:
                continue

    return base_font, cjk_font


def _contains_cjk(text: Any) -> bool:
    s = str(text if text is not None else "")
    return any(
        ("\u4e00" <= ch <= "\u9fff")
        or ("\u3400" <= ch <= "\u4dbf")
        or ("\u3000" <= ch <= "\u303f")
        or ("\uff00" <= ch <= "\uffef")
        for ch in s
    )


def _font_for(text: Any, base_font: str, cjk_font: str | None) -> str:
    if cjk_font and _contains_cjk(text):
        return cjk_font
    return base_font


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
    """Render printable A4 boarding ticket purely from frozen issued snapshot in EN, KM, or ZH."""
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    font, cjk_font = _configure_fonts(pdf)

    is_zh = locale == "zh"
    header_font = cjk_font if (is_zh and cjk_font) else font

    # Header banner
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(12, 12, 186, 26, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(header_font, "B", 15)
    pdf.set_xy(18, 16)
    if is_zh:
        title = "ICT BMC — 官方电子登车凭证"
    elif locale == "km":
        title = "ICT BMC — សំបុត្រឡើងជិះរថយន្តក្រុងផ្លូវការ"
    else:
        title = "ICT BMC — OFFICIAL BOARDING PASS"
    pdf.cell(120, 8, _safe_text(title, header_font))

    op_raw = snapshot.get("operator_name", snapshot.get("operator_code", "PP01"))
    op_label = f"承运商 / Operator: {op_raw}" if is_zh else f"Operator: {op_raw}"
    op_font = _font_for(op_label, font, cjk_font)
    pdf.set_font(op_font, "", 10)
    pdf.set_xy(18, 26)
    pdf.cell(120, 6, _safe_text(op_label, op_font))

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
    if is_zh:
        rows = [
            ("Traveler / 乘车人", snapshot.get("traveler_name", "")),
            ("Seat / 座位", f"{snapshot.get('seat_label', '')} ({snapshot.get('seat_class', 'STANDARD')})"),
            ("Service & Route / 班次线路", f"{snapshot.get('service_code', '')} · {snapshot.get('route_code', '')}"),
            ("Journey Date / 乘车日期", snapshot.get("pickup_local_date", snapshot.get("service_date", ""))),
            (
                "Pickup Station / 上车车站",
                f"{snapshot.get('from_station_code', '')} — {snapshot.get('from_station_name', '')}",
            ),
            ("Pickup Address / 乘车地址", snapshot.get("from_boarding_address", "")),
            ("Scheduled Departure / 发车时间", snapshot.get("departure_local", snapshot.get("departure_at", ""))),
            (
                "Drop-off Station / 下车车站",
                f"{snapshot.get('to_station_code', '')} — {snapshot.get('to_station_name', '')}",
            ),
            ("Scheduled Arrival / 到达时间", snapshot.get("arrival_local", snapshot.get("arrival_at", ""))),
            (
                "Fare Paid / 实付票价",
                f"{snapshot.get('currency', 'USD')} {snapshot.get('fare', '0.00')} (1 USD = {snapshot.get('rate_snapshot', '4000')} KHR)",
            ),
            ("Policy Version / 退改规则", f"v{snapshot.get('policy_version', 1)} (Cutoff {snapshot.get('cutoff_minutes', 60)}m)"),
        ]
    else:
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
        lbl_font = _font_for(label, font, cjk_font)
        val_font = _font_for(value, font, cjk_font)
        pdf.set_xy(16, y)
        pdf.set_font(lbl_font, "B", 10)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(58, 8, _safe_text(label, lbl_font))
        pdf.set_font(val_font, "", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(85, 8, _safe_text(value, val_font))
        y += 9

    # Opaque QR code (FR-079: zero passenger phone/email inside QR)
    opaque_cred = snapshot.get("opaque_credential", f"OBRS1.{snapshot.get('serial', 'TKT')}")
    try:
        qr_bytes = generate_qr_png_bytes(opaque_cred)
        pdf.image(io.BytesIO(qr_bytes), x=152, y=48, w=42, h=42)
        pdf.set_xy(148, 92)
        qr_caption = "防伪登车二维码 (零隐私信息)" if is_zh else "Opaque Boarding QR (No PII)"
        qr_font = _font_for(qr_caption, font, cjk_font)
        pdf.set_font(qr_font, "", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(50, 5, _safe_text(qr_caption, qr_font), align="C")
    except Exception:
        pass

    pdf.set_draw_color(203, 213, 225)
    pdf.line(14, y + 6, 196, y + 6)
    pdf.set_xy(16, y + 10)
    footer_note = (
        "请在停止检票前携带本登车凭证及有效身份证件到达指定乘车地址验票登车。本客票站点与票价条款按出票时点快照锁定保存。"
        if is_zh
        else (
            "Present this boarding pass and valid identification at the designated boarding address prior to cutoff. "
            "Historical station and fare terms are preserved from the issued snapshot."
        )
    )
    ft_font = _font_for(footer_note, font, cjk_font)
    pdf.set_font(ft_font, "", 8)
    pdf.set_text_color(100, 116, 139)
    pdf.multi_cell(178, 5, _safe_text(footer_note, ft_font))

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def render_thermal_receipt_pdf(receipt_data: dict[str, Any]) -> bytes:
    """80mm Thermal Counter Cash / Cancellation Receipt."""
    pdf = FPDF(orientation="P", unit="mm", format=(80, 180))
    pdf.set_margins(5, 5, 5)
    pdf.set_auto_page_break(auto=True, margin=5)
    pdf.add_page()
    font, cjk_font = _configure_fonts(pdf)

    pdf.set_font(font, "B", 11)
    pdf.cell(70, 6, _safe_text("ICT BMC STATION RECEIPT", font), align="C", new_x="LMARGIN", new_y="NEXT")
    for k, v in receipt_data.items():
        line = f"{k}: {v}"
        lfont = _font_for(line, font, cjk_font)
        pdf.set_font(lfont, "", 8)
        pdf.cell(70, 5, _safe_text(line, lfont), new_x="LMARGIN", new_y="NEXT")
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
    font, cjk_font = _configure_fonts(pdf)

    pdf.set_fill_color(15, 23, 42)
    pdf.rect(10, 10, 277, 20, style="F")
    pdf.set_text_color(255, 255, 255)
    hdr_text = f"{report_code} — {title}"
    hfont = _font_for(hdr_text, font, cjk_font)
    pdf.set_font(hfont, "B", 13)
    pdf.set_xy(15, 13)
    pdf.cell(260, 7, _safe_text(hdr_text, hfont))
    mfont = _font_for(metadata_line, font, cjk_font)
    pdf.set_font(mfont, "", 9)
    pdf.set_xy(15, 21)
    pdf.cell(260, 6, _safe_text(metadata_line, mfont))

    pdf.set_text_color(15, 23, 42)
    pdf.set_xy(10, 35)
    col_count = max(len(columns), 1)
    col_w = 277.0 / col_count

    pdf.set_fill_color(241, 245, 249)
    pdf.set_font(font, "B", 8)
    for col in columns:
        pdf.cell(col_w, 8, _safe_text(col, font)[:28], border=1, fill=True)
    pdf.ln(8)

    for r in rows[:500]:
        for col in columns:
            val = r.get(col, "")
            cfont = _font_for(val, font, cjk_font)
            pdf.set_font(cfont, "", 8)
            pdf.cell(col_w, 7, _safe_text(val, cfont)[:30], border=1)
        pdf.ln(7)

    if not rows:
        pdf.set_font(font, "", 8)
        pdf.cell(277, 8, _safe_text("No matching records at specified cutoff.", font), border=1, align="C")

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")
