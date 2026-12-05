"""PDF Certificate generator for Kua Kidijitali (JSmart DigiTech)."""

from __future__ import annotations

import io
from textwrap import wrap

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from app.modules.certificates.models import Certificate

_PRIMARY_BLUE = HexColor("#0866D9")
_NAVY = HexColor("#182578")
_NEAR_BLACK = HexColor("#111827")
_SOFT_BLUE = HexColor("#EFF6FF")
_MUTED = HexColor("#4B5563")


def render_certificate_pdf(cert: Certificate) -> bytes:
    """Render a branded Kua Kidijitali graduation certificate as a PDF byte stream."""
    buf = io.BytesIO()
    width, height = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(width, height))
    c.setTitle(f"Cheti cha Kuhitimu - {cert.learner_name}")
    c.setAuthor("Kua Kidijitali (JSmart DigiTech)")

    # Outer soft-blue frame and navy/blue borders
    c.setFillColor(_SOFT_BLUE)
    c.rect(0, 0, width, height, fill=1, stroke=0)

    margin = 34
    c.setFillColor(HexColor("#FFFFFF"))
    c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=1, stroke=0)

    c.setStrokeColor(_NAVY)
    c.setLineWidth(4)
    c.rect(margin, margin, width - 2 * margin, height - 2 * margin, fill=0, stroke=1)

    c.setStrokeColor(_PRIMARY_BLUE)
    c.setLineWidth(1.5)
    inner = margin + 10
    c.rect(inner, inner, width - 2 * inner, height - 2 * inner, fill=0, stroke=1)

    # Top brand ribbon
    banner_h = 68
    c.setFillColor(_NAVY)
    c.rect(inner, height - inner - banner_h, width - 2 * inner, banner_h, fill=1, stroke=0)

    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(width / 2, height - inner - 36, "KUA KIDIJITALI")
    c.setFont("Helvetica", 11)
    c.drawCentredString(width / 2, height - inner - 54, "JSMART DIGITECH • TANZANIA")

    # Main title
    c.setFillColor(_PRIMARY_BLUE)
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(width / 2, height - 165, "CHETI CHA KUHITIMU")
    c.setFillColor(_MUTED)
    c.setFont("Helvetica", 12)
    c.drawCentredString(width / 2, height - 185, "CERTIFICATE OF COMPLETION")

    c.setFillColor(_NEAR_BLACK)
    c.setFont("Helvetica", 13)
    c.drawCentredString(
        width / 2, height - 225, "Cheti hiki kinatolewa kwa / This is to certify that"
    )

    # Learner full name
    c.setFillColor(_NAVY)
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(width / 2, height - 265, cert.learner_name[:70])

    # Divider line under name
    c.setStrokeColor(_PRIMARY_BLUE)
    c.setLineWidth(1.2)
    c.line(width / 2 - 180, height - 278, width / 2 + 180, height - 278)

    c.setFillColor(_NEAR_BLACK)
    c.setFont("Helvetica", 13)
    c.drawCentredString(
        width / 2,
        height - 308,
        "amekamilisha kwa mafanikio asilimia 100 ya kozi ya:",
    )

    # Course title (wrapped safely across up to 2 lines)
    c.setFillColor(_PRIMARY_BLUE)
    c.setFont("Helvetica-Bold", 19)
    title_lines = wrap(cert.course_title, width=54)[:2]
    y_title = height - 342
    for line in title_lines:
        c.drawCentredString(width / 2, y_title, line)
        y_title -= 24

    # Footer metadata & official signature block
    footer_y = 115
    issued_str = cert.issued_at.strftime("%d %B %Y")

    c.setFillColor(_MUTED)
    c.setFont("Helvetica", 10)
    c.drawString(inner + 36, footer_y + 22, "Tarehe ya Kuhitimu / Date Issued")
    c.setFillColor(_NEAR_BLACK)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(inner + 36, footer_y + 5, issued_str)

    c.setFillColor(_MUTED)
    c.setFont("Helvetica", 10)
    c.drawCentredString(width / 2, footer_y + 22, "Namba ya Uthibitisho / Certificate ID")
    c.setFillColor(_NAVY)
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(width / 2, footer_y + 5, cert.certificate_code)

    sig_x = width - inner - 190
    c.setStrokeColor(_NEAR_BLACK)
    c.setLineWidth(1)
    c.line(sig_x, footer_y + 18, sig_x + 150, footer_y + 18)
    c.setFillColor(_NAVY)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(sig_x + 75, footer_y + 24, "Kua Kidijitali")
    c.setFillColor(_MUTED)
    c.setFont("Helvetica", 9)
    c.drawCentredString(sig_x + 75, footer_y + 4, "Mkurugenzi • JSmart DigiTech")

    c.showPage()
    c.save()
    return buf.getvalue()
