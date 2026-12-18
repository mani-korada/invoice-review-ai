# Invoice Review AI

A local accounts-payable demo that reads an invoice, checks it against a purchase order and goods receipt, and leaves the approval decision to a person. It is inspired by SAP S/4HANA FI/MM invoice verification, not connected to an SAP system.

![Reviewing a goods receipt exception](docs/review.png)

## Run on Windows

Requirements: Python 3.11 or 3.12. Install [Tesseract OCR](https://tesseract-ocr.github.io/tessdoc/Installation.html) with English language data for scans and images. PDFs with embedded text do not need the Tesseract binary.

Extract the ZIP. Open PowerShell in the extracted **InvoiceReviewAI** folder (the one containing app.py). Run:

~~~powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
tesseract --version
.\.venv\Scripts\python.exe app.py
~~~

If the Tesseract version command isn't recognized, use the actual location of the installed executable, for example:

~~~powershell
$env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
~~~

Then start or restart app.py. Open **http://127.0.0.1:5000**. No cloud key or SAP account is required.

On Linux/macOS, use python3 -m venv .venv and substitute .venv/bin/python in the commands. Ensure Tesseract and English data are installed and on PATH.

## Two-minute interview walkthrough

1. Select **Matched PDF**. Show the extracted fields and the page evidence. Compare PO-1042, receipt GR-20051, billed quantity and expected subtotal. Approve and download the **simulated** staging JSON.
2. Select **Goods receipt exception**. It bills 24 units, but only 18 were received. Try to approve: the app blocks approval and logs it. In a real process the AP reviewer would verify the receipt and request a correction, not edit a quantity just to pass a check.
3. Select **Scanned invoice** to show the OCR path, then **Same invoice, new file** to show that a duplicate can be recognized even when its file hash differs. Select the same file twice to demonstrate exact-file checking.
4. Explain the boundary: the software proposes extracted values; deterministic checks decide whether an invoice can be approved in the demo; a person decides whether to approve. Nothing is posted and no payment is made.

## Architecture and controls

~~~
PDF text extraction (PyMuPDF) or scanned PDF / image OCR (Tesseract)
  -> normalized invoice fields with page snippets
  -> optional local Ollama suggestions for missing fields
  -> arithmetic, duplicate and three-way matching checks
  -> human edit / approve / reject
  -> SQLite audit history and approved-only JSON export
~~~

- Nine fields: invoice number, vendor, invoice date, vendor GSTIN, PO number, billed quantity, subtotal, tax and total.
- Three-way check: invoice quantity versus ordered and received quantities, unit price × billed quantity versus taxable subtotal, and remaining receipt quantity after prior approvals.
- Duplicate candidates: identical document hash and normalized vendor + invoice number.
- GSTIN is checked for format only, not checked against a registry. This is an INR, English-language, single-line-item prototype, not tax or production accounting software.
- The demo stores extracted values, page snippets, review metadata and audit history in instance/invoice.sqlite3. It does not retain the original file or send data to a cloud service. Use fictional invoices for public demos. Keep the server on loopback; it is a single-user development app, not a production multi-user service.
- To start from a clean demo queue, stop the app and rename the instance folder. Only do this with demo records you no longer need.

### Optional local GenAI

Install [Ollama](https://ollama.com/), start its local server and download a model that supports structured outputs. Set OLLAMA_MODEL to its installed model tag in the same PowerShell window before running app.py:

~~~powershell
$env:OLLAMA_MODEL = 'your-installed-model-tag'
.\.venv\Scripts\python.exe app.py
~~~

The integration uses [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) on loopback only. It fills only missing fields, checks that each suggested value is present in an exact source quote on the claimed page, and labels model suggestions in the review UI. Evidence alone does not establish that the model chose the right value; a reviewer must check it. If Ollama is unavailable, the rules still run. The automated suite tests this path with a mocked Ollama response; a live model was not part of the verified demo.

## Verify and explain the results

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe evaluate.py
~~~

Verified baseline: 54/54 exact field matches across six bundled synthetic files, with two designed layouts and both PDF-text and OCR paths. The same scan appears as both an image and an image-only PDF. This is a fixture check, not a production accuracy claim. For a stronger next project milestone, publish a benchmark on 25–50 varied, de-identified or independently generated invoices and report per-field results for scans separately.

## Use it for job applications

**SAP direction:** SAP FI/AP, MM procurement support, SAP technical and process-automation trainee roles. Explain PO → goods receipt → invoice verification → exception handling. Use [SAP’s invoice verification documentation](https://help.sap.com/docs/SAP_ERP_SPV/65b1545de4cf409db91e81c6da53db5a/4760c353fad0b44ce10000000a174cb4.html) to distinguish this simulation from a real SAP implementation.

**AI/ML direction:** AI/ML, document AI, GenAI or Python developer roles. Discuss why you separate extraction from validation, compare text extraction with OCR, test against labeled fixtures, and require evidence for optional model suggestions.

**GitHub description:** Local invoice processing demo with PDF/OCR extraction, evidence review, SAP FI/MM-style three-way matching, and a SQLite audit trail.

**Resume wording to adapt after you have run it and can explain your contribution:**
- SAP-focused: Implemented an SAP FI/MM-inspired invoice verification prototype with purchase order and goods receipt matching, duplicate controls, exception handling, and an auditable review workflow.
- AI/ML-focused: Developed a Python document-processing workflow with PDF text extraction, Tesseract OCR, evidence-backed fields, and a reproducible synthetic evaluation.

Don't claim SAP integration, production accuracy, or a trained model. A future SAP-connected version could map the staging object to an actual supplier-invoice interface in an authorized sandbox.
