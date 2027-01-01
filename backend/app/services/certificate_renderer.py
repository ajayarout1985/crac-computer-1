"""Certificate PDF renderer saving landscape A4 PDFs under STORAGE_ROOT/certificates/.

Never stores PDF bytes in the database. Embeds institute branding, template content,
certificate number, signatory block, and a clickable PDF URI link annotation to the
unguessable QR verification URL.
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from app.core.config import settings


@dataclass(frozen=True)
class CertificateDocumentData:
    institute_name: str
    institute_address: str
    institute_phone: str | None
    institute_email: str | None
    title_text: str
    body_text: str
    certificate_number: str
    student_name: str
    course_name: str
    completion_date: date | None
    issue_date: date
    issued_at: datetime
    grade: str | None
    signatory_name: str | None
    signatory_designation: str | None
    footer_text: str | None
    verification_url: str


def format_template_body(
    template_body: str,
    *,
    student_name: str,
    course_name: str,
    completion_date: date | None,
    issue_date: date,
    grade: str | None,
    certificate_number: str,
) -> str:
    """Safely substitute approved placeholders without raising on stray braces."""
    replacements = {
        "{student_name}": student_name,
        "{course_name}": course_name,
        "{completion_date}": completion_date.isoformat() if completion_date else issue_date.isoformat(),
        "{issue_date}": issue_date.isoformat(),
        "{grade}": grade or "N/A",
        "{certificate_number}": certificate_number,
    }
    text = template_body
    for token, value in replacements.items():
        text = text.replace(token, value)
    return text


def _pdf_escape(text: str) -> str:
    safe = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("•", "*")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, width: int = 86) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    length = 0
    for word in words:
        extra = len(word) + (1 if current else 0)
        if current and length + extra > width:
            lines.append(" ".join(current))
            current = [word]
            length = len(word)
        else:
            current.append(word)
            length += extra
    if current:
        lines.append(" ".join(current))
    return lines or [""]


def _centered_cmd(text: str, size: int, y: int, *, bold: bool = False, page_w: int = 842) -> str:
    font = "/F2" if bold else "/F1"
    approx_width = len(text) * size * 0.50
    x = max(55, int((page_w - approx_width) / 2))
    return f"{font} {size} Tf 1 0 0 1 {x} {y} Tm ({_pdf_escape(text)}) Tj"


def _build_certificate_pdf_bytes(data: CertificateDocumentData) -> bytes:
    """Build a valid single-page landscape A4 PDF 1.4 with clickable verification URI."""
    cmds: list[str] = [
        # Outer navy border and warm accent inner border
        "0.078 0.176 0.306 RG 4 w 24 24 794 547 re S",
        "0.910 0.643 0.227 RG 1.5 w 34 34 774 527 re S",
        "BT",
        "0.078 0.176 0.306 rg",
        _centered_cmd(data.institute_name.upper(), 22, 515, bold=True),
        "0.25 0.32 0.42 rg",
        _centered_cmd(data.institute_address, 10, 494),
    ]

    contact_parts = [p for p in (data.institute_phone, data.institute_email) if p]
    if contact_parts:
        cmds.append(_centered_cmd(" | ".join(contact_parts), 9, 478))

    cmds.extend(
        [
            "0.114 0.357 0.620 rg",
            _centered_cmd(data.title_text.upper(), 20, 434, bold=True),
            "0.12 0.18 0.26 rg",
            _centered_cmd(data.student_name, 26, 386, bold=True),
        ]
    )

    body_lines = _wrap_text(data.body_text, width=82)
    y = 342
    for line in body_lines[:5]:
        cmds.append(_centered_cmd(line, 12, y))
        y -= 20

    meta_parts = [f"Course: {data.course_name}"]
    if data.grade:
        meta_parts.append(f"Grade: {data.grade}")
    if data.completion_date:
        meta_parts.append(f"Completed: {data.completion_date.isoformat()}")
    meta_parts.append(f"Issued: {data.issue_date.isoformat()}")
    cmds.append("0.20 0.26 0.36 rg")
    cmds.append(_centered_cmd("  |  ".join(meta_parts), 10, min(y - 10, 238), bold=True))

    # Certificate number & verification section (bottom-left)
    cmds.extend(
        [
            "0.078 0.176 0.306 rg",
            f"/F2 10 Tf 1 0 0 1 60 155 Tm ({_pdf_escape('Certificate No: ' + data.certificate_number)}) Tj",
            "0.25 0.32 0.42 rg",
            f"/F1 9 Tf 1 0 0 1 60 138 Tm ({_pdf_escape('Verify online (QR/URL):')}) Tj",
            "0.114 0.357 0.620 rg",
        ]
    )
    url_display = data.verification_url
    url_chunks = [url_display[i : i + 62] for i in range(0, len(url_display), 62)] or [url_display]
    uy = 123
    for chunk in url_chunks[:2]:
        cmds.append(f"/F1 8 Tf 1 0 0 1 60 {uy} Tm ({_pdf_escape(chunk)}) Tj")
        uy -= 12

    # Signatory section (bottom-right)
    sig_name = data.signatory_name or "Authorized Signatory"
    sig_desig = data.signatory_designation or data.institute_name
    cmds.extend(
        [
            "0.078 0.176 0.306 rg",
            f"/F2 11 Tf 1 0 0 1 560 130 Tm ({_pdf_escape(sig_name)}) Tj",
            "0.25 0.32 0.42 rg",
            f"/F1 9 Tf 1 0 0 1 560 114 Tm ({_pdf_escape(sig_desig)}) Tj",
        ]
    )

    if data.footer_text:
        cmds.append("0.40 0.46 0.54 rg")
        cmds.append(_centered_cmd(data.footer_text, 8, 60))

    cmds.append("ET")
    # Signature divider line
    cmds.append("0.45 0.52 0.60 RG 0.8 w 560 146 m 770 146 l S")

    stream = "\n".join(cmds).encode("latin-1")
    escaped_uri = _pdf_escape(data.verification_url).encode("latin-1")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> "
            b"/Annots [7 0 R] /Contents 6 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n",
        (
            f"6 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"\nendstream endobj\n"
        ),
        (
            b"7 0 obj << /Type /Annot /Subtype /Link /Rect [58 106 430 148] "
            b"/Border [0 0 0] /A << /S /URI /URI ("
            + escaped_uri
            + b") >> >> endobj\n"
        ),
    ]

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)

    xref_start = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))

    output.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_start}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)


def _certificate_root() -> Path:
    root = (settings.storage_root / "certificates").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def render_certificate_pdf(data: CertificateDocumentData) -> str:
    """Render PDF to STORAGE_ROOT/certificates/<number>.pdf and return relative path."""
    root = _certificate_root()
    safe_no = "".join(
        ch for ch in data.certificate_number if ch.isalnum() or ch in {"-", "_"}
    )
    filename = f"{safe_no}.pdf"
    target = (root / filename).resolve()
    if root not in target.parents:
        raise ValueError("Invalid certificate storage path.")
    target.write_bytes(_build_certificate_pdf_bytes(data))
    return f"certificates/{filename}"


def resolve_certificate_pdf_path(relative_path: str | None) -> Path | None:
    if not relative_path:
        return None
    root = _certificate_root()
    candidate = (settings.storage_root / relative_path).resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None
    return candidate
