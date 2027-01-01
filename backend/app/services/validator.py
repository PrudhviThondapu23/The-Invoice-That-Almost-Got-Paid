from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from app.schemas import IssueCategory, IssueSeverity, RiskLevel

ZERO = Decimal("0.00")
QUANT = Decimal("0.01")

SUSPICIOUS_PATTERNS: List[Tuple[str, str, IssueSeverity]] = [
    (
        r"bank\s+(?:account|routing)(?:\s+(?:details?|info(?:rmation)?|numbers?))?\s+(?:has\s+|have\s+)?changed|bank\s+details?\s+(?:has\s+|have\s+)?changed|updated\s+bank(?:ing|\s+account)",
        "Possible bank-detail change notice detected in document text.",
        "warning",
    ),
    (r"wire\s+(?:immediately|today|urgently)|urgent\s+payment|pay\s+immediately|avoid\s+penalt", "Urgency or immediate wire payment language detected.", "warning"),
    (r"personal\s+account|gift\s+card|cryptocurrency|bitcoin|western\s+union", "Unusual payment method language detected for a municipal invoice.", "critical"),
    (r"do\s+not\s+call|email\s+only\s+confirmation", "Communication restriction language detected.", "warning"),
]


@dataclass
class IssueDraft:
    code: str
    category: IssueCategory
    severity: IssueSeverity
    field_path: Optional[str]
    message: str
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    related_invoice_id: Optional[int] = None


@dataclass
class ValidationSummary:
    issues: List[IssueDraft]
    risk_score: int
    risk_level: RiskLevel
    recommended_status: str


def to_decimal(val: Any) -> Optional[Decimal]:
    if val is None or isinstance(val, bool):
        return None
    try:
        d = Decimal(str(val))
        if not d.is_finite():
            return None
        return d
    except (InvalidOperation, ValueError):
        return None


def fmt_money(val: Decimal) -> str:
    return f"{val.quantize(QUANT, rounding=ROUND_HALF_UP):.2f}"


