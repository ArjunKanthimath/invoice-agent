"""SQLite store for runs + human review actions."""
import json
import sqlite3
from datetime import datetime

from .util import RUNTIME

DB = RUNTIME / "runs.sqlite"
COLS = ["id", "created_at", "filename", "file_sha", "source", "sender", "vendor_id", "vendor_name", "invoice_number", "invoice_date",
        "currency", "total", "total_inr", "po_number", "po_how", "decision", "final_status", "headline", "reason_codes",
        "duration_ms", "extraction_mode", "model", "payload", "review_action", "review_note", "reviewed_at"]


def conn():
    c = sqlite3.connect(DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute(f"CREATE TABLE IF NOT EXISTS runs ({', '.join(c_ + (' TEXT PRIMARY KEY' if c_ == 'id' else '') for c_ in COLS)})")
    return c


def save(result, file_sha, source):
    r = dict(result, file_sha=file_sha, source=source, final_status=result["decision"], payload=json.dumps(result["payload"], default=str),
             review_action=None, review_note=None, reviewed_at=None)
    with conn() as c:
        c.execute(f"INSERT OR REPLACE INTO runs ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})", [r.get(k) for k in COLS])
    return r["id"]


def _row(r):
    d = dict(r)
    d["payload"] = json.loads(d["payload"]) if d.get("payload") else {}
    return d


def get(run_id):
    with conn() as c:
        r = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    return _row(r) if r else None


def all_runs():
    with conn() as c:
        return [_row(r) for r in c.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()]


def latest_by_file():
    out = {}
    for r in all_runs():
        out.setdefault(r["filename"], r)
    return out


def review(run_id, action, note):
    """Human decision on a Needs Attention case. action: APPROVE | REJECT."""
    run = get(run_id)
    p = run["payload"]
    p["audit"].append({"t": datetime.now().strftime("%H:%M:%S"), "stage": "review",
                       "msg": f"Reviewer marked {action}: {note or '(no note)'}"})
    with conn() as c:
        c.execute("UPDATE runs SET final_status=?, review_action=?, review_note=?, reviewed_at=?, payload=? WHERE id=?",
                  (action, action, note, datetime.now().isoformat(timespec="seconds"), json.dumps(p, default=str), run_id))


def approved_as_history(exclude_id=None):
    """Approved runs feed back into duplicate & cumulative-billing checks, like a real AP ledger."""
    out = []
    for r in all_runs():
        if r["id"] == exclude_id or r["final_status"] != "APPROVE" or not r["vendor_id"]:
            continue
        p = r["payload"]
        lines = [{"sku": l["sku"], "qty": l["qty"], "unit_price": l.get("unit_price_excl"), "po": l.get("po")}
                 for l in p.get("lines", []) if l.get("sku")]
        credit = p.get("document_type") == "credit_note"
        pos = p.get("po_numbers") or [r["po_number"]]
        out.append(dict(source="app", ref=r["id"], vendor_id=r["vendor_id"], invoice_number=r["invoice_number"],
                        invoice_date=r["invoice_date"], po_number=pos[0] if pos else None,
                        total=-(r["total"] or 0) if credit else (r["total"] or 0), currency=r["currency"],
                        status="APPROVED", lines=lines, credit=credit))
    return out


def replace(run_id, result, action, note):
    """Reviewer re-processed a case (e.g. chose the PO): overwrite it with the new result plus the review."""
    old = get(run_id)
    p = result["payload"]
    p["audit"] = old["payload"]["audit"] + [{"t": datetime.now().strftime("%H:%M:%S"), "stage": "review",
                                              "msg": f"Reviewer re-ran the case: {note}"}] + p["audit"]
    final = action if result["decision"] == "APPROVE" or action == "REJECT" else result["decision"]
    with conn() as c:
        c.execute("""UPDATE runs SET po_number=?, po_how=?, decision=?, final_status=?, headline=?, reason_codes=?, payload=?,
                     review_action=?, review_note=?, reviewed_at=? WHERE id=?""",
                  (result["po_number"], result["po_how"], result["decision"], final, result["headline"], result["reason_codes"],
                   json.dumps(p, default=str), action if final == action else None, note if final == action else None,
                   datetime.now().isoformat(timespec="seconds") if final == action else None, run_id))
    return final


PRECEDENTS = RUNTIME / "precedents.json"


def precedents():
    return json.load(open(PRECEDENTS)) if PRECEDENTS.exists() else []


def add_precedent(vendor_id, vendor_name, sku, description, rate, case, note):
    ps = [p for p in precedents() if not (p["vendor_id"] == vendor_id and p["sku"] == sku)]
    ps.append(dict(vendor_id=vendor_id, vendor_name=vendor_name, sku=sku, description=description, rate=rate, case=case,
                   note=note, date=datetime.now().date().isoformat()))
    json.dump(ps, open(PRECEDENTS, "w"), indent=1)


def remove_precedent(vendor_id, sku):
    json.dump([p for p in precedents() if not (p["vendor_id"] == vendor_id and p["sku"] == sku)], open(PRECEDENTS, "w"), indent=1)


def supersede(old_id, new_id):
    """A re-run replaces the earlier case: keep its history in the new case's audit trail, then remove it."""
    old, new = get(old_id), get(new_id)
    if not old or not new:
        return
    p = new["payload"]
    entry = {"t": datetime.now().strftime("%H:%M:%S"), "stage": "re-run",
             "msg": f"Re-run of case {old_id} (was {old['final_status']}: {old['headline']}). Earlier case removed."}
    p["audit"] = [entry] + p["audit"]
    with conn() as c:
        c.execute("UPDATE runs SET payload=? WHERE id=?", (json.dumps(p, default=str), new_id))
        c.execute("DELETE FROM runs WHERE id=?", (old_id,))


def reset():
    with conn() as c:
        c.execute("DELETE FROM runs")
