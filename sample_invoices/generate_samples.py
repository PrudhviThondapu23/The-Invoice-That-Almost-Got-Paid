"""
Generate realistic City Council invoice files (PDF & PNG) for testing the real
extraction, Tesseract OCR, validation, and duplicate-detection pipeline.

These files contain NO pre-populated database entries or fake AI outputs — they
are genuine documents you upload through the web application or API.
"""
from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).resolve().parent


def _write_pdf(filename: str, lines: list[tuple[str, float, float, int, bool]]) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)  # US Letter
    for text, x, y, size, bold in lines:
        font = "helv"
        if bold:
            font = "hebo"
        page.insert_text((x, y), text, fontsize=size, fontname=font, color=(0.08, 0.14, 0.22))
    # Subtle header rule
    page.draw_line((48, 128), (564, 128), color=(0.78, 0.82, 0.86), width=1.2)
    path = OUT_DIR / filename
    doc.save(str(path))
    doc.close()
    return path


def make_clean_parks_invoice() -> Path:
    lines = [
        ("Greenway Parks & Turf Services LLC", 48, 68, 16, True),
        ("420 Meadowbrook Ave, Springfield  |  EIN: 47-8821903", 48, 88, 9, False),
        ("TAX INVOICE", 455, 68, 15, True),
        ("Invoice Number: GW-2026-4108", 400, 92, 10, False),
        ("Invoice Date: 2026-11-15", 400, 108, 10, False),
        ("Due Date: 2026-12-15", 400, 122, 10, False),
        ("Bill To: City Council - Parks & Recreation Department", 48, 158, 10, True),
        ("PO Number: PO-2026-7731", 48, 174, 10, False),
        ("Description                                  Qty    Unit Price    Amount", 48, 224, 10, True),
        ("Central Park mowing & edging                 12     125.00        1500.00", 48, 250, 10, False),
        ("Sports field aeration service                 4     220.00         880.00", 48, 272, 10, False),
        ("Mulch delivery & spreading (cubic yd)         8      65.00         520.00", 48, 294, 10, False),
        ("Subtotal: $2,900.00", 412, 354, 10, False),
        ("Tax (8.0%): $232.00", 412, 374, 10, False),
        ("Total Due: $3,132.00", 412, 400, 12, True),
        ("Payment Terms: Net 30 days. Reference PO-2026-7731 on remittance.", 48, 456, 9, False),
    ]
    return _write_pdf("01_clean_parks_maintenance.pdf", lines)


def make_math_error_roadworks_invoice() -> Path:
    """Deliberate arithmetic error: line 1 wrong + subtotal + tax != total."""
    lines = [
        ("Apex Civil Roadworks Inc", 48, 68, 16, True),
        ("910 Industrial Pkwy, Springfield  |  EIN: 62-4410829", 48, 88, 9, False),
        ("INVOICE", 480, 68, 15, True),
        ("Invoice Number: ACR-2026-8842", 400, 92, 10, False),
        ("Invoice Date: 2026-11-28", 400, 108, 10, False),
        ("Due Date: 2026-12-28", 400, 122, 10, False),
        ("Bill To: City Council - Public Works Division", 48, 158, 10, True),
        ("PO Number: PO-2026-9014", 48, 174, 10, False),
        ("Description                                  Qty    Unit Price    Amount", 48, 224, 10, True),
        ("Asphalt pothole patching (tons)              10     340.00        3900.00", 48, 250, 10, False),
        ("Traffic cone rental & signage                 6     110.00         660.00", 48, 272, 10, False),
        ("Night crew standby surcharge                  2     450.00         900.00", 48, 294, 10, False),
        ("Subtotal: $5,460.00", 412, 354, 10, False),
        ("Tax (7.5%): $409.50", 412, 374, 10, False),
        ("Total Due: $6,369.50", 412, 400, 12, True),
        ("Thank you for your prompt payment.", 48, 456, 9, False),
    ]
    return _write_pdf("02_math_error_roadworks.pdf", lines)


def make_duplicate_parks_invoice() -> Path:
    """Different file bytes (different hash) but same vendor & invoice number as 01!"""
    lines = [
        ("Greenway Parks & Turf Services LLC", 48, 68, 16, True),
        ("420 Meadowbrook Ave, Springfield  |  EIN: 47-8821903", 48, 88, 9, False),
        ("DUPLICATE COPY", 435, 68, 14, True),
        ("Invoice Number: GW-2026-4108", 400, 92, 10, False),
        ("Invoice Date: 2026-11-15", 400, 108, 10, False),
        ("Due Date: 2026-12-15", 400, 122, 10, False),
        ("Bill To: City Council - Parks & Recreation Department", 48, 158, 10, True),
        ("PO Number: PO-2026-7731", 48, 174, 10, False),
        ("Description                                  Qty    Unit Price    Amount", 48, 224, 10, True),
        ("Central Park mowing & edging                 12     125.00        1500.00", 48, 250, 10, False),
        ("Sports field aeration service                 4     220.00         880.00", 48, 272, 10, False),
        ("Mulch delivery & spreading (cubic yd)         8      65.00         520.00", 48, 294, 10, False),
        ("Subtotal: $2,900.00", 412, 354, 10, False),
        ("Tax (8.0%): $232.00", 412, 374, 10, False),
        ("Total Due: $3,132.00", 412, 400, 12, True),
        ("Re-sent invoice copy for accounting convenience.", 48, 456, 9, False),
    ]
    return _write_pdf("03_duplicate_parks_maintenance.pdf", lines)