def normalize_vendor(name: Optional[str]) -> str:
    if not name:
        return ""
    s = name.lower().strip()
    s = re.sub(r"\b(inc|incorporated|llc|ltd|limited|corp|corporation|pty|co|company)\b\.?", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def normalize_invoice_number(inv_no: Optional[str]) -> str:
    if not inv_no:
        return ""
    return re.sub(r"[^a-z0-9]", "", inv_no.lower().strip())


def _canonical_inv_core(norm_inv: str) -> str:
    """Strip leading zeros from numeric runs to catch near-duplicates like INV-0012 vs INV-12."""
    return re.sub(r"0+(\d)", r"\1", norm_inv)


def _levenshtein_le_one(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(1 for x, y in zip(a, b) if x != y) == 1
    # Ensure a is shorter
    if len(a) > len(b):
        a, b = b, a
    i = j = diffs = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
        else:
            diffs += 1
            if diffs > 1:
                return False
            j += 1
    return True


def _parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw or not raw.strip():
        return None
    try:
        return datetime.strptime(raw.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def validate_invoice(
    invoice: Dict[str, Any],
    line_items: List[Dict[str, Any]],
    existing_invoices: List[Dict[str, Any]],
    *,
    tolerance: float = 0.02,
    is_ai_extracted: bool = False,
    extraction_method: str = "",
    ai_observations: Optional[List[str]] = None,
    raw_text: Optional[str] = None,
    today: Optional[date] = None,
) -> ValidationSummary:
    issues: List[IssueDraft] = []
    tol = Decimal(str(tolerance))
    ref_today = today or date.today()

    # 1. Extraction provenance transparency
    if not is_ai_extracted:
        issues.append(
            IssueDraft(
                code="NON_AI_EXTRACTION",
                category="extraction",
                severity="info",
                field_path="extraction_method",
                message=(
                    "Parsed using non-AI heuristic fallback (not Gemini AI). "
                    "Verify all extracted fields against the source document."
                    if extraction_method == "heuristic_fallback"
                    else "Extracted without live AI model. Manual verification required."
                ),
            )
        )

    # 2. Missing required fields
    required_fields = [
        ("vendor_name", "Vendor name", "critical"),
        ("invoice_number", "Invoice number", "critical"),
        ("invoice_date", "Invoice date", "warning"),
        ("due_date", "Due date", "warning"),
        ("subtotal", "Subtotal amount", "warning"),
        ("tax_amount", "Tax amount", "warning"),
        ("total_amount", "Total amount", "critical"),
    ]
    for field_key, label, severity in required_fields:
        val = invoice.get(field_key)
        is_missing = val is None or (isinstance(val, str) and not val.strip())
        if is_missing:
            issues.append(
                IssueDraft(
                    code=f"MISSING_{field_key.upper()}",
                    category="missing_field",
                    severity=severity,  # type: ignore[arg-type]
                    field_path=field_key,
                    message=f"{label} is missing or could not be extracted.",
                )
            )

    if not line_items:
        issues.append(
            IssueDraft(
                code="MISSING_LINE_ITEMS",
                category="missing_field",
                severity="warning",
                field_path="line_items",
                message="No line items were extracted. Add line items manually if itemized on the invoice.",
            )
        )

    # 3. Arithmetic validation (exact Decimal math)
    subtotal_dec = to_decimal(invoice.get("subtotal"))
    tax_dec = to_decimal(invoice.get("tax_amount"))
    total_dec = to_decimal(invoice.get("total_amount"))

    if subtotal_dec is not None and subtotal_dec < ZERO:
        issues.append(
            IssueDraft(
                code="NEGATIVE_SUBTOTAL",
                category="arithmetic",
                severity="warning",
                field_path="subtotal",
                message="Subtotal is negative (verify whether this is a credit memo).",
                actual_value=fmt_money(subtotal_dec),
            )
        )
    if tax_dec is not None and tax_dec < ZERO:
        issues.append(
            IssueDraft(
                code="NEGATIVE_TAX",
                category="arithmetic",
                severity="warning",
                field_path="tax_amount",
                message="Tax amount is negative.",
                actual_value=fmt_money(tax_dec),
            )
        )
    if total_dec is not None and total_dec <= ZERO:
        issues.append(
            IssueDraft(
                code="NON_POSITIVE_TOTAL",
                category="arithmetic",
                severity="critical",
                field_path="total_amount",
                message="Total amount is zero or negative.",
                actual_value=fmt_money(total_dec),
            )
        )

    computed_lines_sum = ZERO
    line_totals_present = 0
    qty_unit_missing_count = 0

    for idx, item in enumerate(line_items):
        qty = to_decimal(item.get("quantity"))
        unit_price = to_decimal(item.get("unit_price"))
        line_total = to_decimal(item.get("line_total"))

        if qty is None or unit_price is None:
            qty_unit_missing_count += 1

        if qty is not None and unit_price is not None:
            expected_line = (qty * unit_price).quantize(QUANT, rounding=ROUND_HALF_UP)
            if line_total is not None:
                diff = abs(expected_line - line_total.quantize(QUANT, rounding=ROUND_HALF_UP))
                if diff > tol:
                    issues.append(
                        IssueDraft(
                            code="LINE_ITEM_MATH_MISMATCH",
                            category="arithmetic",
                            severity="critical",
                            field_path=f"line_items[{idx}].line_total",
                            message=(
                                f"Line {idx + 1} ('{item.get('description', 'item')}'): "
                                f"{qty} × {fmt_money(unit_price)} = {fmt_money(expected_line)}, "
                                f"but printed total is {fmt_money(line_total)} (diff {fmt_money(diff)})."
                            ),
                            expected_value=fmt_money(expected_line),
                            actual_value=fmt_money(line_total),
                        )
                    )
                computed_lines_sum += line_total
                line_totals_present += 1
            else:
                computed_lines_sum += expected_line
                line_totals_present += 1
        elif line_total is not None:
            computed_lines_sum += line_total
            line_totals_present += 1

        if line_total is not None and line_total < ZERO:
            issues.append(
                IssueDraft(
                    code="NEGATIVE_LINE_TOTAL",
                    category="arithmetic",
                    severity="warning",
                    field_path=f"line_items[{idx}].line_total",
                    message=f"Line {idx + 1} has a negative total ({fmt_money(line_total)}).",
                    actual_value=fmt_money(line_total),
                )
            )

    if line_items and qty_unit_missing_count > 0:
        issues.append(
            IssueDraft(
                code="PARTIAL_LINE_ITEM_QUANTITIES",
                category="missing_field",
                severity="info",
                field_path="line_items",
                message=(
                    f"{qty_unit_missing_count} of {len(line_items)} line item(s) lack quantity or unit price."
                ),
            )
        )

    if line_totals_present > 0 and subtotal_dec is not None:
        sum_q = computed_lines_sum.quantize(QUANT, rounding=ROUND_HALF_UP)
        sub_q = subtotal_dec.quantize(QUANT, rounding=ROUND_HALF_UP)
        diff = abs(sum_q - sub_q)
        if diff > tol:
            issues.append(
                IssueDraft(
                    code="LINE_SUM_SUBTOTAL_MISMATCH",
                    category="arithmetic",
                    severity="critical",
                    field_path="subtotal",
                    message=(
                        f"Sum of line items ({fmt_money(sum_q)}) does not equal subtotal "
                        f"({fmt_money(sub_q)}; difference {fmt_money(diff)})."
                    ),
                    expected_value=fmt_money(sum_q),
                    actual_value=fmt_money(sub_q),
                )
            )

    if subtotal_dec is not None and total_dec is not None:
        effective_tax = tax_dec if tax_dec is not None else ZERO
        expected_total = (subtotal_dec + effective_tax).quantize(QUANT, rounding=ROUND_HALF_UP)
        actual_total = total_dec.quantize(QUANT, rounding=ROUND_HALF_UP)
        diff = abs(expected_total - actual_total)
        if diff > tol:
            issues.append(
                IssueDraft(
                    code="SUBTOTAL_TAX_TOTAL_MISMATCH",
                    category="arithmetic",
                    severity="critical",
                    field_path="total_amount",
                    message=(
                        f"Subtotal ({fmt_money(subtotal_dec)}) + tax ({fmt_money(effective_tax)}) = "
                        f"{fmt_money(expected_total)}, but invoice total is {fmt_money(actual_total)} "
                        f"(difference {fmt_money(diff)})."
                    ),
                    expected_value=fmt_money(expected_total),
                    actual_value=fmt_money(actual_total),
                )
            )

    # 4. Date validation
    inv_dt = _parse_iso_date(invoice.get("invoice_date"))
    due_dt = _parse_iso_date(invoice.get("due_date"))

    if invoice.get("invoice_date") and inv_dt is None:
        issues.append(
            IssueDraft(
                code="INVALID_INVOICE_DATE",
                category="date",
                severity="warning",
                field_path="invoice_date",
                message=f"Invoice date '{invoice.get('invoice_date')}' is not a valid YYYY-MM-DD date.",
                actual_value=str(invoice.get("invoice_date")),
            )
        )
    if invoice.get("due_date") and due_dt is None:
        issues.append(
            IssueDraft(
                code="INVALID_DUE_DATE",
                category="date",
                severity="warning",
                field_path="due_date",
                message=f"Due date '{invoice.get('due_date')}' is not a valid YYYY-MM-DD date.",
                actual_value=str(invoice.get("due_date")),
            )
        )

    if inv_dt and due_dt and due_dt < inv_dt:
        issues.append(
            IssueDraft(
                code="DUE_BEFORE_INVOICE_DATE",
                category="date",
                severity="critical",
                field_path="due_date",
                message=f"Due date ({due_dt.isoformat()}) is earlier than invoice date ({inv_dt.isoformat()}).",
                expected_value=f">= {inv_dt.isoformat()}",
                actual_value=due_dt.isoformat(),
            )
        )

    if inv_dt:
        age_days = (ref_today - inv_dt).days
        if age_days > 180:
            issues.append(
                IssueDraft(
                    code="STALE_INVOICE_DATE",
                    category="date",
                    severity="warning",
                    field_path="invoice_date",
                    message=f"Invoice date ({inv_dt.isoformat()}) is {age_days} days old.",
                    actual_value=inv_dt.isoformat(),
                )
            )
        elif age_days < -30:
            issues.append(
                IssueDraft(
                    code="FUTURE_INVOICE_DATE",
                    category="date",
                    severity="warning",
                    field_path="invoice_date",
                    message=f"Invoice date ({inv_dt.isoformat()}) is more than 30 days in the future.",
                    actual_value=inv_dt.isoformat(),
                )
            )

    # 5. Four-tier duplicate invoice detection
    curr_id = invoice.get("id")
    curr_sha = invoice.get("file_sha256") or ""
    curr_vendor = normalize_vendor(invoice.get("vendor_name"))
    curr_inv_no = normalize_invoice_number(invoice.get("invoice_number"))
    curr_core = _canonical_inv_core(curr_inv_no)

    flagged_exact_file = False
    flagged_exact_inv = False
    flagged_near_inv = False
    flagged_repeat_amount = False

    for other in existing_invoices:
        if curr_id is not None and other.get("id") == curr_id:
            continue
        other_id = other.get("id")
        other_pub = other.get("public_id") or f"#{other_id}"

        # Tier 1: Identical file bytes (SHA-256)
        if curr_sha and other.get("file_sha256") == curr_sha and not flagged_exact_file:
            flagged_exact_file = True
            issues.append(
                IssueDraft(
                    code="DUPLICATE_FILE_HASH",
                    category="duplicate",
                    severity="critical",
                    field_path="original_filename",
                    message=(
                        f"Identical file already uploaded as {other.get('original_filename')} ({other_pub})."
                    ),
                    expected_value="Unique file",
                    actual_value=f"Matches {other_pub}",
                    related_invoice_id=other_id,
                )
            )
            continue

        other_vendor = other.get("normalized_vendor") or normalize_vendor(other.get("vendor_name"))
        other_inv_no = other.get("normalized_invoice_number") or normalize_invoice_number(
            other.get("invoice_number")
        )

        # Tier 2: Same normalized vendor + same normalized invoice number
        if curr_vendor and curr_inv_no and other_vendor == curr_vendor and other_inv_no == curr_inv_no:
            if not flagged_exact_inv:
                flagged_exact_inv = True
                issues.append(
                    IssueDraft(
                        code="DUPLICATE_VENDOR_INVOICE_NUMBER",
                        category="duplicate",
                        severity="critical",
                        field_path="invoice_number",
                        message=(
                            f"Duplicate invoice number '{invoice.get('invoice_number')}' from "
                            f"'{invoice.get('vendor_name')}' matches existing record {other_pub} "
                            f"(status: {other.get('status')})."
                        ),
                        expected_value="Unique invoice number per vendor",
                        actual_value=str(invoice.get("invoice_number")),
                        related_invoice_id=other_id,
                    )
                )
            continue

        # Tier 3: Same vendor + near-duplicate invoice number (leading zeros or 1-char typo)
        if curr_vendor and curr_inv_no and other_vendor == curr_vendor and other_inv_no:
            other_core = _canonical_inv_core(other_inv_no)
            if (
                (curr_core and other_core and curr_core == other_core)
                or (len(curr_inv_no) >= 5 and len(other_inv_no) >= 5 and _levenshtein_le_one(curr_inv_no, other_inv_no))
            ) and not flagged_near_inv:
                flagged_near_inv = True
                issues.append(
                    IssueDraft(
                        code="NEAR_DUPLICATE_INVOICE_NUMBER",
                        category="duplicate",
                        severity="warning",
                        field_path="invoice_number",
                        message=(
                            f"Invoice number '{invoice.get('invoice_number')}' closely resembles "
                            f"'{other.get('invoice_number')}' from the same vendor ({other_pub})."
                        ),
                        expected_value="Distinct invoice number",
                        actual_value=str(invoice.get("invoice_number")),
                        related_invoice_id=other_id,
                    )
                )
                continue

        # Tier 4: Same vendor + same total amount within 30 days
        other_total = to_decimal(other.get("total_amount"))
        if (
            curr_vendor
            and other_vendor == curr_vendor
            and total_dec is not None
            and other_total is not None
            and abs(total_dec - other_total) <= tol
            and total_dec > ZERO
        ):
            other_dt = _parse_iso_date(other.get("invoice_date"))
            within_window = True
            if inv_dt and other_dt:
                within_window = abs((inv_dt - other_dt).days) <= 30
            if within_window and not flagged_repeat_amount:
                flagged_repeat_amount = True
                issues.append(
                    IssueDraft(
                        code="POSSIBLE_DUPLICATE_AMOUNT",
                        category="duplicate",
                        severity="warning",
                        field_path="total_amount",
                        message=(
                            f"Same vendor and identical total ({fmt_money(total_dec)}) as "
                            f"{other_pub} (invoice {other.get('invoice_number') or 'unknown'})."
                        ),
                        expected_value="Verify non-duplicate billing",
                        actual_value=fmt_money(total_dec),
                        related_invoice_id=other_id,
                    )
                )

    # 6. Suspicious text & AI observations
    if raw_text:
        for pattern, message, severity in SUSPICIOUS_PATTERNS:
            if re.search(pattern, raw_text, re.IGNORECASE):
                issues.append(
                    IssueDraft(
                        code="SUSPICIOUS_TEXT_SIGNAL",
                        category="anomaly",
                        severity=severity,
                        field_path=None,
                        message=message,
                    )
                )

    for obs in ai_observations or []:
        cleaned = str(obs).strip()
        if cleaned:
            issues.append(
                IssueDraft(
                    code="AI_SUSPICIOUS_OBSERVATION",
                    category="anomaly",
                    severity="warning",
                    field_path=None,
                    message=f"Gemini visual observation: {cleaned}",
                )
            )

    # 7. Deterministic risk scoring (0-100)
    score = 0
    has_critical = False
    has_warning = False
    has_dup_critical = False

    for issue in issues:
        if issue.severity == "critical":
            has_critical = True
            score += 35 if issue.category in ("duplicate", "arithmetic") else 25
            if issue.category == "duplicate":
                has_dup_critical = True
        elif issue.severity == "warning":
            has_warning = True
            score += 12 if issue.category in ("duplicate", "anomaly") else 8
        else:
            score += 2

    score = min(100, score)

    if score >= 65 or has_dup_critical:
        risk_level: RiskLevel = "critical"
    elif score >= 35 or has_critical:
        risk_level = "high"
    elif score >= 12 or has_warning:
        risk_level = "medium"
    else:
        risk_level = "low"

    if has_critical or has_warning:
        recommended_status = "needs_review"
    else:
        recommended_status = "ready_for_approval"

    return ValidationSummary(
        issues=issues,
        risk_score=score,
        risk_level=risk_level,
        recommended_status=recommended_status,
    )
