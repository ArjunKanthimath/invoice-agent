"""Pages. Each page is a function registered in streamlit_app.py."""
import csv
import json
import time
import urllib.parse
from dataclasses import asdict
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from core import extract as X
from core import masterdata, store
from core.engine import Run
from core.util import INBOX, MASTER, RUNTIME, inr, money, nice_date, sha256
from ui.theme import (H, banner, case_header, color, esc, icon, kpi, line_table, mode, pill, status_of, table, timeline)

OVERRIDE = RUNTIME / "rules_override.json"
SHORT = {
    "CUMULATIVE_QTY_EXCEEDS_PO": "Billed more than ordered", "QTY_EXCEEDS_RECEIVED": "Billed more than received",
    "PRICE_VARIANCE_ABOVE_TOLERANCE": "Price above PO rate", "DUPLICATE_INVOICE": "Duplicate invoice",
    "SUSPECTED_DUPLICATE": "Possible duplicate", "BANK_DETAILS_MISMATCH": "Bank details changed",
    "PO_AMBIGUOUS_MULTIPLE_CANDIDATES": "Unclear which PO", "PO_NOT_FOUND": "No matching PO", "VENDOR_BLOCKED": "Vendor blocked",
    "VENDOR_NOT_IN_MASTER": "Unknown vendor", "MISSING_MANDATORY_FIELD": "Missing invoice details",
    "LOW_EXTRACTION_CONFIDENCE": "Hard to read", "ABOVE_AUTO_APPROVAL_LIMIT": "Above approval limit",
    "GSTIN_MISMATCH": "GSTIN mismatch", "WRONG_TAX_TYPE": "Wrong GST type", "TAX_AMOUNT_MISMATCH": "GST amount wrong",
    "EXTRACTION_INCONSISTENT": "Amounts don't add up", "LINE_NOT_ON_PO": "Item not on PO", "EXTRACTION_FAILED": "Could not read",
    "PO_VENDOR_MISMATCH": "PO of another vendor", "CURRENCY_MISMATCH": "Currency mismatch", "VENDOR_INACTIVE": "Vendor inactive",
    "GSTIN_INVALID": "Invalid GSTIN", "LUMP_SUM_MATCHED_BY_AMOUNT": "Lump sum matched by amount",
    "HIDDEN_INSTRUCTION_TEXT": "Hidden AI instructions", "EXTRACTION_NOT_ON_DOCUMENT": "AI values not on document",
    "NOT_AN_INVOICE": "Not an invoice", "MULTIPLE_INVOICES_IN_ONE_PDF": "Several invoices in one file",
    "BILL_TO_MISMATCH": "Addressed to another company", "INVOICE_DATE_BEFORE_PO": "Invoice before PO",
    "INVOICE_DATE_IN_FUTURE": "Future-dated", "INVOICE_TOO_OLD": "Invoice too old", "ORIGINAL_INVOICE_NOT_FOUND": "Credited invoice not found",
    "CREDIT_EXCEEDS_ORIGINAL": "Credit exceeds original",
}


def short(code):
    return next((v for k, v in SHORT.items() if code.startswith(k)), code)


# ============================================================================ shared state
def secret_key():
    try:
        return st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        return ""


def settings():
    s = st.session_state
    key = s.get("api_key") or ""
    if not key:
        key = secret_key()
    try:
        models = st.secrets.get("GEMINI_MODELS", "")
    except Exception:
        models = ""
    models = [m.strip() for m in models.split(",") if m.strip()] or X.DEFAULT_MODELS
    mode = s.get("mode") or ("gemini" if key else "answer_key")
    return dict(api_key=key, provider=mode, models=models, pace=s.get("pace", 0.5))


def rules_override():
    return json.load(open(OVERRIDE)) if OVERRIDE.exists() else {}


def get_md(exclude_id=None):
    md = masterdata.load(store.approved_as_history(exclude_id))
    o = rules_override()
    if "unit_price_tolerance_pct" in o:
        md.rules["matching"]["unit_price_tolerance_pct"] = o["unit_price_tolerance_pct"]
    if "auto_approve_max_inr" in o:
        md.rules["approval_limits"]["auto_approve_max_inr"] = o["auto_approve_max_inr"]
    if "min_field_confidence" in o:
        md.rules["extraction_confidence"]["min_field_confidence"] = o["min_field_confidence"]
    return md


def inbox_rows():
    return list(csv.DictReader(open(INBOX / "inbox.csv")))


def file_bytes(run_or_name, source=None, sha=None):
    if isinstance(run_or_name, dict):
        source, sha, name = run_or_name.get("source"), run_or_name.get("file_sha"), run_or_name["filename"]
    else:
        name = run_or_name
    if source == "upload":
        p = RUNTIME / "files" / f"{sha}.pdf"
    else:
        p = INBOX / name
    return p.read_bytes() if p.exists() else None


@st.cache_data(show_spinner=False)
def preview_images(sha, data):
    return X.render_pages(data, scale=1.5)


def open_case(run_id):
    st.session_state.case_id = run_id
    st.switch_page(st.session_state.pages["case"])


def start_run(name, data, email, source, replaces=None):
    st.session_state.pending = dict(name=name, data=data, email=email, source=source, replaces=replaces)
    st.switch_page(st.session_state.pages["case"])


