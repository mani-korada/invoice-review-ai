"""Reproducible field exact-match on the bundled synthetic fixtures."""
import json
from pathlib import Path
from invoice import FIELDS, document, extract

folder=Path(__file__).resolve().parent/"samples"
labels=json.loads((folder/"expected.json").read_text(encoding="utf-8"))
total=correct=missing=0
for name, expected in labels.items():
    pages,method=document((folder/name).read_bytes())
    observed, _=extract(pages)
    mismatches=[k for k in FIELDS if observed.get(k)!=expected[k]]
    c=len(FIELDS)-len(mismatches)
    missing+=sum(k not in observed for k in FIELDS)
    total+=len(FIELDS)
    correct+=c
    print(f"{name:22} {method:8} {c}/{len(FIELDS)}" + (f"  differing: {', '.join(mismatches)}" if mismatches else ""))
print(f"Field exact match: {correct}/{total} ({correct/total:.1%}); missing: {missing}")
print("Synthetic fixture check, not an estimate of accuracy on real invoices.")
