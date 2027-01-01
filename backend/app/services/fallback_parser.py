from __future__ import annotations

import re
from datetime import datetime
from typing import List, Optional

from app.schemas import ExtractedInvoiceData, LineItemIn

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

DATE_TOKEN_PATTERN = (
    r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{4})"
)

AMOUNT_PATTERN = r"[-+]?\$?\s*(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"

HEADER_SKIP_WORDS = (
    "invoice",
    "tax invoice",
    "statement",
    "bill to",
    "remit to",
    "ship to",
    "page ",
    "--- page",
    "purchase order",
    "po number",
    "po no",
    "po #",
    "p.o.",
    "po box",
    "date",
    "due",
    "subtotal",
    "total",
    "city council",
)


def parse_date_string(raw: str) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip().rstrip(",.")
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    for fmt in ("%m/%d/%Y", "%m-%d-%Y", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%y", "%d/%m/%y"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    m = re.match(r"^([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})$", s)
    if m:
        month = MONTH_MAP.get(m.group(1).lower())
        if month:
            try:
                return datetime(int(m.group(3)), month, int(m.group(2))).strftime("%Y-%m-%d")
            except ValueError:
                return None
    m2 = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", s)
    if m2:
        month = MONTH_MAP.get(m2.group(2).lower())
        if month:
            try:
                return datetime(int(m2.group(3)), month, int(m2.group(1))).strftime("%Y-%m-%d")
            except ValueError:
                return None
    return None


def _parse_money(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    cleaned = re.sub(r"[^\d.\-]", "", raw.replace(",", ""))
    if not cleaned or cleaned in ("-", ".", "-."):
        return None
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def _first_match(patterns: List[str], text: str, flags: int = re.IGNORECASE) -> Optional[str]:
    for pat in patterns:
        m = re.search(pat, text, flags)
        if m:
            val = m.group(1).strip()
            if val:
                return val
    return None


def _detect_currency(text: str) -> str:
    if re.search(r"\bAUD\b|A\$", text):
        return "AUD"
    if re.search(r"\bEUR\b|€", text):
        return "EUR"
    if re.search(r"\bGBP\b|£", text):
        return "GBP"
    if re.search(r"\bCAD\b|C\$", text):
        return "CAD"
    return "USD"


def _extract_vendor_name(lines: List[str], full_text: str) -> Optional[str]:
    explicit = _first_match(
        [
            r"(?:vendor|supplier|from|biller|remit\s+to)\s*[:#]\s*([^\n]{2,80})",
        ],
        full_text,
    )
    if explicit and not re.search(r"\bcity\s+council\b", explicit, re.IGNORECASE):
        return explicit.strip(" ,:-")

    for line in lines[:12]:
        clean = line.strip()
        # Handle OCR/two-column headers where vendor name and "INVOICE" sit on one line
        clean = re.sub(
            r"\s+(?:tax\s+invoice|invoice|duplicate\s+copy|statement)\s*$",
            "",
            clean,
            flags=re.IGNORECASE,
        ).strip(" |-:")
        if len(clean) < 3 or len(clean) > 80:
            continue
        low = clean.lower()
        if any(tok in low for tok in HEADER_SKIP_WORDS):
            continue
        if re.match(r"^(?:ein|tax\s*id|abn|vat|tel|phone|fax|email)\b", low):
            continue
        if re.match(r"^[\d\s\-()+.:/]+$", clean):
            continue
        if "@" in clean or "www." in low or "http" in low:
            continue
        if re.match(r"^\d+\s+[A-Za-z]", clean) and any(
            st in low for st in ("st", "street", "ave", "avenue", "rd", "road", "blvd", "drive", "way", "suite")
        ):
            continue
        return clean
    return None


def _extract_amount_for_label(lines: List[str], label_patterns: List[str]) -> Optional[float]:
    for pat in label_patterns:
        regex = re.compile(rf"^\s*{pat}\s*(?:\([^)]*\))?\s*[:\-]?\s*({AMOUNT_PATTERN})\s*$", re.IGNORECASE)
        for line in reversed(lines):
            m = regex.match(line)
            if m:
                val = _parse_money(m.group(1))
                if val is not None:
                    return val
    # Second pass: inline match on any line
    for pat in label_patterns:
        regex = re.compile(rf"\b{pat}\b[^\n\d\-]{{0,24}}({AMOUNT_PATTERN})", re.IGNORECASE)
        matches = list(regex.finditer("\n".join(lines)))
        if matches:
            val = _parse_money(matches[-1].group(1))
            if val is not None:
                return val
    return None


def _extract_line_items(lines: List[str]) -> List[LineItemIn]:
    items: List[LineItemIn] = []
    # Pattern A: "<description>   <qty>   $<unit>   $<total>"
    pat_full = re.compile(
        r"^(?P<desc>.{3,100}?)\s{2,}(?P<qty>\d+(?:\.\d+)?)\s+\$?\s*(?P<unit>\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s+\$?\s*(?P<total>\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s*$"
    )
    # Pattern B: "<description> <qty> x $<unit> = $<total>" or single-spaced OCR table
    pat_single_space = re.compile(
        r"^(?P<desc>[A-Za-z][A-Za-z0-9\s\-/,()&.#]+?)\s+(?P<qty>\d+(?:\.\d+)?)\s+\$?(?P<unit>\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s+\$?(?P<total>\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s*$"
    )
    # Pattern C: "<description>   $<total>" (no qty/unit price printed)
    pat_desc_total = re.compile(
        r"^(?P<desc>[A-Za-z][A-Za-z0-9\s\-/,()&.#]{3,80}?)\s{2,}\$?(?P<total>\d{1,3}(?:,\d{3})*\.\d{2})\s*$"
    )

    in_table = False
    stop_words = ("subtotal", "sub-total", "sub total", "total", "tax", "sales tax", "gst", "vat", "balance due", "amount due", "payment instructions", "notes", "remit", "thank you")
    header_words = ("description", "qty", "quantity", "unit price", "amount", "line total")

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        low = line.lower()

        if sum(1 for hw in header_words if hw in low) >= 2:
            in_table = True
            continue

        if in_table and any(low.startswith(sw) for sw in stop_words):
            in_table = False
            continue

        if any(low.startswith(sw) for sw in stop_words):
            continue

        m = pat_full.match(line) or pat_single_space.match(line)
        if m:
            desc = m.group("desc").strip(" -:")
            if desc and len(desc) >= 2 and not any(sw in desc.lower() for sw in ("invoice", "date", "page")):
                items.append(
                    LineItemIn(
                        description=desc,
                        quantity=_parse_money(m.group("qty")),
                        unit_price=_parse_money(m.group("unit")),
                        line_total=_parse_money(m.group("total")),
                    )
                )
            continue

        if in_table:
            m_simple = pat_desc_total.match(line)
            if m_simple:
                desc = m_simple.group("desc").strip(" -:")
                if desc and len(desc) >= 3:
                    items.append(
                        LineItemIn(
                            description=desc,
                            quantity=None,
                            unit_price=None,
                            line_total=_parse_money(m_simple.group("total")),
                        )
                    )

    return items


def parse_invoice_text_fallback(raw_text: str) -> ExtractedInvoiceData:
    """
    Deterministic, non-AI heuristic fallback parser executed only when Gemini API
    is unconfigured or unavailable. Operates strictly on real extracted document text
    and leaves unreadable fields as None so missing-field validation highlights them.
    """
    text = (raw_text or "").strip()
    if not text:
        return ExtractedInvoiceData(
            confidence_notes="No readable text extracted from document; manual entry required."
        )

    lines = [
        ln.rstrip()
        for ln in text.splitlines()
        if ln.strip() and not ln.strip().startswith("--- Page")
    ]

    vendor_name = _extract_vendor_name(lines, text)

    invoice_number = _first_match(
        [
            r"(?:invoice\s*(?:number|no\.?|#)|inv\s*(?:no\.?|#))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{2,32})",
        ],
        text,
    )
    if invoice_number and invoice_number.lower() in ("date", "due", "total", "to"):
        invoice_number = None

    raw_inv_date = _first_match(
        [
            rf"(?:invoice\s+date|date\s+issued|issued\s+date)\s*[:\-]?\s*({DATE_TOKEN_PATTERN})",
            rf"(?<!due\s)(?<!payment\s)\bdate\s*[:\-]\s*({DATE_TOKEN_PATTERN})",
        ],
        text,
    )
    raw_due_date = _first_match(
        [
            rf"(?:due\s+date|payment\s+due|pay\s+by)\s*[:\-]?\s*({DATE_TOKEN_PATTERN})",
        ],
        text,
    )

    po_number = _first_match(
        [
            r"(?:purchase\s+order|p\.?\s*o\.?\s*(?:number|no\.?|#))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{2,28})",
        ],
        text,
    )

    vendor_tax_id = _first_match(
        [
            r"(?:ein|tax\s*id|abn|vat\s*(?:no\.?|#)?)\s*[:#\-]?\s*([A-Z0-9\-]{6,22})",
        ],
        text,
    )

    subtotal = _extract_amount_for_label(lines, [r"sub[\-\s]*total"])
    tax_amount = _extract_amount_for_label(lines, [r"sales\s+tax", r"tax", r"gst", r"vat"])

    # Prefer explicit "Total Due" / "Grand Total" / standalone "Total" without matching "Subtotal"
    total_amount = _extract_amount_for_label(
        lines,
        [r"grand\s+total", r"total\s+due", r"amount\s+due", r"balance\s+due", r"total\s+amount", r"(?<!sub[\-\s])(?<!sub)total"],
    )

    tax_rate: Optional[float] = None
    m_rate = re.search(r"(?:sales\s+tax|tax|gst|vat)\s*\(?\s*(\d{1,2}(?:\.\d{1,2})?)\s*%", text, re.IGNORECASE)
    if m_rate:
        try:
            tax_rate = float(m_rate.group(1))
        except ValueError:
            tax_rate = None

    # Handle case where "Tax (8.5%)   $123.45" wasn't caught cleanly by label regex
    if tax_amount is None:
        m_tax_paren = re.search(
            rf"(?:sales\s+tax|tax|gst|vat)[^\n\d]{{0,16}}\(?\d{{1,2}}(?:\.\d{{1,2}})?%\)?[^\n\d\-]{{0,16}}({AMOUNT_PATTERN})",
            text,
            re.IGNORECASE,
        )
        if m_tax_paren:
            tax_amount = _parse_money(m_tax_paren.group(1))

    line_items = _extract_line_items(lines)

    return ExtractedInvoiceData(
        vendor_name=vendor_name,
        vendor_tax_id=vendor_tax_id,
        invoice_number=invoice_number,
        invoice_date=parse_date_string(raw_inv_date) if raw_inv_date else None,
        due_date=parse_date_string(raw_due_date) if raw_due_date else None,
        currency=_detect_currency(text),
        purchase_order_number=po_number,
        line_items=line_items,
        subtotal=subtotal,
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        total_amount=total_amount,
        suspicious_observations=[],
        confidence_notes=(
            "Extracted with deterministic regex/layout fallback parser (NOT Gemini AI). "
            "Please verify all fields carefully before approval."
        ),
    )