def process(name, data, email, source, on_stage=None, replaces=None):
    cfg = settings()
    # when re-running, the earlier case must not count as history (it would look like a duplicate of itself)
    run = Run(get_md(exclude_id=replaces), data, name, email, provider=cfg["provider"], api_key=cfg["api_key"], models=cfg["models"],
              precedents=store.precedents())
    for stg in run.run():
        if on_stage:
            on_stage(run, stg)
    res = run.result()
    h = sha256(data)
    if source == "upload":
        (RUNTIME / "files" / f"{h}.pdf").write_bytes(data)
    new_id = store.save(res, h, source)
    if replaces:
        store.supersede(replaces, new_id)
    return new_id


# ============================================================================ INBOX
def page_inbox():
    st.title("Inbox")
    st.markdown('<p class="lede">Invoices emailed to ap@northpeakretail.in. The agent reads each one, checks it against our vendors, '
                'purchase orders and goods receipts, then approves it, sends it to Needs Attention, or rejects it.</p>', unsafe_allow_html=True)
    rows = sorted(inbox_rows(), key=lambda r: r["received_at"], reverse=True)
    latest = store.latest_by_file()
    new = [r for r in rows if r["attachment"] not in latest]

    c1, c2, c3 = st.columns([1.3, 1.3, 3])
    with c1:
        if not new:
            st.button("All invoices processed", disabled=True, width="stretch", icon=":material/done_all:")
        elif st.button(f"Process {len(new)} new invoice{'s' if len(new) != 1 else ''}", type="primary", width="stretch"):
            batch(new)
    with c2:
        with st.popover("Upload an invoice", width="stretch"):
            up = st.file_uploader("PDF invoice", type=["pdf"], label_visibility="collapsed")
            if up is not None and st.button("Process this invoice", type="primary"):
                start_run(up.name, up.getvalue(), {}, "upload")
    with c3:
        cfg = settings()
        mode = "Gemini reads each PDF" if cfg["provider"] == "gemini" else "Offline test mode: invoices are read from the answer key"
        st.markdown(f'<div class="faint" style="padding-top:.5rem;text-align:right">{esc(mode)}</div>', unsafe_allow_html=True)

    st.write("")
    with st.container(key="glass_inbox"):
        h = st.columns([1.25, 4, 1.6, 1.4, 0.9])
        for col, lab in zip(h, ["Received", "Email", "Status", "Amount", ""]):
            col.markdown(f'<span class="colhead">{lab}</span>', unsafe_allow_html=True)
        for r in rows:
            run = latest.get(r["attachment"])
            status, override = status_of(run)
            c = st.columns([1.25, 4, 1.6, 1.4, 0.9], vertical_alignment="center")
            dt = datetime.fromisoformat(r["received_at"])
            c[0].markdown(f'<span class="when">{dt.strftime("%-d %b · %H:%M")}</span>', unsafe_allow_html=True)
            c[1].markdown(H(f'<div class="isub">{esc(r["subject"])}</div><div class="ifrom">{esc(r["from_email"])}<span>·</span>{icon("paperclip", 13)}'
                            f'<span class="mono">{esc(r["attachment"])}</span></div>'),
                          unsafe_allow_html=True)
            c[2].markdown(pill(status, override), unsafe_allow_html=True)
            c[3].markdown(f'<span class="amt">{esc(money(run["total"], run["currency"])) if run else ""}</span>', unsafe_allow_html=True)
            if run:
                if c[4].button("Open", key="o" + r["attachment"], width="stretch"):
                    open_case(run["id"])
            else:
                if c[4].button("Process", key="p" + r["attachment"], width="stretch"):
                    start_run(r["attachment"], (INBOX / r["attachment"]).read_bytes(), r, "inbox")


def batch(rows):
    bar = st.progress(0.0, text="Starting…")
    for i, r in enumerate(rows):
        bar.progress(i / len(rows), text=f"Processing {r['attachment']} ({i + 1} of {len(rows)})")
        try:
            data = (INBOX / r["attachment"]).read_bytes()
            fresh = settings()["provider"] == "gemini" and not X.cached(sha256(data), "gemini")
            process(r["attachment"], data, r, "inbox")
            if fresh and i < len(rows) - 1:
                time.sleep(4)   # pause only between real AI calls (free-tier rate limit)
        except Exception as e:
            st.error(f"{r['attachment']}: {e}")
    bar.progress(1.0, text="Done")
    time.sleep(0.4)
    st.rerun()


# ============================================================================ CASE
def page_case():
    if st.session_state.get("pending"):
        return live_run(st.session_state.pop("pending"))
    runs = store.all_runs()
    if not runs:
        st.title("Cases")
        st.markdown('<div class="card empty"><b>No cases yet</b>Process an invoice from the Inbox and its case will open here, '
                    'showing each step the agent took and why.</div>', unsafe_allow_html=True)
        if st.button("Go to Inbox", type="primary"):
            st.switch_page(st.session_state.pages["inbox"])
        return
    ids = [r["id"] for r in runs]
    cur = st.session_state.get("case_id") if st.session_state.get("case_id") in ids else ids[0]
    labels = {r["id"]: f'{r["vendor_name"] or r["filename"]}, {r["invoice_number"] or "no number"} ({status_of(r)[1] or {"APPROVE": "Approved", "HOLD": "Needs Attention", "REJECT": "Rejected"}[status_of(r)[0]]})' for r in runs}
    top = st.columns([3, 1])
    with top[0]:
        sel = st.selectbox("Case", ids, index=ids.index(cur), format_func=lambda i: labels[i], label_visibility="collapsed")
    st.session_state.case_id = sel
    run = store.get(sel)
    with top[1]:
        if st.button("Run this invoice again", width="stretch", help="Processes the same file again with today's records and rules. The result replaces this case."):
            data = file_bytes(run)
            start_run(run["filename"], data, run["payload"].get("email") or {}, run["source"], replaces=run["id"])
    case_detail(run)


