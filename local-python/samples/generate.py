"""Generate fictional invoice fixtures and labeled evaluation cases."""
import json
from pathlib import Path
import pymupdf

HERE=Path(__file__).parent
CASES=[
    ("matched.pdf",["ACME OFFICE SUPPLY","TAX INVOICE"],["AX-184","Acme Office Supply","2026-12-02","36ABCDE1234F1Z5","PO-1042","10","10000.00","1800.00","11800.00"],0),
    ("scan.png",["DECCAN OFFICE SUPPLIES","SUPPLIER INVOICE"],["DS-220","Deccan Office Supplies","2026-12-03","36PQRSX5678L1Z2","PO-2098","25","12500.00","2250.00","14750.00"],1),
    ("receipt-gap.pdf",["RIVERLINE LOGISTICS","SUPPLIER INVOICE"],["RL-958","Riverline Logistics","2026-12-04","36RIVER9012A1Z7","PO-3071","24","2400.00","432.00","2832.00"],1),
    ("bad-total.pdf",["DECCAN OFFICE SUPPLIES","TAX INVOICE"],["DS-221","Deccan Office Supplies","2026-12-05","36PQRSX5678L1Z2","PO-2098","25","12500.00","2250.00","14500.00"],0),
    ("reused-number.pdf",["ACME OFFICE SUPPLY","REISSUED COPY"],["AX-184","Acme Office Supply","2026-12-02","36ABCDE1234F1Z5","PO-1042","10","10000.00","1800.00","11800.00"],1),
]
KEYS=["invoice_number","vendor","invoice_date","gstin","po_number","quantity","subtotal","tax","total"]
labels=[
 ["Invoice number","Vendor","Invoice date","GSTIN","PO number","Billed quantity","Subtotal","GST","Grand total"],
 ["Invoice ID","Supplier","Issued on","Supplier GSTIN","Purchase order","Qty","Taxable value","Tax amount","Amount due"],
]
expected={}
for name, (brand,title), values, style in CASES:
    d=pymupdf.open()
    p=d.new_page(width=595,height=842)
    p.draw_rect((32,32,563,131),fill=(.91,.96,.93),color=None)
    p.insert_text((54,73),brand,fontsize=21,fontname="hebo")
    p.insert_text((54,105),title,fontsize=12,fontname="hebo")
    for j,(label,value) in enumerate(zip(labels[style],values)):
        if style and j==2:
            v=value.split("-")
            value="/".join(v[::-1])
        if j>=6:
            value="INR "+format(float(value),",.2f")
        p.insert_text((57,178+j*37),f"{label}: {value}",fontsize=15,fontname="helv")
    p.draw_line((54,548),(541,548),color=(.5,.6,.54))
    p.insert_text((55,575),"SYNTHETIC DEMO DOCUMENT - NOT FOR PAYMENT",fontsize=10,fontname="hebo")
    raw=d.tobytes(garbage=4,deflate=True)
    if name.endswith(".png"):
        pix=p.get_pixmap(matrix=pymupdf.Matrix(2,2))
        (HERE/name).write_bytes(pix.tobytes("png"))
        scan=pymupdf.open()
        page=scan.new_page(width=595,height=842)
        page.insert_image(page.rect,stream=pix.tobytes("png"))
        (HERE/"scan-image-only.pdf").write_bytes(scan.tobytes(garbage=4,deflate=True))
        scan.close()
        expected["scan-image-only.pdf"]=dict(zip(KEYS,values))
    else:
        (HERE/name).write_bytes(raw)
    expected[name]=dict(zip(KEYS,values))
    d.close()
(HERE/"expected.json").write_text(json.dumps(expected,indent=2)+"\n",encoding="utf-8")
