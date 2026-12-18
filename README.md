# Invoice Review AI

A portfolio project for document AI and SAP FI/MM-style accounts payable. It extracts invoice fields from text PDFs, scanned PDFs and images, shows the source text for each field, and checks the invoice against a simulated purchase order and goods receipt before anyone can approve it.

**[Try the live Vercel demo](https://manikanta-invoice-review-ai.vercel.app/)**

1. Click **Matched PDF**, approve the invoice, and download the simulated staging JSON.
2. Click **Goods receipt exception**. The invoice bills 24 units and the receipt shows 18; approval is blocked.
3. Click **Scanned invoice** to see real OCR. If the scan's GSTIN is unclear, the app leaves it blank for the reviewer instead of guessing.
4. Try **Same invoice, new file** after the matched PDF to see business-key duplicate detection.

## Two implementations

| Version | Stack | State | Extraction |
| --- | --- | --- | --- |
| Hosted at repository root | HTML, CSS, JavaScript, PDF.js, Tesseract.js, Vercel | Browser memory; reload clears the queue | Text PDF extraction and English OCR, fully in browser |
| [Local Python app](local-python/README.md) | Flask, PyMuPDF, Tesseract, SQLite | Local audit history | Text extraction and OCR, plus optional local Ollama suggestions |

Both versions cover an English INR single-line-item scenario and use fictional purchasing records. No file from the hosted app leaves the browser. Neither version connects to SAP or makes payments. SAP-oriented design reference: [Invoice Verification](https://help.sap.com/docs/SAP_ERP_SPV/65b1545de4cf409db91e81c6da53db5a/4760c353fad0b44ce10000000a174cb4.html).

## Run the browser version

Use Node 22 or newer:

~~~sh
npm ci
npm run build
python -m http.server 8000 --directory dist
~~~

Open http://localhost:8000. For Vercel, deploy the repository root; the config builds to dist and serves dependencies from the same origin. This project is a portfolio demo, not a production invoice-processing system.