def live_run(p):
    cfg = settings()
    head = st.empty()
    head.markdown(case_header({"filename": p["name"]}, live=True), unsafe_allow_html=True)
    left, right = st.columns([1.12, 1], gap="large")
    with left:
        st.markdown(f'<div class="section-title">{icon("sparkle", 17)}How the agent is deciding</div>', unsafe_allow_html=True)
        tl = st.empty()
    with right:
        st.markdown(f'<div class="section-title">{icon("file", 17)}Invoice</div>', unsafe_allow_html=True)
        for img in preview_images(sha256(p["data"]), p["data"]):
            st.image(img, width="stretch")

    def on_stage(run, stg):
        if stg.key == "extract" and stg.status not in ("running",) and run.ex:
            head.markdown(case_header({"filename": p["name"], "vendor_name": run.ex.get("vendor_name"),
                                       "invoice_number": run.ex.get("invoice_number"), "invoice_date": run.ex.get("invoice_date")}, live=True),
                          unsafe_allow_html=True)
        tl.markdown(timeline([asdict(s) for s in run.stages], show_details=False), unsafe_allow_html=True)
        if stg.status == "running":
            time.sleep(cfg["pace"] * 0.5)
        elif stg.status != "skip":
            time.sleep(cfg["pace"])
        else:
            time.sleep(cfg["pace"] * 0.25)

    run_id = process(p["name"], p["data"], p["email"], p["source"], on_stage, replaces=p.get("replaces"))
    st.session_state.case_id = run_id
    time.sleep(0.3)
    st.rerun()


