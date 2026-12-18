"""Local, single-user invoice review workspace."""
import hashlib, io, json, os, secrets, sqlite3
from contextlib import closing
from pathlib import Path
from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, send_file, session, url_for)
from PIL import Image, UnidentifiedImageError
from pytesseract import TesseractError, TesseractNotFoundError
from invoice import FIELDS, DEMO_PO, checks, document, extract, llm_fill, norm

ROOT = Path(__file__).resolve().parent
SAMPLES = {"matched.pdf":"01 · Matched PDF", "scan.png":"02 · Scanned invoice",
           "receipt-gap.pdf":"03 · Goods receipt exception", "bad-total.pdf":"04 · GST arithmetic exception",
           "reused-number.pdf":"05 · Same invoice, new file"}

def create_app(config=None):
    app = Flask(__name__)
    app.config.update(DATABASE=str(ROOT/"instance"/"invoice.sqlite3"), SECRET_KEY=secrets.token_hex(32),
                      MAX_CONTENT_LENGTH=10*1024*1024, SESSION_COOKIE_SAMESITE="Strict",
                      TRUSTED_HOSTS=["127.0.0.1","localhost","::1"])
    if config:
        app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(app.config["DATABASE"])) as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS invoice (
            id INTEGER PRIMARY KEY, filename TEXT NOT NULL, sha TEXT NOT NULL,
            originals TEXT NOT NULL, current TEXT NOT NULL, evidence TEXT NOT NULL,
            method TEXT NOT NULL, note TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending review',
            created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS invoice_sha ON invoice(sha);
        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoice(id),
            action TEXT NOT NULL, detail TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)
    def db():
        if "db" not in g:
            g.db=sqlite3.connect(app.config["DATABASE"], timeout=8)
            g.db.row_factory=sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close(_):
        c=g.pop("db",None)
        if c is not None:
            c.close()

    @app.before_request
    def protect():
        if request.method == "POST" and not secrets.compare_digest(session.get("csrf", ""), request.form.get("csrf", "") or ""):
            abort(403)
        if request.method == "POST" and not session.get("csrf"):
            abort(403)
        session.setdefault("csrf", secrets.token_urlsafe(24))

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"]="nosniff"
        resp.headers["Cache-Control"]="no-store"
        resp.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
        return resp

    def audit(c, ident, event, details):
        c.execute("INSERT INTO audit(invoice_id,action,detail) VALUES(?,?,?)", (ident,event,details))

    def find(ident):
        row=db().execute("SELECT * FROM invoice WHERE id=?", (ident,)).fetchone()
        if row is None:
            abort(404)
        return row

    def duplicate(c, row, vals):
        vendor=norm(vals.get("vendor")); number=norm(vals.get("invoice_number"))
        for old in c.execute("SELECT id, sha, current FROM invoice WHERE status!='Rejected' AND id!=? AND (id<? OR status='Approved') ORDER BY id", (row["id"], row["id"])):
            if old["sha"]==row["sha"]:
                return f"Identical file already exists (review #{old['id']})."
            prev=json.loads(old["current"])
            if vendor and number and (vendor,number)==(norm(prev.get("vendor")),norm(prev.get("invoice_number"))):
                return f"Same vendor and invoice number as review #{old['id']}."
        return ""

    def workflow_checks(c, row, vals):
        normalized, issues=checks(vals)
        dup=duplicate(c,row,vals)
        if dup:
            issues.append(dup)
        po_id=normalized.get("po_number")
        if po_id in DEMO_PO and "quantity" in normalized:
            billed = 0
            for old in c.execute("SELECT current FROM invoice WHERE status='Approved' AND id!=?", (row["id"],)):
                data=json.loads(old["current"])
                if data.get("po_number")==po_id:
                    billed+=int(data["quantity"])
            if billed and int(normalized["quantity"])+billed > DEMO_PO[po_id]["received"]:
                issues.append(f"Quantity exceeds the remaining receipt balance ({max(0, DEMO_PO[po_id]['received']-billed)} units).")
        return issues

    def ingest(raw, name):
        try:
            pages, method=document(raw)
            vals,evidence=extract(pages)
            note=llm_fill(pages,vals,evidence)
        except (ValueError, RuntimeError, OSError, UnidentifiedImageError, TesseractError,
                TesseractNotFoundError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            if isinstance(exc,TesseractNotFoundError):
                flash("OCR needs Tesseract. Install it or try the matched text PDF.", "error")
            else:
                flash("Could not read this document. Use an unlocked PDF (1–8 pages), PNG or JPEG.", "error")
            return redirect(url_for("index"),code=303)
        c=db()
        with c:
            cur=c.execute("INSERT INTO invoice(filename,sha,originals,current,evidence,method,note) VALUES(?,?,?,?,?,?,?)",
                          (name[:160],hashlib.sha256(raw).hexdigest(),json.dumps(vals),json.dumps(vals),json.dumps(evidence),method,note))
            ident=cur.lastrowid
            audit(c,ident,"Extracted",f"{len(vals)} of {len(FIELDS)} fields captured using {method}.")
        return redirect(url_for("detail",ident=ident),code=303)

    @app.get("/")
    def index():
        rows=db().execute("SELECT id,filename,current,status,created FROM invoice ORDER BY id DESC").fetchall()
        records=[dict(row, data=json.loads(row["current"])) for row in rows]
        return render_template("index.html", rows=records,samples=SAMPLES,po_register=DEMO_PO,
                               approved=sum(r["status"]=="Approved" for r in records),
                               pending=sum(r["status"]=="Pending review" for r in records))

    @app.post("/upload")
    def upload():
        file=request.files.get("invoice")
        if not file or not file.filename:
            flash("Choose an invoice PDF, PNG or JPEG.", "error")
            return redirect(url_for("index"),code=303)
        with closing(file):
            raw=file.read()
        return ingest(raw, Path(file.filename.replace("\\","/")).name)

    @app.post("/sample/<name>")
    def sample(name):
        if name not in SAMPLES:
            abort(404)
        return ingest((ROOT/"samples"/name).read_bytes(),name)

    @app.get("/review/<int:ident>")
    def detail(ident):
        row=find(ident)
        vals=json.loads(row["current"])
        issues=workflow_checks(db(),row,vals)
        return render_template("review.html", row=row, vals=vals, issues=issues, fields=FIELDS,
                               evidence=json.loads(row["evidence"]), originals=json.loads(row["originals"]),
                               po=DEMO_PO.get(vals.get("po_number","").upper()),
                               events=db().execute("SELECT * FROM audit WHERE invoice_id=? ORDER BY id DESC",(ident,)).fetchall())

    @app.post("/review/<int:ident>")
    def review(ident):
        action=request.form.get("action")
        if action not in {"save","approve","reject"}:
            abort(400)
        raw={key:request.form.get(key,"").strip()[:140] for key in FIELDS}
        reason=request.form.get("reason","").strip()[:240]
        normed, _=checks(raw)
        vals={**raw,**normed}
        c=db()
        with c:
            c.execute("BEGIN IMMEDIATE")
            row=find(ident)
            if row["status"]!="Pending review":
                abort(409)
            if action=="reject":
                if not reason:
                    flash("Enter a reason before rejecting.", "error")
                else:
                    c.execute("UPDATE invoice SET status='Rejected' WHERE id=?",(ident,))
                    audit(c,ident,"Rejected",reason)
                    flash("Invoice rejected. Nothing was exported.", "ok")
            else:
                issues=workflow_checks(c,row,vals)
                c.execute("UPDATE invoice SET current=? WHERE id=?",(json.dumps(vals),ident))
                changed=[FIELDS[k][0] for k in FIELDS if json.loads(row["current"]).get(k,"")!=vals.get(k,"")]
                if changed:
                    audit(c,ident,"Fields edited",", ".join(changed))
                if action=="approve" and not issues:
                    c.execute("UPDATE invoice SET status='Approved' WHERE id=?",(ident,))
                    audit(c,ident,"Approved","Validation passed. Ready for simulated ERP staging.")
                    flash("Approved for simulated ERP staging.", "ok")
                elif action=="approve":
                    audit(c,ident,"Approval blocked",f"{len(issues)} exception(s) remain.")
                    flash("Changes saved, but approval is blocked. Resolve the exceptions below.", "error")
                else:
                    flash("Review changes saved.", "ok")
        return redirect(url_for("detail",ident=ident),code=303)

    @app.get("/export/<int:ident>.json")
    def export(ident):
        row=find(ident)
        if row["status"]!="Approved":
            abort(409)
        vals=json.loads(row["current"])
        payload={"mode":"simulation-only","schema_version":1,"currency":"INR","review_id":ident,
                 "supplier_invoice":vals,"goods_receipt":DEMO_PO[vals["po_number"]]["receipt"]}
        return send_file(io.BytesIO(json.dumps(payload,indent=2).encode()),mimetype="application/json",
                         as_attachment=True,download_name=f"staging-invoice-{ident}.json")

    @app.errorhandler(413)
    def too_big(_):
        return render_template("error.html", message="Upload is too large. The request limit is 10 MB."),413

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    def errors(exc):
        return render_template("error.html",message={403:"Reload the dashboard and try again.",404:"That review was not found.",409:"This action is not available for the current review status."}[exc.code]),exc.code
    return app

if __name__=="__main__":
    create_app().run(host="127.0.0.1",port=int(os.getenv("PORT","5000")),debug=False)
