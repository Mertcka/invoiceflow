"""Invoice drafts, Decimal arithmetic, and UBL-shaped XML export."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal
import re
from xml.etree import ElementTree as ET
from pydantic import BaseModel, Field, StringConstraints, field_validator

Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3, allow_inf_nan=False)]
Rate = Annotated[Decimal, Field(gt=0, le=100, max_digits=5, decimal_places=2, allow_inf_nan=False)]
ShortText = Annotated[str, StringConstraints(max_length=200)]
CENT = Decimal("0.01")

class Party(BaseModel):
    name: ShortText = ""
    street: ShortText = ""
    city: ShortText = ""
    postcode: Annotated[str, Field(max_length=30)] = ""
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] = "DE"
    vat_id: Annotated[str, Field(max_length=40)] = ""

class Line(BaseModel):
    description: Annotated[str, Field(max_length=400)] = ""
    quantity: Quantity = Decimal("1")
    unit_price: Money = Decimal("0")
    vat_rate: Rate

class Draft(BaseModel):
    invoice_id: Annotated[str, Field(max_length=80)] = ""
    issue_date: date | None = None
    supplier: Party = Field(default_factory=Party)
    customer: Party = Field(default_factory=Party)
    currency: Literal["EUR"] = "EUR"
    lines: Annotated[list[Line], Field(max_length=100)] = Field(default_factory=list)
    expected_net: Money | None = None
    expected_tax: Money | None = None
    expected_gross: Money | None = None
    confirmed: bool = False

    @field_validator("issue_date")
    @classmethod
    def reasonable_date(cls, value):
        if value and not 1900 <= value.year <= 2200:
            raise ValueError("Date must be between 1900 and 2200.")
        return value

def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)

def totals(draft: Draft) -> dict:
    groups = defaultdict(lambda: Decimal("0"))
    line_totals = []
    for line in draft.lines:
        net = money(line.quantity * line.unit_price)
        line_totals.append(net)
        groups[line.vat_rate] += net
    breakdown = [{"rate": rate, "net": money(net), "tax": money(net * rate / 100)}
                 for rate, net in sorted(groups.items())]
    net = money(sum(line_totals, Decimal("0")))
    tax = money(sum((group["tax"] for group in breakdown), Decimal("0")))
    return {"net": net, "tax": tax, "gross": net + tax, "breakdown": breakdown,
            "line_totals": line_totals}

def validate(draft: Draft) -> dict:
    result = totals(draft)
    issues = []
    # XML 1.0 prohibits most control characters even when text is escaped.
    def check_text(value):
        if isinstance(value, str) and re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
            return True
        if isinstance(value, dict):
            return any(check_text(item) for item in value.values())
        if isinstance(value, list):
            return any(check_text(item) for item in value)
        return False
    if check_text(draft.model_dump()):
        issues.append("Remove invalid XML control characters from text fields.")
    if not draft.invoice_id.strip():
        issues.append("Invoice number is missing.")
    if not draft.issue_date:
        issues.append("Issue date is missing.")
    for role, party in (("Supplier", draft.supplier), ("Customer", draft.customer)):
        for field in ("name", "street", "city", "postcode"):
            if not getattr(party, field).strip():
                issues.append(f"{role}: {field} is missing.")
    if not draft.lines:
        issues.append("Add at least one invoice line.")
    for index, line in enumerate(draft.lines, 1):
        if not line.description.strip():
            issues.append(f"Line {index}: description is missing.")
        if line.unit_price <= 0:
            issues.append(f"Line {index}: unit price must be positive.")
    for key in ("net", "tax", "gross"):
        expected = getattr(draft, "expected_" + key)
        if expected is not None and result[key] != expected:
            issues.append(f"{key.title()} total mismatch: calculated {result[key]}, original {expected}.")
    if not draft.confirmed:
        issues.append("Confirm that you reviewed the data against the source.")
    return {"valid": not issues, "issues": issues, "totals": result}

UBL = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
ET.register_namespace("", UBL)
ET.register_namespace("cac", CAC)
ET.register_namespace("cbc", CBC)

def node(parent, ns, name, value=None, **attributes):
    child = ET.SubElement(parent, f"{{{ns}}}{name}", attributes)
    if value is not None:
        child.text = str(value)
    return child

def add_party(root, kind, data):
    party = node(node(root, CAC, kind), CAC, "Party")
    node(node(party, CAC, "PartyName"), CBC, "Name", data.name)
    address = node(party, CAC, "PostalAddress")
    for k, v in (("StreetName", data.street), ("CityName", data.city), ("PostalZone", data.postcode)):
        node(address, CBC, k, v)
    node(node(address, CAC, "Country"), CBC, "IdentificationCode", data.country)
    if data.vat_id.strip():
        scheme = node(party, CAC, "PartyTaxScheme")
        node(scheme, CBC, "CompanyID", data.vat_id)
        node(node(scheme, CAC, "TaxScheme"), CBC, "ID", "VAT")
    node(node(party, CAC, "PartyLegalEntity"), CBC, "RegistrationName", data.name)

def export_xml(draft: Draft) -> bytes:
    report = validate(draft)
    if not report["valid"]:
        raise ValueError("; ".join(report["issues"]))
    result = report["totals"]
    root = ET.Element(f"{{{UBL}}}Invoice")
    node(root, CBC, "UBLVersionID", "2.1")
    node(root, CBC, "ID", draft.invoice_id)
    node(root, CBC, "IssueDate", draft.issue_date.isoformat())
    node(root, CBC, "InvoiceTypeCode", "380")
    node(root, CBC, "Note", "DRAFT — requires independent schema, profile and legal validation before use.")
    node(root, CBC, "DocumentCurrencyCode", draft.currency)
    add_party(root, "AccountingSupplierParty", draft.supplier)
    add_party(root, "AccountingCustomerParty", draft.customer)

    def amount(parent, name, value):
        return node(parent, CBC, name, f"{money(value):.2f}", currencyID=draft.currency)

    tax = node(root, CAC, "TaxTotal")
    amount(tax, "TaxAmount", result["tax"])
    for group in result["breakdown"]:
        subtotal = node(tax, CAC, "TaxSubtotal")
        amount(subtotal, "TaxableAmount", group["net"])
        amount(subtotal, "TaxAmount", group["tax"])
        category = node(subtotal, CAC, "TaxCategory")
        node(category, CBC, "ID", "S")
        node(category, CBC, "Percent", group["rate"])
        node(node(category, CAC, "TaxScheme"), CBC, "ID", "VAT")
    legal = node(root, CAC, "LegalMonetaryTotal")
    for key, value in (("LineExtensionAmount", result["net"]), ("TaxExclusiveAmount", result["net"]),
                       ("TaxInclusiveAmount", result["gross"]), ("PayableAmount", result["gross"])):
        amount(legal, key, value)
    for index, (line, net) in enumerate(zip(draft.lines, result["line_totals"]), 1):
        itemline = node(root, CAC, "InvoiceLine")
        node(itemline, CBC, "ID", index)
        node(itemline, CBC, "InvoicedQuantity", line.quantity, unitCode="C62")
        amount(itemline, "LineExtensionAmount", net)
        item = node(itemline, CAC, "Item")
        node(item, CBC, "Name", line.description)
        cat = node(item, CAC, "ClassifiedTaxCategory")
        node(cat, CBC, "ID", "S")
        node(cat, CBC, "Percent", line.vat_rate)
        node(node(cat, CAC, "TaxScheme"), CBC, "ID", "VAT")
        amount(node(itemline, CAC, "Price"), "PriceAmount", line.unit_price)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