def case_detail(run):
    p = run["payload"]
    st.markdown(case_header(run), unsafe_allow_html=True)
    st.markdown(banner(run), unsafe_allow_html=True)
    status, _ = status_of(run)

    if run["decision"] == "HOLD" and not run.get("review_action"):
        review_panel(run)

    left, right = st.columns([1.12, 1], gap="large")
    with left:
        st.markdown(f'<div class="section-title">{icon("sparkle", 17)}How the agent decided</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="card">{timeline(p["stages"])}</div>', unsafe_allow_html=True)
    with right:
        st.markdown(f'<div class="section-title">{icon("file", 17)}Invoice</div>', unsafe_allow_html=True)
        data = file_bytes(run)
        if data:
            for img in preview_images(run["file_sha"], data):
                st.image(img, width="stretch")
            st.download_button("Download PDF", data, file_name=run["filename"], mime="application/pdf")
        em = p.get("email") or {}
        if em:
            st.markdown(H(f'''<div class="card tight" style="margin-top:.6rem;font-size:.85rem"><div class="faint">Email</div>
              <div><b>{esc(em.get("subject"))}</b></div><div class="muted">From {esc(em.get("from_email"))}, received {esc(em.get("received_at", "")[:16].replace("T", " "))}</div></div>'''),
                        unsafe_allow_html=True)

    t1, t2, t3, t4 = st.tabs(["Line match", "What the AI read", "Email to vendor", "Audit trail"])
    with t1:
        if p.get("lines"):
            st.markdown(f'<div class="muted" style="font-size:.86rem;margin:.4rem 0 .6rem 0">Each invoice line compared with {esc(run["po_number"])}'
                        f'{" and its goods receipts" if any(l.get("received") is not None for l in p["lines"]) else ""}. '
                        f'Rates are compared excluding tax.</div>', unsafe_allow_html=True)
        if p.get("candidates"):
            st.markdown(H("<table class='t'><tr><th>Candidate PO</th><th>Site</th><th>Requester</th><th class=r>Lines matching</th></tr>" +
                          "".join(f"<tr><td>{esc(c['po'])}</td><td>{esc(c['site'])}</td><td>{esc(c['requester'])}</td><td class=r>{c['score']:.0%}</td></tr>"
                                  for c in p["candidates"]) + "</table>"), unsafe_allow_html=True)
            st.write("")
        st.markdown(line_table(p.get("lines"), run["currency"]), unsafe_allow_html=True)
    with t2:
        ex = p.get("extraction") or {}
        meta = p.get("extraction_meta") or {}
        if not ex:
            st.markdown('<div class="card empty"><b>Nothing was read</b>The invoice could not be read; see the decision above.</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="muted" style="font-size:.86rem;margin:.4rem 0 .6rem 0">Read by <b>{esc(meta.get("model"))}</b>'
                        f'{", from cache" if meta.get("cached") else ""}. The AI only reads the invoice; every check and the decision are rules in code.</div>',
                        unsafe_allow_html=True)
            conf = ex.get("confidence") or {}
            fields = [("Vendor", ex.get("vendor_name"), conf.get("vendor_name")), ("GSTIN", ex.get("vendor_gstin"), None),
                      ("Invoice number", ex.get("invoice_number"), conf.get("invoice_number")),
                      ("Invoice date", nice_date(ex.get("invoice_date")), conf.get("invoice_date")),
                      ("Due date", nice_date(ex.get("due_date")), None), ("PO reference", ex.get("po_reference"), conf.get("po_reference")),
                      ("Currency", ex.get("currency"), None), ("Rates include tax", "Yes" if ex.get("prices_include_tax") else "No", None),
                      ("Taxable value", money(ex.get("taxable_total"), ex.get("currency") or "INR"), None),
                      ("Tax", ", ".join(f"{t['label']}: {money(t['amount'], ex.get('currency') or 'INR')}" for t in ex.get("tax_lines") or []) or "None", None),
                      ("Total", money(ex.get("total_amount"), ex.get("currency") or "INR"), conf.get("total_amount")),
                      ("Pay to", f"{ex.get('remit_bank_name') or ''} {ex.get('remit_account_number') or ''} {ex.get('remit_ifsc_or_swift') or ''}".strip() or "Not printed", conf.get("bank_details")),
                      ("Document quality", (ex.get("document_quality") or "").replace("_", " "), None)]
            thr = get_md().rules["extraction_confidence"]["min_field_confidence"]
            rows = "".join(
                f"<tr class='{'hold' if c is not None and c < thr else ''}'><td class='muted' style='width:28%'>{esc(k)}</td><td>{esc(v) if v not in (None, '') else '<span class=faint>blank</span>'}</td>"
                f"<td class=r>{'' if c is None else f'{c:.0%}'}</td></tr>" for k, v, c in fields)
            st.markdown(H(f"<table class='t'><tr><th>Field</th><th>Value read</th><th class=r>Confidence</th></tr>{rows}</table>"), unsafe_allow_html=True)
            st.write("")
            if ex.get("line_items"):
                li = pd.DataFrame(ex["line_items"]).reindex(columns=["description", "quantity", "unit_price", "amount", "gst_rate_pct", "bundled"])
                li["bundled"] = li["bundled"].map({True: "Yes", False: ""}).fillna("")
                li.columns = ["Description", "Qty", "Rate as printed", "Amount", "GST %", "From annexure"]
                st.markdown(table(li), unsafe_allow_html=True)
            if ex.get("notes_on_invoice"):
                st.markdown("**Notes printed on the invoice**")
                for n in ex["notes_on_invoice"]:
                    st.markdown(f"> {n}")
            with st.expander("Raw JSON"):
                st.markdown(f'<pre class="code">{esc(json.dumps(ex, indent=2, ensure_ascii=False))}</pre>', unsafe_allow_html=True)
    with t3:
        em = p.get("vendor_email")
        if not em:
            st.markdown('<div class="muted" style="margin-top:.5rem">No email needed: nothing here requires the vendor to act.'
                        + (' Bank changes are verified by phone on the number in our records, never by replying to the email.'
                           if "BANK_DETAILS_MISMATCH" in run["reason_codes"] else "") + '</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div style="font-size:.88rem;margin:.5rem 0"><span class="faint">To</span> {esc(em["to"])}<br>'
                        f'<span class="faint">Subject</span> {esc(em["subject"])}</div><div class="email">{esc(em["body"])}</div>', unsafe_allow_html=True)
            st.write("")
            st.link_button("Open in email app", "mailto:" + em["to"] + "?" + urllib.parse.urlencode({"subject": em["subject"], "body": em["body"]}, quote_via=urllib.parse.quote))
    with t4:
        meta = p.get("extraction_meta") or {}
        st.markdown(f'<div class="muted" style="font-size:.86rem;margin:.4rem 0 .6rem 0">Case {esc(run["id"])}, processed {esc(run["created_at"].replace("T", " "))} '
                    f'in {run["duration_ms"] / 1000:.1f}s. Reader: {esc(meta.get("model"))}.</div>', unsafe_allow_html=True)
        at = pd.DataFrame(p["audit"]).rename(columns={"t": "Time", "stage": "Step", "msg": "Entry"})
        st.markdown(table(at, max_height=520), unsafe_allow_html=True)


