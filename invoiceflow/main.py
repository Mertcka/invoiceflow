"""FastAPI endpoints for a single-user local invoice review workspace."""
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from .core import Draft, validate, export_xml
from .extract import MAX_BYTES, extract_pdf, extract_fields

app = FastAPI(title="InvoiceFlow", version="1.0.0")
STATIC = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")

@app.post("/api/extract")
async def extract(request: Request):
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "The PDF exceeds 10 MB.")
    try:
        return await run_in_threadpool(extract_pdf, bytes(data))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

@app.get("/api/demo")
def demo():
    sample = """EXAMPLE INVOICE — FICTIONAL DATA
Supplier: Northstar Digital GmbH
Customer: Horizon Workshop GmbH
Rechnungsnummer: INV-DEMO-001
Rechnungsdatum: 30.11.2026
2 × Process consulting, EUR 150.00
1 × Technical documentation, EUR 80.00
Nettobetrag: 380,00 EUR
MwSt. 19%: 72,20 EUR
Gesamtbetrag: 452,20 EUR"""
    result = extract_fields(sample)
    result["draft"] = {
        **result["fields"],
        "supplier": {"name": "Northstar Digital GmbH", "street": "Example Street 1", "city": "Iserlohn", "postcode": "58636", "country": "DE"},
        "customer": {"name": "Horizon Workshop GmbH", "street": "Sample Avenue 2", "city": "Dortmund", "postcode": "44135", "country": "DE"},
        "currency": "EUR",
        "lines": [
            {"description": "Process consulting", "quantity": "2", "unit_price": "150.00", "vat_rate": "19"},
            {"description": "Technical documentation", "quantity": "1", "unit_price": "80.00", "vat_rate": "19"}
        ]
    }
    return result

@app.post("/api/validate")
def validate_draft(draft: Draft):
    return validate(draft)

@app.post("/api/export")
def export(draft: Draft):
    try:
        xml = export_xml(draft)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(content=xml, media_type="application/xml",
                    headers={"Content-Disposition": 'attachment; filename="invoice-draft.xml"'})