def make_missing_fields_suspicious_invoice() -> Path:
    """Missing invoice number and due date + urgent bank-detail change fraud wording."""
    lines = [
        ("Metro IT Advisory Group", 48, 68, 16, True),
        ("Suite 400, Harbor Plaza", 48, 88, 9, False),
        ("INVOICE", 480, 68, 15, True),
        ("Invoice Date: 2026-12-20", 400, 108, 10, False),
        ("Bill To: City Council - Finance Office", 48, 158, 10, True),
        ("Description                                  Qty    Unit Price    Amount", 48, 224, 10, True),
        ("Emergency security retainer                   1    4800.00        4800.00", 48, 250, 10, False),
        ("Subtotal: $4,800.00", 412, 330, 10, False),
        ("Tax (0.0%): $0.00", 412, 350, 10, False),
        ("Total Due: $4,800.00", 412, 376, 12, True),
        ("NOTICE: Our bank account details have changed.", 48, 434, 10, True),
        ("Please wire immediately to avoid penalty fees. Email only confirmation.", 48, 454, 10, False),
    ]
    return _write_pdf("04_missing_fields_and_bank_change.pdf", lines)


def make_scanned_png_invoice() -> Path:
    """Raster PNG invoice image that exercises Pillow preprocessing + Tesseract OCR."""
    width, height = 1400, 1800
    img = Image.new("RGB", (width, height), (252, 252, 250))
    draw = ImageDraw.Draw(img)

    try:
        font_lg = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 40)
        font_md = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 28)
        font_bold = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 28)
    except OSError:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()
        font_bold = ImageFont.load_default()

    draw.text((90, 90), "BrightBeam Municipal Lighting Co", fill=(20, 35, 55), font=font_lg)
    draw.text((90, 148), "745 Powerline Rd  |  EIN: 51-3094821", fill=(60, 70, 85), font=font_md)
    draw.text((980, 90), "INVOICE", fill=(15, 41, 66), font=font_lg)
    draw.text((900, 152), "Invoice Number: BB-2026-3091", fill=(20, 35, 55), font=font_md)
    draw.text((900, 194), "Invoice Date: 2026-12-01", fill=(20, 35, 55), font=font_md)
    draw.text((900, 236), "Due Date: 2026-12-31", fill=(20, 35, 55), font=font_md)

    draw.line((90, 295, 1310, 295), fill=(170, 180, 195), width=3)
    draw.text((90, 340), "Bill To: City Council - Street Operations", fill=(20, 35, 55), font=font_bold)
    draw.text((90, 386), "PO Number: PO-2026-5520", fill=(40, 50, 65), font=font_md)

    draw.text((90, 480), "Description", fill=(15, 41, 66), font=font_bold)
    draw.text((760, 480), "Qty", fill=(15, 41, 66), font=font_bold)
    draw.text((910, 480), "Unit Price", fill=(15, 41, 66), font=font_bold)
    draw.text((1120, 480), "Amount", fill=(15, 41, 66), font=font_bold)
    draw.line((90, 524, 1310, 524), fill=(190, 200, 210), width=2)

    rows = [
        ("LED Streetlamp Replacement Kit", "5", "180.00", "900.00"),
        ("Bucket Truck Inspection Labor", "3", "160.00", "480.00"),
    ]
    y = 555
    for desc, qty, unit, amt in rows:
        draw.text((90, y), desc, fill=(25, 35, 50), font=font_md)
        draw.text((775, y), qty, fill=(25, 35, 50), font=font_md)
        draw.text((915, y), unit, fill=(25, 35, 50), font=font_md)
        draw.text((1125, y), amt, fill=(25, 35, 50), font=font_md)
        y += 58

    draw.line((860, 740, 1310, 740), fill=(170, 180, 195), width=2)
    draw.text((880, 770), "Subtotal: $1,380.00", fill=(25, 35, 50), font=font_md)
    draw.text((880, 822), "Tax (6.0%): $82.80", fill=(25, 35, 50), font=font_md)
    draw.text((880, 882), "Total Due: $1,462.80", fill=(15, 41, 66), font=font_bold)

    path = OUT_DIR / "05_scanned_streetlights.png"
    img.save(str(path), format="PNG")
    return path


def main() -> None:
    created = [
        make_clean_parks_invoice(),
        make_math_error_roadworks_invoice(),
        make_duplicate_parks_invoice(),
        make_missing_fields_suspicious_invoice(),
        make_scanned_png_invoice(),
    ]
    for path in created:
        print(f"Generated: {path}")


if __name__ == "__main__":
    main()