def review_panel(run):
    p = run["payload"]
    codes = run["reason_codes"].split("|")
    with st.container(key="glass_review_" + run["id"]):
        st.markdown(f'<div class="section-title">{icon("user", 17)}Your decision</div>', unsafe_allow_html=True)
        appr = p.get("approvable_excl_tax")
        hint = ""
        if any(c in ("CUMULATIVE_QTY_EXCEEDS_PO", "QTY_EXCEEDS_RECEIVED") for c in codes) and appr:
            hint = f" The agent's suggestion: approve {money(appr, run['currency'])} before tax and ask the vendor for a credit note."
        st.markdown(f'<div class="muted" style="font-size:.88rem;margin-bottom:.5rem">The agent stopped here because a person should decide.{esc(hint)}</div>',
                    unsafe_allow_html=True)
        chosen = None
        if p.get("candidates") and "PO_AMBIGUOUS_MULTIPLE_CANDIDATES" in codes:
            opts = [c["po"] for c in p["candidates"] if c["score"] >= 0.95]
            chosen = st.radio("Which PO is this invoice for?", opts, horizontal=True, key="po" + run["id"],
                              format_func=lambda o: next(f"{c['po']} ({c['site']}, {c['requester']})" for c in p["candidates"] if c["po"] == o))
        remember = False
        price_lines = [l for l in p.get("lines", []) if l.get("sku") and "vs PO" in l.get("note", "") and l["status"] == "hold"]
        if "PRICE_VARIANCE_ABOVE_TOLERANCE" in codes and price_lines and "HIDDEN_INSTRUCTION_TEXT" not in codes:
            remember = st.checkbox(f"Accept the new rate for future invoices from {run['vendor_name']}", key="rem" + run["id"],
                                   help="Records a precedent: later invoices at this rate are approved with a note instead of being held.")
        note = st.text_input("Note for the audit trail", placeholder="e.g. Called vendor on registered number, change confirmed", key="note" + run["id"])
        b1, b2, _ = st.columns([1.3, 1, 2.7])
        if b1.button("Approve with this PO" if chosen else "Approve", type="primary", key="ap" + run["id"], width="stretch"):
            if chosen:
                rerun_with_po(run, chosen, note)
            else:
                store.review(run["id"], "APPROVE", note)
                if remember:
                    for l in price_lines:
                        store.add_precedent(run["vendor_id"], run["vendor_name"], l["sku"], l["description"], l["unit_price_excl"], run["id"], note)
                st.toast("Approved." + (" New rate recorded for future invoices." if remember else ""))
            st.rerun()
        if b2.button("Reject", key="rj" + run["id"], width="stretch"):
            store.review(run["id"], "REJECT", note)
            st.toast("Rejected.")
            st.rerun()


def rerun_with_po(run, po, note):
    """Reviewer picked the PO: re-run every check against it (AI reading comes from the cache) and keep the result on this case."""
    cfg = settings()
    data = file_bytes(run)
    r = Run(get_md(exclude_id=run["id"]), data, run["filename"], run["payload"].get("email") or {}, provider=run["extraction_mode"] or cfg["provider"],
            api_key=cfg["api_key"], models=cfg["models"], precedents=store.precedents(), forced_po=po)
    for _ in r.run():
        pass
    final = store.replace(run["id"], r.result(), "APPROVE", f"PO {po} chosen. {note}".strip())
    if final == "APPROVE":
        st.toast(f"Approved against {po}.")
    else:
        st.toast(f"Re-checked against {po}: still needs attention ({r.result()['headline']}).")


# ============================================================================ NEEDS ATTENTION
def page_attention():
    st.title("Needs Attention")
    st.markdown('<p class="lede">Invoices the agent would not decide on its own. Each one comes with the reason, the evidence and a suggested next step.</p>',
                unsafe_allow_html=True)
    runs = store.all_runs()
    open_ = [r for r in runs if r["decision"] == "HOLD" and not r.get("review_action")]
    done = [r for r in runs if r.get("review_action")]
    if not open_:
        st.markdown('<div class="card empty"><b>Nothing waiting</b>Every processed invoice has been decided. New exceptions will appear here.</div>',
                    unsafe_allow_html=True)
    owners = sorted({r["payload"].get("assignee") or "AP team" for r in open_})
    if len(owners) > 1:
        pick = st.pills("Assigned to", ["Everyone"] + owners, default="Everyone", key="owner_filter")
        if pick and pick != "Everyone":
            open_ = [r for r in open_ if (r["payload"].get("assignee") or "AP team") == pick]
    for r in open_:
        p = r["payload"]
        blockers = [x for x in p["reasons"] if x["severity"] in ("hold", "reject")]
        with st.container(key="glass_att_" + r["id"]):
            c = st.columns([4, 1.4, 1], vertical_alignment="center")
            tags = " ".join(f'<span class="tag hold">{esc(short(b["code"]))}</span>' for b in blockers)
            c[0].markdown(H(f'''<div style="font-weight:600;font-size:1rem">{esc(r["vendor_name"])} <span class="faint" style="font-weight:400">
              {esc(r["invoice_number"] or "no number")}</span></div><div style="margin:.25rem 0">{tags}</div>
              <div class="muted" style="font-size:.87rem"><b class="ink">{esc(r["headline"])}.</b> {esc(blockers[0]["action"] if blockers else "")}</div>
              <div class="kv" style="margin-top:.45rem">{icon("route", 14)}Assigned to <b class="ink" style="font-weight:600">{esc(p.get("assignee") or "AP team")}</b></div>'''),
                          unsafe_allow_html=True)
            c[1].markdown(f'<div class="amt" style="text-align:right">{esc(money(r["total"], r["currency"]))}</div>'
                          f'<div class="faint mono" style="text-align:right;font-size:.74rem;margin-top:.15rem">{esc(r["po_number"] or "no PO")}</div>', unsafe_allow_html=True)
            if c[2].button("Review", key="rv" + r["id"], type="primary", width="stretch"):
                open_case(r["id"])
    if done:
        st.markdown('<h2 style="margin-top:1.6rem">Resolved by a reviewer</h2>', unsafe_allow_html=True)
        for r in done:
            c = st.columns([4, 1.4, 1], vertical_alignment="center")
            stt, lab = status_of(r)
            c[0].markdown(f'{pill(stt, lab)} &nbsp; <b>{esc(r["vendor_name"])}</b> <span class="faint">{esc(r["invoice_number"] or "")}</span>'
                          f'<div class="muted" style="font-size:.84rem;margin-top:.2rem">“{esc(r.get("review_note") or "no note")}”</div>', unsafe_allow_html=True)
            c[1].markdown(f'<div class="amt" style="text-align:right">{esc(money(r["total"], r["currency"]))}</div>', unsafe_allow_html=True)
            if c[2].button("Open", key="od" + r["id"], width="stretch"):
                open_case(r["id"])


