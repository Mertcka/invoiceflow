from decimal import Decimal
import unittest
from xml.etree import ElementTree as ET
from fastapi.testclient import TestClient
from invoiceflow.core import Draft, totals, validate, export_xml, CBC, CAC, UBL
from invoiceflow.extract import extract_fields, parse_amount
from invoiceflow.main import app

client = TestClient(app)

def sample():
    data = client.get("/api/demo").json()["draft"]
    data["confirmed"] = True
    return data

class ExtractionTests(unittest.TestCase):
    def test_localized_amounts(self):
        self.assertEqual(parse_amount("1.234,56"), Decimal("1234.56"))
        self.assertEqual(parse_amount("1,234.56"), Decimal("1234.56"))
        self.assertIsNone(parse_amount("1,234"))
        self.assertIsNone(parse_amount("NaN"))

    def test_extraction_german(self):
        result = extract_fields("Rechnungsnummer: RE-123\nRechnungsdatum: 30.11.2026\nNettobetrag: 450,00 EUR\nMwSt. 19%: 85,50 EUR\nGesamtbetrag: 535,50 EUR")
        self.assertEqual(result["fields"]["invoice_id"], "RE-123")
        self.assertEqual(result["fields"]["issue_date"], "2026-11-30")
        self.assertEqual(result["fields"]["expected_gross"], "535.50")
        self.assertEqual(len(result["evidence"]), 5)

    def test_conflicting_references_ignored(self):
        self.assertNotIn("invoice_id", extract_fields("Rechnungsnummer: A\nRechnungsnummer: B")["fields"])

class InvoiceTests(unittest.TestCase):
    def test_demo_totals(self):
        draft = Draft.model_validate(sample())
        self.assertEqual(totals(draft)["net"], Decimal("380.00"))
        self.assertEqual(totals(draft)["tax"], Decimal("72.20"))
        self.assertEqual(totals(draft)["gross"], Decimal("452.20"))
        self.assertTrue(validate(draft)["valid"])

    def test_fractional_quantity_and_mixed_rates(self):
        data = sample()
        data["lines"] = [{"description":"A","quantity":"1.125","unit_price":"1.00","vat_rate":"19"},
                         {"description":"B","quantity":"1","unit_price":"10.00","vat_rate":"7"}]
        data.update(expected_net=None, expected_tax=None, expected_gross=None)
        result = totals(Draft.model_validate(data))
        self.assertEqual(result["net"], Decimal("11.13"))
        self.assertEqual(result["tax"], Decimal("0.91"))
        self.assertEqual(result["gross"], Decimal("12.04"))

    def test_mismatch_blocks_export(self):
        data = sample(); data["expected_gross"] = "452.21"
        self.assertFalse(validate(Draft.model_validate(data))["valid"])
        self.assertEqual(client.post("/api/export", json=data).status_code, 422)

    def test_confirmation_required(self):
        data = sample(); data["confirmed"] = False
        self.assertEqual(client.post("/api/export", json=data).status_code, 422)

    def test_missing_name(self):
        data = sample(); data["supplier"]["name"] = " "
        self.assertFalse(validate(Draft.model_validate(data))["valid"])

    def test_invalid_rate(self):
        data = sample(); data["lines"][0]["vat_rate"] = "0"
        self.assertEqual(client.post("/api/validate", json=data).status_code, 422)

    def test_xml_escaping_and_values(self):
        data = sample(); data["supplier"]["name"] = "A & B <Example>"
        root = ET.fromstring(export_xml(Draft.model_validate(data)))
        self.assertEqual(root.tag, f"{{{UBL}}}Invoice")
        self.assertEqual(root.find(f".//{{{CBC}}}PayableAmount").text, "452.20")
        self.assertEqual(root.find(f".//{{{CBC}}}RegistrationName").text, "A & B <Example>")
        self.assertEqual(len(root.findall(f"{{{CAC}}}InvoiceLine")), 2)

    def test_control_characters_block_xml(self):
        data=sample(); data["supplier"]["name"]="bad\x01name"
        self.assertFalse(validate(Draft.model_validate(data))["valid"])

    def test_export_api(self):
        result = client.post("/api/export", json=sample())
        self.assertEqual(result.status_code, 200)
        self.assertIn("invoice-draft.xml", result.headers["content-disposition"])
        self.assertIn("DRAFT", result.text)

    def test_bad_pdf(self):
        self.assertEqual(client.post("/api/extract", content=b"wrong").status_code, 422)

    def test_real_pdf_upload(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        from io import BytesIO
        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream=DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 720 Td (Rechnungsnummer: INV-42) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
        buffer=BytesIO(); writer.write(buffer)
        response=client.post("/api/extract",content=buffer.getvalue())
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["fields"]["invoice_id"], "INV-42")
