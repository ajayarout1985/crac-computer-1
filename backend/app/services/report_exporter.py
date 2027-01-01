"""CSV (formula-safe) and print-friendly PDF 1.4 table exporters for Phase 10 reports."""

from collections.abc import Sequence
import csv
from datetime import UTC, datetime
import io

from app.core.config import settings


def _sanitize_csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    # Neutralize spreadsheet formula injection when opened in Excel/Sheets
    if text and text[0] in {"=", "+", "-", "@", "\t", "\r"}:
        return f"'{text}"
    return text


def build_csv_bytes(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([_sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([_sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue().encode("utf-8-sig")


def _pdf_escape(text: str) -> str:
    safe = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("₹", "INR ")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _truncate(value: object, max_len: int) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= max_len else text[: max_len - 1] + "~"


def _make_page_stream(
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    summary_lines: Sequence[str],
    page_num: int,
    total_pages: int,
) -> bytes:
    cmds: list[str] = ["BT"]
    # Institute header
    cmds.append(
        f"/F2 14 Tf 1 0 0 1 36 560 Tm ({_pdf_escape(settings.institute_name)}) Tj"
    )
    cmds.append(f"/F2 11 Tf 1 0 0 1 36 542 Tm ({_pdf_escape(title)}) Tj")
    cmds.append(f"/F1 8 Tf 1 0 0 1 36 528 Tm ({_pdf_escape(subtitle)}) Tj")
    generated = f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}  |  Page {page_num}/{total_pages}"
    cmds.append(f"/F1 8 Tf 1 0 0 1 560 560 Tm ({_pdf_escape(generated)}) Tj")

    col_count = max(1, len(headers))
    usable_w = 770
    col_w = usable_w / col_count
    max_chars = max(8, int(col_w / 4.4))

    y = 504
    # Table header row
    cmds.append("ET")
    cmds.append(f"0.92 0.94 0.97 rg 34 {y - 4} 774 16 re f")
    cmds.append("0 0 0 rg BT")
    for idx, h in enumerate(headers):
        x = int(38 + idx * col_w)
        cmds.append(
            f"/F2 8 Tf 1 0 0 1 {x} {y} Tm ({_pdf_escape(_truncate(h, max_chars))}) Tj"
        )
    y -= 18

    for row in rows:
        for idx, cell in enumerate(row):
            x = int(38 + idx * col_w)
            cmds.append(
                f"/F1 7 Tf 1 0 0 1 {x} {y} Tm ({_pdf_escape(_truncate(cell, max_chars))}) Tj"
            )
        y -= 13

    if summary_lines and page_num == total_pages:
        y = max(44, y - 10)
        for line in summary_lines:
            cmds.append(f"/F2 8 Tf 1 0 0 1 38 {y} Tm ({_pdf_escape(line)}) Tj")
            y -= 12

    cmds.append("ET")
    return "\n".join(cmds).encode("latin-1")


def build_pdf_table_bytes(
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
    summary_lines: Sequence[str] = (),
) -> bytes:
    """Generate a valid landscape A4 PDF 1.4 report supporting multi-page tables."""
    rows_per_page = 32
    chunks = [
        rows[i : i + rows_per_page] for i in range(0, len(rows), rows_per_page)
    ] or [[]]
    total_pages = len(chunks)

    # Object IDs: 1=Catalog, 2=Pages, 3=Font F1, 4=Font F2, then pairs of (Page, Content)
    objects: list[bytes] = []
    page_ids: list[int] = []
    for idx in range(total_pages):
        page_ids.append(5 + idx * 2)

    objects.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(
        f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {total_pages} >> endobj\n".encode(
            "ascii"
        )
    )
    objects.append(
        b"3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
    )
    objects.append(
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n"
    )

    for idx, chunk in enumerate(chunks):
        page_id = 5 + idx * 2
        content_id = page_id + 1
        stream = _make_page_stream(
            title=title,
            subtitle=subtitle,
            headers=headers,
            rows=chunk,
            summary_lines=summary_lines,
            page_num=idx + 1,
            total_pages=total_pages,
        )
        objects.append(
            (
                f"{page_id} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                f"/Contents {content_id} 0 R >> endobj\n"
            ).encode("ascii")
        )
        objects.append(
            f"{content_id} 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"\nendstream endobj\n"
        )

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(output))
        output.extend(obj)
    xref_start = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        output.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    output.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_start}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(output)