# ============================================================================ DASHBOARD
def page_dashboard():
    st.title("Dashboard")
    st.markdown('<p class="lede">Every invoice the agent has processed, what it decided, and why invoices were stopped.</p>', unsafe_allow_html=True)
    runs = store.all_runs()
    if not runs:
        st.markdown('<div class="card empty"><b>No data yet</b>Process invoices from the Inbox to see results here.</div>', unsafe_allow_html=True)
        return
    df = pd.DataFrame([{**{k: r[k] for k in ("id", "created_at", "vendor_name", "invoice_number", "currency", "total", "total_inr",
                                                "po_number", "decision", "headline", "duration_ms", "reason_codes")},
                        "status": status_of(r)[0], "reviewed": bool(r.get("review_action"))} for r in runs])
    n = len(df)
    auto = (df.decision == "APPROVE").sum()
    attn_open = ((df.decision == "HOLD") & ~df.reviewed).sum()
    rej = (df.status == "REJECT").sum()
    val = df[df.status == "APPROVE"].total_inr.fillna(0).sum()
    med = df.duration_ms.median() / 1000
    k = st.columns(5)
    k[0].markdown(kpi(f"{n}", "Invoices processed", f"{df.vendor_name.nunique()} vendors", ic="inbox"), unsafe_allow_html=True)
    k[1].markdown(kpi(f"{auto / n:.0%}", "Touchless approvals", f"{auto} of {n} with no human touch", ic="zap", accent=True, meter=auto / n), unsafe_allow_html=True)
    k[2].markdown(kpi(f"{attn_open}", "Needs Attention", f"{((df.decision == 'HOLD') & df.reviewed).sum()} already reviewed", ic="flag"), unsafe_allow_html=True)
    k[3].markdown(kpi(f"{rej}", "Rejected", "incl. reviewer rejections", ic="ban"), unsafe_allow_html=True)
    k[4].markdown(kpi(inr(val, 0), "Approved for payment", (f"median {med:.1f}s / invoice" if med >= 0.1 else "median <0.1s / invoice"), ic="wallet"), unsafe_allow_html=True)
    st.write("")

    c1, c2 = st.columns([1, 1.1], gap="large")
    with c1:
        st.markdown(f'<div class="section-title">{icon("flag", 17)}Why invoices were stopped</div>', unsafe_allow_html=True)
        counts = {}
        for r in runs:
            for x in r["payload"]["reasons"]:
                if x["severity"] in ("hold", "reject"):
                    counts[short(x["code"])] = counts.get(short(x["code"]), 0) + 1
        if counts:
            cd = pd.DataFrame(sorted(counts.items(), key=lambda kv: -kv[1]), columns=["Reason", "Invoices"])
            base = alt.Chart(cd).encode(y=alt.Y("Reason:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220, labelFontSize=12, ticks=False, domain=False)),
                                        x=alt.X("Invoices:Q", title=None, axis=None, scale=alt.Scale(domain=[0, max(5, int(cd.Invoices.max()) + 1)])))
            bars = base.mark_bar(color=color("chart-bar"), cornerRadiusEnd=8, height=14, opacity=.9).encode(tooltip=["Reason", "Invoices"])
            text = base.mark_text(align="left", dx=7, color=color("ink-2"), fontSize=12, font="Geist Mono").encode(text="Invoices:Q")
            chart = ((bars + text).properties(height=max(120, 30 * len(cd)), background="transparent").configure_view(stroke=None)
                     .configure(font="Outfit, Helvetica, Arial, sans-serif").configure_axis(labelColor=color("ink-2"), labelFontSize=12.5, labelPadding=10))
            with st.container(key="glass_chart"):
                st.altair_chart(chart, width="stretch", theme=None)
        else:
            st.markdown('<div class="muted">Nothing stopped yet.</div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="section-title">{icon("user", 17)}Outcome by vendor</div>', unsafe_allow_html=True)
        lab = {"APPROVE": "Approved", "HOLD": "Attention", "REJECT": "Rejected"}
        pv = df.assign(Outcome=df.status.map(lab), vendor_name=df.vendor_name.fillna("(not read)")).pivot_table(index="vendor_name", columns="Outcome", values="id", aggfunc="count", fill_value=0)
        pv = pv.reindex(columns=[c for c in ["Approved", "Attention", "Rejected"] if c in pv.columns])
        st.markdown(table(pv.reset_index().rename(columns={"vendor_name": "Vendor"})), unsafe_allow_html=True)

    st.markdown(f'<div class="section-title" style="margin-top:1.4rem">{icon("file", 17)}All cases</div>', unsafe_allow_html=True)
    with st.container(key="glass_cases"):
        h = st.columns([3.0, 1.75, 1.45, 3.4, 1.1])
        for col, lab in zip(h, ["Vendor and invoice", "Status", "Amount", "Reason", ""]):
            col.markdown(f'<span class="colhead">{lab}</span>', unsafe_allow_html=True)
        for r in runs:
            stt, lab = status_of(r)
            c = st.columns([3.0, 1.75, 1.45, 3.4, 1.1], vertical_alignment="center")
            name = r["vendor_name"] or f'({r["filename"]})'
            c[0].markdown(H(f'<div class="isub">{esc(name)}</div><div class="ifrom mono">{esc(r["invoice_number"] or "no number")} · '
                            f'{esc(r["po_number"] or "no PO")}</div>'), unsafe_allow_html=True)
            c[1].markdown(pill(stt, lab), unsafe_allow_html=True)
            credit = (r["payload"] or {}).get("document_type") == "credit_note"
            c[2].markdown(f'<span class="amt">{"−" if credit else ""}{esc(money(r["total"], r["currency"]))}</span>', unsafe_allow_html=True)
            c[3].markdown(f'<span class="muted" style="font-size:.86rem">{esc(r["headline"])}</span>', unsafe_allow_html=True)
            if c[4].button("Open", key="dc" + r["id"], width="stretch"):
                open_case(r["id"])


# ============================================================================ OPERATING PROCEDURE
def page_procedure():
    md = get_md()
    R = md.rules
    st.title("Operating Procedure")
    st.markdown('<p class="lede">The rules the agent follows, in the order it applies them. AI is used only to read the invoice; '
                'every check below is deterministic, so the same invoice always gets the same decision.</p>', unsafe_allow_html=True)
    with st.container(key="glass_thresholds"):
        st.markdown('<div class="section-title">Adjust thresholds</div><div class="muted" style="font-size:.86rem;margin-bottom:.6rem">'
                    'Changes apply to new runs. Use “Run this invoice again” on a case to see the effect.</div>', unsafe_allow_html=True)
        c = st.columns(3)
        tol = c[0].number_input("Price tolerance (±%)", 0.0, 20.0, float(R["matching"]["unit_price_tolerance_pct"]), 0.5)
        lim = c[1].number_input("Auto-approve limit (₹)", 0, 100_000_000, int(R["approval_limits"]["auto_approve_max_inr"]), 100_000)
        conf = c[2].number_input("Minimum reading confidence", 0.0, 1.0, float(R["extraction_confidence"]["min_field_confidence"]), 0.05)
        b = st.columns([1, 1, 4])
        if b[0].button("Save thresholds", type="primary", width="stretch"):
            json.dump({"unit_price_tolerance_pct": tol, "auto_approve_max_inr": lim, "min_field_confidence": conf}, open(OVERRIDE, "w"))
            st.toast("Saved. New runs use these thresholds.")
            st.rerun()
        if b[1].button("Restore defaults", width="stretch"):
            OVERRIDE.unlink(missing_ok=True)
            st.rerun()

    steps = [
        ("Read the invoice", "Gemini reads the PDF (digital or scanned) into structured fields with a confidence score per field.",
         ["Statements, quotes and reminders are recognised and rejected as not invoices. A file holding several invoices is sent back to be split.",
          "Text aimed at an AI, or hidden from view (white or microscopic), is never followed. It is flagged and the invoice held for fraud review.",
          "On digital PDFs, every amount the AI reports must be printed on the document (grounding check).",
          f"Required fields: {', '.join(f.replace('_', ' ') for f in R['mandatory_fields'])}.",
          f"Any field read with less than {R['extraction_confidence']['min_field_confidence']:.0%} confidence goes to a person.",
          "Future-dated or very old invoices are held. Line amounts, tax and total must add up. The agent never invents a missing value."], "REJECT"),
        ("Verify the vendor", "Match by GSTIN, then by name and known aliases.",
         ["Not in the vendor master: reject and route to vendor onboarding.", "Blocked vendor: reject. Inactive vendor: hold.",
          "GSTIN must pass its checksum and match our records.",
          "Bank account must match the vendor master. A different account is held for a call-back; bank details are never updated from an invoice.",
          "Email from a domain that isn't the vendor's is flagged as a risk signal."], "REJECT"),
        ("Check for duplicates", "Compare with every invoice already approved or paid.",
         ["Same vendor and same invoice number after removing spaces, slashes and dashes: reject.",
          "Same vendor, total within 0.5% and dated within 10 days: hold as a possible duplicate."], "REJECT"),
        ("Find the purchase order", "Read the PO number however it is written (PO/2026/0103, 2026/0112, PO20260105). One invoice may cover several POs.",
         ["No PO on the invoice: look for the vendor's open POs whose items, quantities and prices match.",
          "Exactly one match: use it and note that it was inferred. More than one: hold, and the reviewer picks the PO. None: hold.",
          "An invoice dated before its PO was raised is held: work started without approval.",
          "Credit notes are matched to the invoice they credit, and may not credit more than was billed."], "HOLD"),
        ("Match to the PO and goods receipt", "Goods: 3-way match (PO, goods receipt, invoice). Services: 2-way match.",
         [f"Unit price within ±{R['matching']['unit_price_tolerance_pct']:g}% of the PO rate; above that, hold.",
          "Quantity already billed plus this invoice must not exceed the PO quantity, or what was received.",
          "Rates printed including GST are converted before comparing; lump-sum lines are checked against their annexure."], "HOLD"),
        ("Check GST", "Same state: CGST + SGST. Different state: IGST. Foreign vendor: no GST, reverse charge flagged for the tax team.",
         ["The invoice must be addressed to our GSTIN, or GST credit is lost.", "GST is recomputed at the PO's rates and must match the invoice."], "HOLD"),
        ("Apply approval policy", "Limits set by finance.",
         [f"Invoices above {inr(R['approval_limits']['auto_approve_max_inr'], 0)} need Finance Controller sign-off even when every check passes "
          f"(USD converted at {R['approval_limits']['usd_conversion_rate_for_limits']:g}).",
          "Payment is always scheduled on the vendor-master terms, even if the invoice asks for earlier payment.",
          "TDS under section 194C (1% or 2% for contractors) is calculated and shown as net payable; foreign payments go to the tax team (section 195)."], "HOLD"),
        ("Decide", "Any reject reason: Rejected. Any hold reason: Needs Attention, with the evidence and a suggested next step. Otherwise: Approved and queued for payment on the due date.",
         ["Needs Attention cases are routed: price and quantity issues to the PO owner, approval limits to the Finance Controller, "
          "bank changes and hidden instructions to Treasury, everything else to the AP team."], "APPROVE"),
    ]
    for i, (t, d, bullets, worst) in enumerate(steps, 1):
        lab = {"HOLD": "Can send to Needs Attention", "REJECT": "Can reject", "APPROVE": "Final outcome"}[worst]
        st.markdown(H(f'''<div class="card"><div style="display:flex;justify-content:space-between;gap:1rem;align-items:baseline">
          <div style="font-weight:600;font-size:1rem">{i}. {esc(t)}</div>{pill(worst, lab)}</div>
          <div class="muted" style="font-size:.9rem;margin:.3rem 0 .2rem 0">{esc(d)}</div>
          {"<ul style='margin:.3rem 0 0 1.1rem;font-size:.88rem;color:var(--ink-2)'>" + "".join(f"<li>{esc(b)}</li>" for b in bullets) + "</ul>" if bullets else ""}</div>'''),
                    unsafe_allow_html=True)

    st.markdown('<h2 style="margin-top:1.4rem">Learned from reviewers</h2><p class="lede" style="margin-bottom:.6rem">Rates a reviewer accepted when approving '
                'an invoice. Later invoices at the same rate are approved with a note citing the precedent, instead of being held again.</p>', unsafe_allow_html=True)
    ps = store.precedents()
    if not ps:
        st.markdown('<div class="card empty"><b>No precedents yet</b>When you approve a price exception and tick “Accept the new rate”, it appears here.</div>',
                    unsafe_allow_html=True)
    for pr in ps:
        c = st.columns([5, 1], vertical_alignment="center")
        c[0].markdown(H(f'''<div class="card tight" style="margin:0"><b>{esc(pr["vendor_name"])}</b>: {esc(pr["description"])} at
          <b>{esc(inr(pr["rate"]))}</b><div class="muted" style="font-size:.84rem">Accepted {esc(nice_date(pr["date"]))} on case {esc(pr["case"])}:
          “{esc(pr.get("note") or "no note")}”</div></div>'''), unsafe_allow_html=True)
        if c[1].button("Remove", key="rmp" + pr["vendor_id"] + pr["sku"], width="stretch"):
            store.remove_precedent(pr["vendor_id"], pr["sku"])
            st.rerun()


# ============================================================================ RECORDS
def page_records():
    md = get_md()
    st.title("Records")
    st.markdown('<p class="lede">The company data the agent checks invoices against. In production this would be the ERP; here it is the dataset’s CSV files.</p>',
                unsafe_allow_html=True)
    t = st.tabs(["Vendors", "Purchase orders", "PO lines", "Goods receipts", "Invoice history"])
    with t[0]:
        v = md.vendors[["vendor_id", "legal_name", "category", "gstin", "city", "bank_name", "bank_account", "ifsc", "payment_terms_days", "status", "status_reason"]]
        st.markdown(table(v, max_height=560), unsafe_allow_html=True)
    with t[1]:
        pos = md.pos.copy()
        pos["status"] = ["OPEN" if md.po_is_open(p) else "FULLY INVOICED" for p in pos.po_number]
        st.markdown(table(pos.drop(columns=["ship_to_address"]), max_height=560), unsafe_allow_html=True)
    with t[2]:
        pl = md.po_lines.copy()
        pl["qty_invoiced_to_date"] = [md.qty_billed(p, s) for p, s in zip(pl.po_number, pl.sku)]
        st.markdown(table(pl, max_height=560), unsafe_allow_html=True)
    with t[3]:
        st.markdown(table(md.grns, max_height=560), unsafe_allow_html=True)
    with t[4]:
        h = pd.DataFrame(md.history())[["source", "ref", "vendor_id", "invoice_number", "invoice_date", "po_number", "total", "currency", "status"]]
        st.caption("Includes invoices approved in this app, so duplicates and running totals are checked against them too.")
        st.markdown(table(h, max_height=560), unsafe_allow_html=True)
