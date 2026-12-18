import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app
from invoice import FIELDS, checks, document, extract, llm_fill

FIXTURES=Path(__file__).resolve().parents[1]/"samples"
LABELS=json.loads((FIXTURES/"expected.json").read_text(encoding="utf-8"))

class ExtractionTests(unittest.TestCase):
    def test_synthetic_extraction_with_evidence(self):
        for filename,expected in LABELS.items():
            with self.subTest(filename=filename):
                pages,kind=document((FIXTURES/filename).read_bytes())
                self.assertEqual("OCR" in kind, filename in {"scan.png","scan-image-only.pdf"})
                got,evidence=extract(pages)
                self.assertEqual(got,expected)
                self.assertEqual(evidence.keys(),got.keys())
                self.assertTrue(all(ev["quote"] in pages[ev["page"]-1] for ev in evidence.values()))
    def test_conflicting_numbers_go_to_review(self):
        got,_=extract(["Invoice number: AA-1\nInvoice number: AA-2"])
        self.assertNotIn("invoice_number",got)
    def test_local_model_suggestions_must_quote_source(self):
        class FakeResponse(io.StringIO):
            pass
        text="Billed by: Acme Office Supply"
        with patch.dict("os.environ", {"OLLAMA_MODEL":"mock-local"}), patch("urllib.request.build_opener") as opener:
            content={"vendor":{"page":1,"quote":text,"value":"Acme Office Supply"},
                     "invoice_number":{"page":1,"quote":"Invented: XX-1","value":"XX-1"}}
            opener.return_value.open.return_value=FakeResponse(json.dumps({"message":{"content":json.dumps(content)}}))
            vals,evidence={},{}
            self.assertIn("1 evidence-backed",llm_fill([text],vals,evidence))
            self.assertEqual(vals,{"vendor":"Acme Office Supply"})
            self.assertEqual(evidence["vendor"]["method"],"local LLM")
    def test_amount_and_receipt_rules(self):
        self.assertEqual(checks(LABELS["matched.pdf"])[1],[])
        self.assertTrue(any("grand total" in x for x in checks(LABELS["bad-total.pdf"])[1]))
        self.assertTrue(any("received" in x for x in checks(LABELS["receipt-gap.pdf"])[1]))

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app=create_app({"TESTING":True,"DATABASE":str(Path(self.tmp.name)/"test.sqlite3")})
        self.client=self.app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token=session["csrf"]
    def post(self,path,**data):
        return self.client.post(path,data={"csrf":self.token,**data})
    def sample(self,name):
        r=self.post("/sample/"+name)
        self.assertEqual(r.status_code,303)
        return r.headers["Location"]
    def test_approve_and_export(self):
        p=self.sample("matched.pdf")
        self.assertEqual(self.client.get("/export/1.json").status_code,409)
        self.post(p,action="approve",**LABELS["matched.pdf"])
        self.assertIn(b"Approved for simulated ERP staging",self.client.get(p).data)
        r=self.client.get("/export/1.json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json["mode"],"simulation-only")
        self.assertEqual(r.json["goods_receipt"],"GR-20051")
        r.close()
        self.assertEqual(self.post(p,action="reject",reason="cannot undo").status_code,409)
    def test_review_resolution_and_rejection(self):
        p=self.sample("bad-total.pdf")
        self.post(p,action="approve",**LABELS["bad-total.pdf"])
        self.assertIn(b"Approval blocked",self.client.get(p).data)
        self.post(p,action="approve",**dict(LABELS["bad-total.pdf"],total="14750.00"))
        self.assertIn(b"Grand total (INR)",self.client.get(p).data)
        self.assertIn(b"Fields edited",self.client.get(p).data)
        p=self.sample("receipt-gap.pdf")
        self.post(p,action="reject",reason="Await remaining goods")
        self.assertIn(b"Await remaining goods",self.client.get(p).data)
        self.assertEqual(self.client.get("/export/2.json").status_code,409)
    def test_identical_and_business_duplicate(self):
        first=self.sample("matched.pdf")
        second=self.sample("matched.pdf")
        third=self.sample("reused-number.pdf")
        self.assertIn(b"Identical file",self.client.get(second).data)
        self.assertIn(b"Same vendor and invoice number",self.client.get(third).data)
        self.post(first,action="approve",**LABELS["matched.pdf"])
        self.post(third,action="approve",**LABELS["reused-number.pdf"])
        self.assertEqual(self.client.get("/export/3.json").status_code,409)
    def test_remaining_receipt_balance(self):
        first=self.sample("matched.pdf")
        self.post(first,action="approve",**LABELS["matched.pdf"])
        second=self.sample("reused-number.pdf")
        self.post(second,action="approve",**dict(LABELS["reused-number.pdf"],invoice_number="AX-999"))
        self.assertIn(b"remaining receipt balance",self.client.get(second).data)
        self.assertEqual(self.client.get("/export/2.json").status_code,409)
    def test_common_upload_failures(self):
        self.assertEqual(self.client.post("/upload",data={}).status_code,403)
        r=self.post("/upload",invoice=(io.BytesIO(b"not an image"),"bad.pdf"))
        self.assertIn(b"Could not read",self.client.get(r.headers["Location"]).data)
        r=self.post("/upload",invoice=(io.BytesIO(b"x"*(10*1024*1024)),"large.pdf"))
        self.assertEqual(r.status_code,413)
    def test_real_multipart_upload(self):
        r=self.post("/upload",invoice=(io.BytesIO((FIXTURES/"scan.png").read_bytes()),"upload.png"))
        self.assertEqual(r.status_code,303)
        page=self.client.get(r.headers["Location"]).data
        self.assertIn(b"Deccan Office Supplies",page)
        self.assertIn(b"No exceptions",page)

if __name__=="__main__":
    unittest.main()
