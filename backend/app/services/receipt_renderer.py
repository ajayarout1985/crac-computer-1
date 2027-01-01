"""Receipt PDF renderer saving files under STORAGE_ROOT/receipts/ (never DB bytes).

Implements a clean dependency-free PDF 1.4 writer so receipts work in all
environments without external installs. Can be swapped for ReportLab behind
the same `render_receipt_pdf` function signature.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from app.core.config import settings


@dataclass(frozen=True)
class ReceiptDocumentData:
    institute_name: str
    institute_address: str
    institute_phone: str | None
    institute_email: str | None
    receipt_number: str
    payment_number: str
    issued_at: datetime
    student_name: str
    admission_number: str
    course_title: str
    batch_code: str
    payment_method: str
    reference_number: str | None
    currency: str
    amount_paid: Decimal
    balance_after_payment: Decimal
    allocation_lines: tuple[str, ...]


def _pdf_escape(text: str) -> str:
    safe = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("₹", "INR ")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf_bytes(lines: list[tuple[str, int, bool]]) -> bytes:
    """Build a minimal valid single-page A4 PDF 1.4 document with Helvetica."""
    commands = ["BT"]
    y = 795
    for text, size, bold in lines:
        font = "/F2" if bold else "/F1"
        commands.append(f"{font} {size} Tf")
        commands.append(f"1 0 0 1 50 {y} Tm ({_pdf_escape(text)}) Tj")
        y -= max(16, size + 8)
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1")

    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n",
        (
            f"6 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"\nendstream endobj\n"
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


def _receipt_root() -> Path:
    root = (settings.storage_root / "receipts").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def render_receipt_pdf(data: ReceiptDocumentData) -> str:
    """Render receipt PDF to STORAGE_ROOT/receipts and return relative storage path."""
    root = _receipt_root()
    safe_name = "".join(
        ch for ch in data.receipt_number if ch.isalnum() or ch in {"-", "_"}
    )
    filename = f"{safe_name}.pdf"
    target = (root / filename).resolve()
    if root not in target.parents:
        raise ValueError("Invalid receipt storage path.")

    lines: list[tuple[str, int, bool]] = [
        (data.institute_name, 18, True),
        (data.institute_address, 10, False),
    ]
    contact_parts = [p for p in (data.institute_phone, data.institute_email) if p]
    if contact_parts:
        lines.append((" | ".join(contact_parts), 9, False))
    lines.extend(
        [
            ("-" * 80, 9, False),
            ("PAYMENT RECEIPT", 14, True),
            (f"Receipt Number: {data.receipt_number}", 11, True),
            (f"Payment Reference: {data.payment_number}", 10, False),
            (
                f"Issued At (UTC): {data.issued_at.strftime('%Y-%m-%d %H:%M UTC')}",
                10,
                False,
            ),
            ("-" * 80, 9, False),
            (f"Student Name: {data.student_name}", 11, False),
            (f"Admission Number: {data.admission_number}", 11, False),
            (f"Course: {data.course_title}", 11, False),
            (f"Batch: {data.batch_code}", 11, False),
            ("-" * 80, 9, False),
            (f"Payment Method: {data.payment_method.upper()}", 11, False),
            (
                f"Transaction / Reference No.: {data.reference_number or 'N/A'}",
                11,
                False,
            ),
            (f"Amount Paid: {data.currency} {data.amount_paid:.2f}", 13, True),
            (
                f"Remaining Balance (after this payment): {data.currency} {data.balance_after_payment:.2f}",
                11,
                True,
            ),
        ]
    )
    if data.allocation_lines:
        lines.append(("-" * 80, 9, False))
        lines.append(("Allocation Breakdown:", 10, True))
        for item in data.allocation_lines:
            lines.append((f"  - {item}", 10, False))
    lines.extend(
        [
            ("-" * 80, 9, False),
            (
                "This is a computer-generated receipt for a posted payment record.",
                9,
                False,
            ),
            (
                "Posted payments are immutable; corrections require an adjustment/refund entry.",
                9,
                False,
            ),
        ]
    )

    target.write_bytes(_build_pdf_bytes(lines))
    return f"receipts/{filename}"


def resolve_receipt_pdf_path(relative_path: str | None) -> Path | None:
    if not relative_path:
        return None
    root = _receipt_root()
    candidate = (settings.storage_root / relative_path).resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None
    return candidate
