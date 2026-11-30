# InvoiceFlow

**Local-first invoice review and structured XML export.**

InvoiceFlow is an educational portfolio project for document automation. It extracts candidate fields from text-based PDF invoices, lets a human review and complete them, checks selected arithmetic and completeness rules, and exports a UBL-shaped XML **draft**.

> **Important:** this prototype does not create certified XRechnung, ZUGFeRD, Peppol or EN 16931-compliant invoices. Its XML output requires independent schema, profile, tax and legal validation before any real business use.

## Features

- PDF upload with conservative, rule-based extraction of invoice number, issue date and labelled totals.
- German and English label support and unambiguous localized amount parsing.
- Original text and extracted evidence for human review.
- Editable suppliers, customers, invoice dates and line items.
- Exact decimal arithmetic for line net amounts and grouped VAT totals.
- Reconciliation with original invoice totals when provided.
- Export blocked until selected checks pass and the user confirms review.
- Structured XML draft with UBL 2.1 invoice namespaces.
- Fictional sample invoice for immediate testing.
- REST API, responsive frontend, automated tests and CI workflow.

## Architecture

```mermaid
flowchart LR
    A[PDF] --> B[Text extraction]
    B --> C[Label-based candidate fields]
    C --> D[Human review]
    E[Manual data entry] --> D
    D --> F[Decimal calculations]
    F --> G[Completeness and reconciliation]
    G -->|Checks pass + review confirmed| H[UBL-shaped XML draft]
    G -->|Problems| D
```

## Technology

| Component | Technology |
|---|---|
| API | Python 3.12, FastAPI, Pydantic |
| PDF extraction | pypdf |
| Field detection | Regular expressions and conservative parsing |
| Accounting calculations | Decimal, ROUND_HALF_UP |
| XML generation | Python ElementTree |
| UI | HTML, CSS, JavaScript |
| Tests / CI | unittest, FastAPI TestClient, GitHub Actions |

## Run locally

Clone the repository or extract the archive:

```bash
git clone https://github.com/Mertcka/invoiceflow.git
cd invoiceflow
```

From the project directory:

```bash
python -m venv .venv
```

Activate the virtual environment:

- Windows: `.venv\Scripts\Activate.ps1`
- macOS / Linux: `source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
python -m uvicorn invoiceflow.main:app --host 127.0.0.1 --port 8000
```

On Windows with Python 3.12 installed, double-clicking `start-windows.bat` also installs dependencies and starts the local server.

Open **http://127.0.0.1:8000**. Click **Load fictional sample**, compare the extracted text, review the populated draft, confirm it, validate and download the XML.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/extract | Extract text and labelled candidates from raw PDF bytes |
| GET | /api/demo | Fictional sample and review draft |
| POST | /api/validate | Calculate totals and report selected issues |
| POST | /api/export | Validate reviewed draft and download XML |
| GET | /docs | Interactive API documentation |

## Calculation rules

Each net line amount is rounded to two decimal places, then lines are grouped by their manually entered positive VAT rate. Tax is calculated and rounded per group. Net, tax and gross totals are returned as decimal strings. If original totals are supplied, the calculated and recorded amounts must match exactly.

The restricted draft model assumes EUR, positive standard-rated invoice lines, quantities in pieces, no discounts, allowances, prepayments, credits or withholding. It does not determine whether a tax rate or category is legally appropriate.

## Format reference

The XML structure uses the invoice and common-component namespaces described in the [OASIS Universal Business Language 2.1 specification](https://docs.oasis-open.org/ubl/os-UBL-2.1/UBL-2.1.html). This application only implements a small subset of the model, does not perform full XSD or Schematron validation, and makes no compliance claim. It does not embed XML in PDF/A-3 or implement a specific e-invoicing profile.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Tests cover German amount parsing, ambiguous extraction, actual PDF upload, mixed tax rates, fractional quantities, mismatched totals, mandatory review, missing data, invalid tax rates, XML escaping and draft export. The included CI workflow runs the test suite on push and pull requests.

## Privacy and limitations

- The application is intended for single-user local use on loopback. It has no account or access-control system; do not expose it publicly.
- Uploaded files are processed in memory and not written to disk by the application. Source text remains visible in the browser until replaced or refreshed.
- Only text-based, unencrypted PDFs are supported (10 MB, 80 pages). OCR is not implemented.
- Supplier/customer details and invoice line items must be entered by the reviewer for actual PDF uploads.
- Extraction may fail on unfamiliar layouts; it never guarantees completeness.
- The demonstration data is fictional.
- This is a prototype, not accounting or tax software.

## Project structure

```text
invoiceflow/     Data model, decimal calculations, PDF extraction, API
static/          Interactive document review interface
tests/           Automated tests
.github/         CI workflow
```

## Author

Mert Cakar · Computer Science / Artificial Intelligence

[GitHub](https://github.com/Mertcka)
