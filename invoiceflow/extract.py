"""Conservative extraction of explicitly labelled fields from text PDFs."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 80
MAX_CHARS = 300_000

def parse_amount(text: str) -> Decimal | None:
    value = text.strip().replace(" ", "").replace("\u00a0", "")
    if "," in value and "." in value:
        decimal_separator = "," if value.rfind(",") > value.rfind(".") else "."
        grouping_separator = "." if decimal_separator == "," else ","
        value = value.replace(grouping_separator, "").replace(decimal_separator, ".")
    elif "," in value:
        if len(value.split(",")[-1]) != 2:
            return None  # Ambiguous thousands separator.
        value = value.replace(",", ".")
    elif "." in value and len(value.split(".")[-1]) != 2:
        return None
    try:
        parsed = Decimal(value)
        return parsed if parsed.is_finite() and 0 <= parsed < 10**10 else None
    except InvalidOperation:
        return None

PATTERNS = {
    "invoice_id": r"^\s*(?:Rechnungs(?:nummer|[- ]?Nr\.?)|Invoice\s*(?:number|no\.?|#))\s*[:#]?\s*([\w./-]{1,80})\s*$",
    "issue_date": r"^\s*(?:Rechnungsdatum|Invoice\s*date|Issue\s*date)\s*:?\s*(\d{1,4}[-./]\d{1,2}[-./]\d{2,4})\s*$",
    "expected_net": r"^\s*(?:Nettobetrag|Netto(?:summe)?|Net\s*total|Subtotal)\s*:?\s*([\d., ]+)\s*(?:EUR|€)?\s*$",
    "expected_tax": r"^\s*(?:MwSt\.?|USt\.?|VAT\s*total|Tax\s*total)(?:\s*\d{1,2}(?:[.,]\d+)?\s*%)?\s*:?\s*([\d., ]+)\s*(?:EUR|€)?\s*$",
    "expected_gross": r"^\s*(?:Bruttobetrag|Brutto(?:summe)?|Gesamtbetrag|Grand\s*total|Total\s*due)\s*:?\s*([\d., ]+)\s*(?:EUR|€)?\s*$",
}

def extract_fields(text: str) -> dict:
    fields, evidence = {}, []
    for field, pattern in PATTERNS.items():
        matches = list(re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE))
        values = {match.group(1).strip() for match in matches}
        if len(values) != 1:
            continue  # Ambiguous or absent labels are left for human entry.
        match = matches[0]
        raw = match.group(1).strip()
        value = raw
        if field == "issue_date":
            value = None
            for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    value = datetime.strptime(raw, fmt).date().isoformat()
                    break
                except ValueError:
                    pass
        elif field.startswith("expected_"):
            amount = parse_amount(raw)
            value = str(amount) if amount is not None else None
        if value is not None:
            fields[field] = value
            evidence.append({"field": field, "value": value, "source": match.group(0).strip()})
    return {"fields": fields, "evidence": evidence, "text": text}

def extract_pdf(data: bytes) -> dict:
    if not data.startswith(b"%PDF-"):
        raise ValueError("Upload a valid PDF document.")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError(f"Maximum {MAX_PAGES} pages.")
        pages = []
        total = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            total += len(text)
            if total > MAX_CHARS:
                raise ValueError("The document contains too much text.")
            pages.append(text)
        text = "\n".join(pages)
        if not text.strip():
            raise ValueError("No readable text. Scanned invoices need OCR first.")
        return extract_fields(text)
    except (PdfReadError, OSError, KeyError, TypeError, IndexError, RecursionError) as exc:
        raise ValueError("The PDF could not be read.") from exc
