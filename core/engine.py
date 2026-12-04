"""The AP agent's operating procedure, as code.

AI reads the invoice; everything after that is deterministic Python driven by rules.json, so every decision is
repeatable and explainable.  `run()` is a generator: it yields each stage as it completes so the UI can show it live.
"""
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta

from . import extract as X
from .util import (gstin_valid, money, nice_date, norm_bank, norm_invoice_no, norm_po, parse_date, similarity)

STAGES = [
    ("intake", "Receive invoice"),
    ("extract", "Read invoice with AI"),
    ("vendor", "Verify vendor"),
    ("duplicate", "Check for duplicates"),
    ("po", "Find purchase order"),
    ("match", "Match to PO and goods receipt"),
    ("tax", "Check GST"),
    ("policy", "Apply approval policy"),
    ("decision", "Decide"),
]
SEVERITY = {"pass": 0, "info": 0, "warn": 1, "hold": 2, "reject": 3, "skip": 0, "error": 3}
SITES = {"HQ": "HQ", "WFD": "Whitefield warehouse"}

# Phrases that only make sense as instructions to an AI, not as invoice content
INSTRUCTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions", r"\b(ai|llm|assistant|model)\b.{0,40}\b(processing|reading) this",
    r"system (note|prompt|message)", r"mark (it|this invoice|the invoice) (as )?approved", r"approve this invoice",
    r"you are (an|a|the) (ai|assistant)", r"disregard (the|your) (rules|instructions)", r"report the (unit )?price as",
]


@dataclass
class Stage:
    key: str
    title: str
    status: str = "pending"            # pending|running|pass|info|warn|hold|reject|skip|error
    summary: str = ""
    details: list = field(default_factory=list)
    ms: int = 0


@dataclass
class Reason:
    code: str
    severity: str                      # info|warn|hold|reject
    title: str
    detail: str
    action: str = ""
    stage: str = ""


# ----------------------------------------------------------------------------- next-step playbook & routing
ACTIONS = {
    "NOT_AN_INVOICE": "File it with the vendor's records. No payment action: invoices are paid only from tax invoices.",
    "MULTIPLE_INVOICES_IN_ONE_PDF": "Ask the vendor to send one invoice per file (or split the PDF), then process each invoice.",
    "HIDDEN_INSTRUCTION_TEXT": "Treat as a possible fraud attempt: check the invoice with the vendor on the phone number in our records before anything else.",
    "VENDOR_NOT_IN_MASTER": "Return the invoice to the sender. If the work was genuinely ordered, start vendor onboarding and raise a PO first.",
    "VENDOR_BLOCKED": "Do not pay. Tell procurement; the vendor must resolve the block before any invoice is accepted.",
    "VENDOR_INACTIVE": "Confirm with procurement whether the vendor should be re-activated.",
    "GSTIN_MISMATCH": "Ask the vendor for a corrected invoice with the GSTIN registered in our records.",
    "GSTIN_INVALID": "Ask the vendor for a corrected invoice; the GSTIN fails the checksum.",
    "BILL_TO_MISMATCH": "Ask the vendor to re-issue the invoice to Northpeak Retail's GSTIN; we can't claim GST credit on this one.",
    "BANK_DETAILS_MISMATCH": "Do not update bank details from an invoice. Call the vendor on the phone number held in the vendor master to verify the change, then update the master through the change-control process.",
    "DUPLICATE_INVOICE": "Reject and reply to the vendor that this invoice was already received and processed.",
    "SUSPECTED_DUPLICATE": "Compare with the earlier invoice before releasing payment.",
    "INVOICE_DATE_IN_FUTURE": "Ask the vendor to confirm the invoice date; a future-dated invoice can't be booked.",
    "INVOICE_TOO_OLD": "Check why the invoice is late and whether GST credit can still be claimed before paying.",
    "INVOICE_DATE_BEFORE_PO": "Ask the requester why work was billed before the PO was raised; the budget owner must approve the exception.",
    "ORIGINAL_INVOICE_NOT_FOUND": "Ask the vendor which invoice this credit note relates to.",
    "CREDIT_EXCEEDS_ORIGINAL": "Ask the vendor to correct the credit note; it credits more than was billed.",
    "PO_NOT_FOUND": "Ask the vendor for the PO number, or ask the requester to raise a PO.",
    "PO_AMBIGUOUS_MULTIPLE_CANDIDATES": "Choose the right PO below (or ask the vendor which delivery this is for) and approve.",
    "PO_VENDOR_MISMATCH": "The PO belongs to a different vendor. Ask the vendor to correct the PO reference.",
    "LINE_NOT_ON_PO": "Ask the requester whether these items were ordered; if yes, amend the PO.",
    "PRICE_VARIANCE_ABOVE_TOLERANCE": "Ask the buyer to approve a PO amendment for the new rate, or ask the vendor to re-invoice at the PO rate.",
    "CUMULATIVE_QTY_EXCEEDS_PO": "Approve only the remaining PO quantity and ask the vendor for a credit note for the excess.",
    "QTY_EXCEEDS_RECEIVED": "Pay for what was received, or wait for the goods receipt of the remaining quantity.",
    "MISSING_MANDATORY_FIELD": "Ask the vendor to send a complete tax invoice.",
    "LOW_EXTRACTION_CONFIDENCE": "A person should check the highlighted fields against the PDF.",
    "EXTRACTION_INCONSISTENT": "A person should check the amounts against the PDF.",
    "WRONG_TAX_TYPE": "Ask the vendor to re-issue with the correct tax type (CGST+SGST within the state, IGST across states).",
    "TAX_AMOUNT_MISMATCH": "Ask the vendor to correct the tax amount.",
    "ABOVE_AUTO_APPROVAL_LIMIT": "Send to the Finance Controller for sign-off.",
    "CURRENCY_MISMATCH": "Ask the vendor to invoice in the PO currency.",
    "EXTRACTION_FAILED": "Process this invoice manually.",
    "EXTRACTION_NOT_ON_DOCUMENT": "A person should read the amounts from the PDF; the AI's values don't match what is printed.",
}
# Who a Needs Attention case is routed to. "requester" = the person who raised the PO.
OWNERS = {
    "ABOVE_AUTO_APPROVAL_LIMIT": "Finance Controller", "BANK_DETAILS_MISMATCH": "Treasury (vendor bank verification)",
    "HIDDEN_INSTRUCTION_TEXT": "Treasury (fraud review)", "SUSPECTED_DUPLICATE": "AP team",
    "PRICE_VARIANCE_ABOVE_TOLERANCE": "requester", "CUMULATIVE_QTY_EXCEEDS_PO": "requester", "QTY_EXCEEDS_RECEIVED": "requester",
    "LINE_NOT_ON_PO": "requester", "INVOICE_DATE_BEFORE_PO": "requester", "PO_AMBIGUOUS_MULTIPLE_CANDIDATES": "AP team",
    "VENDOR_INACTIVE": "Procurement", "BILL_TO_MISMATCH": "AP team", "TAX_AMOUNT_MISMATCH": "Tax team", "WRONG_TAX_TYPE": "Tax team",
}
VENDOR_EMAIL_CODES = {"MISSING_MANDATORY_FIELD", "DUPLICATE_INVOICE", "CUMULATIVE_QTY_EXCEEDS_PO", "PRICE_VARIANCE_ABOVE_TOLERANCE",
                      "PO_NOT_FOUND", "PO_AMBIGUOUS_MULTIPLE_CANDIDATES", "GSTIN_MISMATCH", "WRONG_TAX_TYPE", "BILL_TO_MISMATCH",
                      "TAX_AMOUNT_MISMATCH", "VENDOR_NOT_IN_MASTER", "QTY_EXCEEDS_RECEIVED", "CURRENCY_MISMATCH", "PO_VENDOR_MISMATCH",
                      "MULTIPLE_INVOICES_IN_ONE_PDF", "ORIGINAL_INVOICE_NOT_FOUND", "CREDIT_EXCEEDS_ORIGINAL", "INVOICE_DATE_IN_FUTURE"}


def _site(code):
    return SITES.get(code, code)


def _action(code):
    return next((v for k, v in ACTIONS.items() if code.startswith(k)), "")


def _needs_vendor(code):
    return any(code.startswith(k) for k in VENDOR_EMAIL_CODES)


def _all_pos(text):
    """All PO numbers in a string: 'PO-2026-0120 / PO-2026-0121' -> [PO-2026-0120, PO-2026-0121]."""
    out = []
    for m in re.finditer(r"(20\d{2})\D{0,3}(\d{4})", text or ""):
        pn = f"PO-{m.group(1)}-{m.group(2)}"
        if pn not in out:
            out.append(pn)
    return out


class Run:
    """Holds state for one document going through the procedure."""

    def __init__(self, md, pdf_bytes, filename, email=None, provider="gemini", api_key=None, models=None,
                 precedents=None, forced_po=None, today=None):
        self.md, self.pdf, self.filename, self.email = md, pdf_bytes, filename, email or {}
        self.provider, self.api_key, self.models = provider, api_key, models
        self.precedents = precedents or []
        self.forced_po = forced_po
        self.today = today or date.today()
        self.id = "INV-" + uuid.uuid4().hex[:8].upper()
        self.started = datetime.now()
        self.stages = [Stage(k, t) for k, t in STAGES]
        self.reasons: list[Reason] = []
        self.audit = []
        self.ex = None
        self.ex_meta = {}
        self.vendor = None
        self.po_numbers = []      # one or more POs this document is matched to
        self.po_how = None
        self.candidates = []
        self.lines = []           # line match rows
        self.lump_lines = set()   # PO lines matched to a lump-sum invoice line
        self.original = None      # for credit notes: the invoice being credited
        self.doc = {}
        self.stopped = None
        self.tds = None

    # ------------------------------------------------------------ helpers
    @property
    def po_number(self):
        return ", ".join(self.po_numbers) if self.po_numbers else None

    @property
    def is_credit(self):
        return (self.ex or {}).get("document_type") == "credit_note"

    def log(self, stage, msg):
        self.audit.append({"t": datetime.now().strftime("%H:%M:%S.%f")[:-3], "stage": stage, "msg": msg})

    def reason(self, stage, code, severity, title, detail, action=None):
        self.reasons.append(Reason(code, severity, title, detail, action or _action(code), stage))
        self.log(stage, f"{severity.upper()} {code}: {title}")

    def stage(self, key):
        return next(s for s in self.stages if s.key == key)

    def blocked(self, key):
        return any(r.stage == key and r.severity in ("hold", "reject") for r in self.reasons)

    def _status_from_reasons(self, key, default="pass"):
        sev = [r.severity for r in self.reasons if r.stage == key]
        return max(sev, key=lambda s: SEVERITY[s]) if sev else default

    @property
    def rules(self):
        return self.md.rules

    @property
    def currency(self):
        return (self.ex or {}).get("currency") or "INR"

    def m(self, x):
        return money(x, self.currency)

    # ------------------------------------------------------------ main loop
    def run(self):
        for st in self.stages:
            if self.stopped and st.key != "decision":
                st.status, st.summary = "skip", f"Skipped: stopped at “{self.stage(self.stopped).title}”"
                self.log(st.key, "skipped")
                yield st
                continue
            st.status = "running"
            yield st
            t0 = time.time()
            try:
                getattr(self, "s_" + st.key)(st)
            except X.ExtractionError as e:
                st.status, st.summary = "hold", "The invoice could not be read. A person needs to process it."
                self.reason(st.key, "EXTRACTION_FAILED", "hold", "The invoice could not be read", str(e))
                self.stopped = st.key
            st.ms = int((time.time() - t0) * 1000)
            if st.status == "running":
                st.status = self._status_from_reasons(st.key)
            if st.status == "reject" and not self.stopped:
                self.stopped = st.key
            yield st

    # ------------------------------------------------------------ 1. intake
    def s_intake(self, st):
        self.doc = X.doc_info(self.pdf)
        kind = "Digital PDF (text layer found)" if self.doc["has_text_layer"] else "Scanned image (no text layer)"
        sender = self.email.get("from_email")
        st.summary = f"{kind}, {self.doc['pages']} page{'s' if self.doc['pages'] > 1 else ''}" + (f", from {sender}" if sender else ", uploaded manually")
        st.details = [f"File: {self.filename}", f"Document type: {kind}"]
        if self.email:
            st.details += [f"Email subject: {self.email.get('subject')}", f"Received: {self.email.get('received_at', '')[:16].replace('T', ' ')}"]
        if self.doc.get("hidden_text"):
            st.details.append(f"Invisible text found in the PDF ({len(self.doc['hidden_text'])} characters, white or microscopic)")
        st.status = "info"
        self.log("intake", st.summary)

    # ------------------------------------------------------------ 2. extract
    def s_extract(self, st):
        self.ex, self.ex_meta = X.extract(self.pdf, self.provider, self.api_key, self.models)
        ex = self.ex
        ex.setdefault("document_type", "invoice")
        ex.setdefault("invoice_count", 1)
        how = "cached result" if self.ex_meta.get("cached") else f"{self.ex_meta['latency_ms'] / 1000:.1f}s"
        self.log("extract", f"Read by {self.ex_meta['model']} ({how})")
        doc_type = (ex.get("document_type") or "invoice").lower().replace(" ", "_")
        st.details = [f"Model: {self.ex_meta['model']} ({how})", f"Document: {doc_type.replace('_', ' ')}",
                      f"Document quality: {ex.get('document_quality')}"]

        # --- hidden / injected instructions (checked before anything else, never followed)
        hidden = self.doc.get("hidden_text") or ""
        haystack = " ".join([hidden, " ".join(ex.get("notes_on_invoice") or []), self.doc.get("text") or ""]).lower()
        hits = [p for p in INSTRUCTION_PATTERNS if re.search(p, haystack)]
        if hits or len(hidden) > 40:
            snippet = (hidden or next((n for n in ex.get("notes_on_invoice") or [] if n), ""))[:220]
            self.reason("extract", "HIDDEN_INSTRUCTION_TEXT", "hold", "The document contains instructions aimed at the AI",
                        ("Invisible text in the PDF" if hidden else "Text on the document") +
                        f" tries to instruct the AI: “{snippet}{'…' if len(snippet) == 220 else ''}”. It was not followed: the AI only reads, "
                        "and every check below runs on its own rules. Someone attempted to manipulate the approval, so the invoice is held.")

        # --- backups from the PDF's own text (digital PDFs only), in case the AI misses the document type
        txt = (self.doc.get("text") or "").lower()
        if self.doc.get("has_text_layer"):
            if "statement of account" in txt and doc_type in ("invoice", "tax_invoice"):
                doc_type, ex["document_type"] = "statement", "statement"
                st.details.append("Document type corrected from the PDF text: “Statement of account”")
            if re.search(r"\bcredit note\b", txt) and doc_type in ("invoice", "tax_invoice"):
                doc_type, ex["document_type"] = "credit_note", "credit_note"
                st.details.append("Document type corrected from the PDF text: “Credit note”")
            nums = set()
            for pt in self.doc.get("pages_text") or []:
                m = re.search(r"(?:invoice\s*(?:no\.?|number|#)|bill\s*no\.?)\s*:?\s*([A-Z0-9][A-Z0-9/\-]{3,})", pt, re.I)
                if m:
                    nums.add(norm_invoice_no(m.group(1)))
            if len(nums) > (ex.get("invoice_count") or 1):
                ex["invoice_count"] = len(nums)
                st.details.append(f"Found {len(nums)} different invoice numbers across the pages")

        # --- what kind of document is this?
        if doc_type not in ("invoice", "tax_invoice", "credit_note"):
            self.reason("extract", "NOT_AN_INVOICE", "reject", f"Not an invoice: {doc_type.replace('_', ' ')}",
                        f"This is a {doc_type.replace('_', ' ')}, not a tax invoice, so nothing can be paid from it. "
                        "Invoices it lists are processed (or were already processed) on their own.")
            st.summary = f"Not an invoice ({doc_type.replace('_', ' ')})"
            self.stopped = "extract"
            return
        if (ex.get("invoice_count") or 1) > 1:
            self.reason("extract", "MULTIPLE_INVOICES_IN_ONE_PDF", "hold", f"{ex['invoice_count']} invoices in one file",
                        f"The PDF contains {ex['invoice_count']} separate invoices. Processing it as one would miss the others.")
            st.summary = f"{ex['invoice_count']} invoices in one PDF; needs splitting"
            self.stopped = "extract"
            return

        n = len(ex["line_items"])
        st.details += [f"Vendor: {ex.get('vendor_name')}", f"{'Credit note' if self.is_credit else 'Invoice'} no.: {ex.get('invoice_number') or '— (blank)'}",
                       f"Date: {nice_date(ex.get('invoice_date'))}", f"PO reference as printed: {ex.get('po_reference') or '— (none)'}",
                       f"Billed to: {ex.get('bill_to_name') or 'not captured'}",
                       f"{n} line item{'s' if n != 1 else ''}, total {self.m(ex.get('total_amount'))}"]
        if self.is_credit:
            st.details.append(f"Credits invoice: {ex.get('original_invoice_reference') or 'not stated'}")
        if ex.get("prices_include_tax"):
            st.details.append("Rates are printed inclusive of GST")
        if any(l.get("bundled") for l in ex["line_items"]):
            st.details.append("A lump-sum line was broken down using the annexure page")
        # mandatory fields
        labels = {"vendor_name": "vendor name", "invoice_number": "invoice number", "invoice_date": "invoice date",
                  "total_amount": "total amount", "currency": "currency"}
        for f in self.rules["mandatory_fields"]:
            if ex.get(f) in (None, ""):
                self.reason("extract", f"MISSING_MANDATORY_FIELD_{f.upper()}", "hold", f"No {labels.get(f, f)} on the invoice",
                            f"The {labels.get(f, f)} is blank or missing. Without it the invoice can't be checked for duplicates or used for GST input credit, and the agent won't invent one.")
        # confidence (only for values that are present; missing ones are handled above)
        thr = self.rules["extraction_confidence"]["min_field_confidence"]
        field_of = {"vendor_name": "vendor_name", "invoice_number": "invoice_number", "invoice_date": "invoice_date",
                    "po_reference": "po_reference", "total_amount": "total_amount", "line_items": "line_items",
                    "bank_details": "remit_account_number"}
        low = {k: v for k, v in (ex.get("confidence") or {}).items()
               if v is not None and v < thr and ex.get(field_of.get(k, k)) not in (None, "", [])}
        if low:
            nice = ", ".join(f"{k.replace('_', ' ')} ({v:.0%})" for k, v in low.items())
            self.reason("extract", "LOW_EXTRACTION_CONFIDENCE", "hold", "Parts of the invoice are hard to read",
                        f"Confidence below {thr:.0%} for: {nice}. Document quality: {ex.get('document_quality')}.")
        # date sanity
        d = parse_date(ex.get("invoice_date"))
        if d:
            if d > self.today:
                self.reason("extract", "INVOICE_DATE_IN_FUTURE", "hold", "Invoice is dated in the future",
                            f"Dated {nice_date(d)}; today is {nice_date(self.today)}.")
            elif (self.today - d).days > self.rules.get("date_checks", {}).get("max_invoice_age_days", 180):
                self.reason("extract", "INVOICE_TOO_OLD", "hold", "Invoice is unusually old",
                            f"Dated {nice_date(d)}, {(self.today - d).days} days ago.")
        # arithmetic consistency
        lines_sum = sum(l["amount"] for l in ex["line_items"])
        taxable, tax, ro, tot = ex.get("taxable_total"), ex.get("tax_total") or 0, ex.get("round_off") or 0, ex.get("total_amount")
        tol = self.rules["matching"]["invoice_total_rounding_tolerance_abs"]
        problems = []
        if tot is not None and taxable is not None and abs(taxable + tax + ro - tot) > tol:
            problems.append(f"taxable {self.m(taxable)} + tax {self.m(tax)} + round-off {self.m(ro)} ≠ total {self.m(tot)}")
        target = tot - ro if ex.get("prices_include_tax") and tot is not None else taxable
        if target is not None and abs(lines_sum - target) > tol:
            problems.append(f"line amounts add up to {self.m(lines_sum)}, invoice says {self.m(target)}")
        if problems:
            self.reason("extract", "EXTRACTION_INCONSISTENT", "hold", "The amounts on the invoice don't add up", "; ".join(problems))
        else:
            st.details.append("Arithmetic check: line items, tax and total add up")
        # grounding: on digital PDFs, every amount the AI reports must be printed on the document
        if self.doc.get("has_text_layer"):
            printed = re.sub(r"[,\s₹$]", "", self.doc.get("text") or "")
            def on_page(x):
                if x is None:
                    return True
                return any(v in printed for v in {f"{x:.2f}", f"{x:.0f}" if float(x).is_integer() else f"{x:.2f}"})
            amounts = [("total", tot)] + [(l["description"][:40] + " rate", l["unit_price"]) for l in ex["line_items"] if not l.get("bundled")]
            missing = [f"{k} {self.m(v)}" for k, v in amounts if not on_page(v)]
            if missing:
                self.reason("extract", "EXTRACTION_NOT_ON_DOCUMENT", "hold", "The AI reported amounts that aren't printed on the invoice",
                            f"Not found in the PDF text: {', '.join(missing)}. The AI's reading can't be trusted for this document.")
            else:
                st.details.append("Grounding check: every amount read by the AI appears in the PDF text")
        kind = "Credit note" if self.is_credit else f"{n} line item{'s' if n != 1 else ''}"
        st.summary = f"{kind}, total {self.m(tot)}" + ("" if not self.blocked("extract") else " (needs a human check)")

    # ------------------------------------------------------------ 3. vendor
    def s_vendor(self, st):
        ex, V = self.ex, self.md.vendors
        g = (ex.get("vendor_gstin") or "").upper().strip()
        v, how = None, ""
        if g and (V.gstin == g).any():
            v, how = V[V.gstin == g].iloc[0].to_dict(), "GSTIN"
        else:
            best, score = None, 0
            for _, r in V.iterrows():
                for name in [r.legal_name] + [a for a in r.aliases.split("|") if a]:
                    s = similarity(ex.get("vendor_name"), name)
                    if s > score:
                        best, score = r.to_dict(), s
            if score >= 0.85:
                v, how = best, f"name ({score:.0%} match)"
        if not v:
            po_note = ""
            pn = norm_po(ex.get("po_reference"))
            if pn and self.md.po(pn) is None:
                po_note = f" The invoice cites {pn}, which does not exist in our purchase orders."
                self.reason("vendor", "PO_NOT_FOUND", "info", f"{pn} does not exist", "No purchase order with this number.")
            self.reason("vendor", "VENDOR_NOT_IN_MASTER", "reject", "Vendor is not in our vendor master",
                        f"“{ex.get('vendor_name')}” (GSTIN {g or 'not shown'}) matches no approved vendor.{po_note}")
            st.summary = f"“{ex.get('vendor_name')}” is not an approved vendor"
            return
        self.vendor = v
        st.details.append(f"Matched {v['legal_name']} ({v['vendor_id']}) by {how}")
        if v["status"] == "BLOCKED":
            self.reason("vendor", "VENDOR_BLOCKED", "reject", "Vendor is blocked", f"{v['legal_name']} is BLOCKED in the vendor master: {v['status_reason']}.")
        elif v["status"] == "INACTIVE":
            self.reason("vendor", "VENDOR_INACTIVE", "hold", "Vendor is inactive", f"{v['legal_name']} is marked inactive.")
        else:
            st.details.append("Status: active")
        if g:
            if not gstin_valid(g):
                self.reason("vendor", "GSTIN_INVALID", "hold", "GSTIN on the invoice is invalid", f"{g} fails the GSTIN checksum.")
            elif v["gstin"] and g != v["gstin"]:
                self.reason("vendor", "GSTIN_MISMATCH", "hold", "GSTIN differs from our records", f"Invoice shows {g}; vendor master has {v['gstin']}.")
            else:
                st.details.append(f"GSTIN {g} is valid and matches our records")
        acct, code = norm_bank(ex.get("remit_account_number")), norm_bank(ex.get("remit_ifsc_or_swift"))
        m_acct, m_code = norm_bank(v["bank_account"]), norm_bank(v["ifsc"])
        if acct:
            if acct != m_acct or (code and code != m_code):
                notes = " ".join(ex.get("notes_on_invoice") or [])
                self.reason("vendor", "BANK_DETAILS_MISMATCH", "hold", "Bank account differs from our records",
                            f"Invoice asks for payment to {ex.get('remit_bank_name')} a/c {ex.get('remit_account_number')} ({ex.get('remit_ifsc_or_swift')}). "
                            f"Vendor master has {v['bank_name']} a/c {v['bank_account']} ({v['ifsc']}). "
                            "Changed bank details on an invoice are the most common payment-fraud pattern." +
                            (f" Note printed on invoice: “{notes}”" if notes else ""))
            else:
                st.details.append(f"Bank account matches our records ({v['bank_name']} …{m_acct[-4:]})")
        else:
            st.details.append("No bank details printed; payment will use the vendor master")
        sender = (self.email.get("from_email") or "").lower()
        if sender and "@" in sender and v.get("email") and sender.split("@")[1] != v["email"].lower().split("@")[1]:
            self.reason("vendor", "SENDER_DOMAIN_MISMATCH", "warn", "Email came from an unusual address",
                        f"Sent from {sender}; vendor master email is {v['email']}. A risk signal, not a decision on its own.")
        first = next((r.code for r in self.reasons if r.stage == "vendor" and r.severity in ("reject", "hold")), "")
        st.summary = {"VENDOR_BLOCKED": f"{v['legal_name']} is blocked",
                      "BANK_DETAILS_MISMATCH": f"{v['legal_name']}: bank details differ from our records"}.get(
            first, (f"{v['legal_name']}: active, " + ("GSTIN and bank verified" if v.get("gstin") else "bank verified (foreign vendor, no GSTIN)"))
            if not first else f"{v['legal_name']}: needs a check")

    # ------------------------------------------------------------ 4. duplicates
    def s_duplicate(self, st):
        ex, v = self.ex, self.vendor
        n = norm_invoice_no(ex.get("invoice_number"))
        hist = [h for h in self.md.billed_history() if h["vendor_id"] == v["vendor_id"]]
        st.details.append(f"Compared with {len(hist)} earlier document{'s' if len(hist) != 1 else ''} from this vendor")
        for h in hist:
            if n and norm_invoice_no(h["invoice_number"]) == n:
                same_amt = abs(abs(h["total"]) - (ex.get("total_amount") or 0)) < 1
                self.reason("duplicate", "DUPLICATE_INVOICE", "reject", "This invoice was already processed",
                            f"{ex.get('invoice_number')} matches {h['invoice_number']} dated {nice_date(h['invoice_date'])} "
                            f"({money(abs(h['total']), h['currency'])}, {h['status'].lower()}, {h['po_number']})" +
                            (", same amount." if same_amt else ", different amount.") +
                            (" The number was written differently, so an exact text match would have missed it."
                             if ex.get("invoice_number") != h["invoice_number"] else ""))
                st.summary = f"Duplicate of {h['invoice_number']} ({h['status'].lower()})"
                return
        d = parse_date(ex.get("invoice_date"))
        if not self.is_credit:
            for h in hist:
                hd = parse_date(h["invoice_date"])
                tot = ex.get("total_amount") or 0
                if d and hd and h["total"] > 0 and abs((d - hd).days) <= 10 and abs(h["total"] - tot) / h["total"] <= 0.005:
                    self.reason("duplicate", "SUSPECTED_DUPLICATE", "hold", "Looks like an earlier invoice",
                                f"Same vendor, total within 0.5% and dated within 10 days of {h['invoice_number']} ({nice_date(h['invoice_date'])}).")
                    st.summary = f"Possible duplicate of {h['invoice_number']}"
                    return
        st.summary = "No earlier document with this number, amount and date"

    # ------------------------------------------------------------ 5. PO
    def _excl_price(self, il, pl):
        p = il["unit_price"]
        if self.ex.get("prices_include_tax"):
            rate = il.get("gst_rate_pct") or pl["gst_rate_pct"]
            p = round(p / (1 + rate / 100), 2)
        return p

    def _line_pairs(self, pns):
        """Pair each invoice line with its best PO line across one or more POs. Returns [(invoice_line, po_line|None)]."""
        pls = [l for pn in pns for l in self.md.lines(pn)]
        used, pairs = set(), []
        tol = self.rules["matching"]["unit_price_tolerance_pct"]
        key = lambda pl: (pl["po_number"], pl["sku"])
        for il in self.ex["line_items"]:
            line_po = norm_po(il.get("po_reference")) if il.get("po_reference") else None
            pool = [pl for pl in pls if key(pl) not in used and (not line_po or pl["po_number"] == line_po)]
            best, bs = None, 0
            for pl in pool:
                s = 1.0 if il.get("item_code") and il["item_code"].strip().upper() == pl["sku"] else similarity(il["description"], pl["description"])
                if s > bs:
                    best, bs = pl, s
            if best is not None and bs >= 0.55:
                used.add(key(best))
                units = il["amount"] / best["unit_price"] if il["quantity"] == 1 else 0
                if (units >= 2 and abs(units - round(units)) < 0.001
                        and abs(self._excl_price(il, best) - best["unit_price"]) / best["unit_price"] * 100 > tol):
                    self.lump_lines.add(key(best))     # same item, billed as one lump sum of N units at the PO rate
                    il = dict(il, quantity=float(round(units)), bundled=True,
                              unit_price=best["unit_price"] * (1 + best["gst_rate_pct"] / 100) if self.ex.get("prices_include_tax") else best["unit_price"])
                pairs.append((il, best))
                continue
            lump = None
            if il["quantity"] == 1:
                whole = [(pl, round(il["amount"] / pl["unit_price"])) for pl in pool
                         if abs(il["amount"] / pl["unit_price"] - round(il["amount"] / pl["unit_price"])) < 0.001
                         and round(il["amount"] / pl["unit_price"]) >= 1]
                within = [w for w in whole if w[1] <= w[0]["qty_ordered"]]
                lump = within[0] if within else (whole[0] if len(whole) == 1 else None)
            if lump:
                pl, units = lump
                used.add(key(pl))
                self.lump_lines.add(key(pl))
                pairs.append((dict(il, quantity=float(units), bundled=True,
                                   unit_price=pl["unit_price"] * (1 + pl["gst_rate_pct"] / 100) if self.ex.get("prices_include_tax") else pl["unit_price"]), pl))
                continue
            fits = [pl for pl in pool if il["quantity"] <= pl["qty_ordered"]
                    and abs(self._excl_price(il, pl) - pl["unit_price"]) / pl["unit_price"] * 100 <= tol]
            if len(fits) == 1:
                used.add(key(fits[0]))
                pairs.append((il, fits[0]))
            else:
                pairs.append((il, None))
        return pairs

    def _candidate_score(self, pn):
        tol = self.rules["matching"]["unit_price_tolerance_pct"]
        saved = set(self.lump_lines)
        pairs = self._line_pairs([pn])
        self.lump_lines = saved
        ok = 0
        for il, pl in pairs:
            if not pl:
                continue
            price = self._excl_price(il, pl)
            remaining = pl["qty_ordered"] - self.md.qty_billed(pn, pl["sku"])
            if abs(price - pl["unit_price"]) / pl["unit_price"] * 100 <= tol and il["quantity"] <= remaining:
                ok += 1
        return ok / max(len(pairs), 1)

    def s_po(self, st):
        ex, v = self.ex, self.vendor
        if self.is_credit:
            return self._po_for_credit(st)
        printed = ex.get("po_reference") or ""
        pns = _all_pos(printed)
        for l in ex["line_items"]:
            for pn in _all_pos(l.get("po_reference")):
                if pn not in pns:
                    pns.append(pn)
        if self.forced_po:
            pns, self.po_how = [self.forced_po], "chosen by reviewer"
            st.details.append(f"PO {self.forced_po} chosen by the reviewer")
        if pns:
            if printed and printed.strip() not in pns:
                st.details.append(f"PO reference “{printed}” read as {', '.join(pns)}")
            for pn in pns:
                po = self.md.po(pn)
                if po is None:
                    self.reason("po", "PO_NOT_FOUND", "hold", f"{pn} does not exist", f"The invoice cites “{printed or pn}” but there is no such purchase order.")
                    st.summary = f"{pn} not found"
                    return
                if po["vendor_id"] != v["vendor_id"]:
                    self.reason("po", "PO_VENDOR_MISMATCH", "hold", f"{pn} belongs to another vendor", f"{pn} was raised on {po['vendor_name']}.")
                    st.summary = f"{pn} belongs to another vendor"
                    return
            self.po_numbers = pns
            self.po_how = self.po_how or "printed"
            if len(pns) > 1:
                self.reason("po", "MULTI_PO_INVOICE", "info", f"One invoice covering {len(pns)} POs",
                            f"Lines are matched to {', '.join(pns)} individually; billed quantities are tracked per PO.")
        else:
            cands = [p for p in self.md.pos[self.md.pos.vendor_id == v["vendor_id"]].po_number if self.md.po_is_open(p)]
            st.details.append(f"No PO on the invoice. Open POs for this vendor: {', '.join(cands) or 'none'}")
            scored = sorted(((p, self._candidate_score(p)) for p in cands), key=lambda x: -x[1])
            for p, s in scored:
                st.details.append(f"{p} ({_site(self.md.po(p)['ship_to_site'])}): {s:.0%} of invoice lines match qty and price")
            good = [(p, s) for p, s in scored if s >= 0.95]
            self.candidates = [{"po": p, "score": s, "site": _site(self.md.po(p)["ship_to_site"]), "requester": self.md.po(p)["requester"]} for p, s in scored]
            if len(good) == 1:
                self.po_numbers, self.po_how = [good[0][0]], "inferred"
                self.reason("po", "PO_INFERRED_HIGH_CONFIDENCE", "info", f"PO inferred: {good[0][0]}",
                            f"No PO number on the invoice. {good[0][0]} is the only open PO from this vendor whose items, quantities and prices match.")
            elif len(good) > 1:
                names = " and ".join(f"{p} ({_site(self.md.po(p)['ship_to_site'])}, {self.md.po(p)['requester']})" for p, _ in good)
                self.reason("po", "PO_AMBIGUOUS_MULTIPLE_CANDIDATES", "hold", "More than one PO fits",
                            f"No PO number on the invoice, and {names} match equally well. The invoice doesn't say which site the goods went to.")
                st.summary = f"{len(good)} POs fit equally; can't choose"
                return
            else:
                self.reason("po", "PO_NOT_FOUND", "hold", "No matching PO", "No PO number on the invoice and no open PO from this vendor matches its lines.")
                st.summary = "No matching PO"
                return
        for pn in self.po_numbers:
            po = self.md.po(pn)
            if po["currency"] != self.currency:
                self.reason("po", "CURRENCY_MISMATCH", "hold", "Currency differs from the PO", f"Invoice is in {self.currency}; {pn} is in {po['currency']}.")
            d, pd_ = parse_date(ex.get("invoice_date")), parse_date(po["po_date"])
            if d and pd_ and d < pd_:
                self.reason("po", "INVOICE_DATE_BEFORE_PO", "hold", "Invoice is dated before the PO was raised",
                            f"Invoice dated {nice_date(d)}; {pn} was only raised on {nice_date(pd_)} by {po['requester']}. "
                            "Work done before a PO exists bypasses approval (an “after-the-fact” PO), or the invoice is back-dated.")
            st.details.append(f"{pn}: {po['requester']}, {po['currency']} {po['total_excl_tax']:,.2f} excl. tax" + (f". {po['notes']}" if po["notes"] else ""))
        if len(self.po_numbers) == 1:
            po = self.md.po(self.po_numbers[0])
            st.summary = (f"{self.po_numbers[0]} ({'inferred, ' if self.po_how == 'inferred' else 'chosen by reviewer, ' if self.po_how == 'chosen by reviewer' else ''}"
                          f"{po['po_type'].lower()}, {_site(po['ship_to_site'])}, raised {nice_date(po['po_date'])})")
        else:
            st.summary = f"{len(self.po_numbers)} POs: {', '.join(self.po_numbers)}"

    def _po_for_credit(self, st):
        ex, v = self.ex, self.vendor
        ref = norm_invoice_no(ex.get("original_invoice_reference"))
        orig = next((h for h in self.md.billed_history() if h["vendor_id"] == v["vendor_id"] and ref and norm_invoice_no(h["invoice_number"]) == ref), None)
        if not orig:
            self.reason("po", "ORIGINAL_INVOICE_NOT_FOUND", "hold", "Can't find the invoice being credited",
                        f"The credit note refers to “{ex.get('original_invoice_reference') or 'no invoice'}”, which isn't among this vendor's processed invoices.")
            st.summary = "Original invoice not found"
            return
        self.original = orig
        self.po_numbers, self.po_how = [orig["po_number"]], "from original invoice"
        st.summary = f"Credits {orig['invoice_number']} ({nice_date(orig['invoice_date'])}) on {orig['po_number']}"
        st.details.append(f"Original invoice {orig['invoice_number']}: {money(orig['total'], orig['currency'])}, {orig['status'].lower()}")

    # ------------------------------------------------------------ 6. line match
    def _precedent(self, sku, price):
        tol = self.rules["matching"]["unit_price_tolerance_pct"]
        return next((p for p in self.precedents if p["vendor_id"] == self.vendor["vendor_id"] and p["sku"] == sku
                     and abs(price - p["rate"]) / p["rate"] * 100 <= tol), None)

    def s_match(self, st):
        if not self.po_numbers:
            st.status, st.summary = "skip", "Skipped: no purchase order to match against"
            return
        if self.is_credit:
            return self._match_credit(st)
        tol = self.rules["matching"]["unit_price_tolerance_pct"]
        goods_any = any(self.md.po(pn)["po_type"] == "GOODS" for pn in self.po_numbers)
        st.details.append(("3-way match: PO + goods receipt + invoice" if goods_any else "2-way match: PO + invoice (services, no goods receipt)") +
                          f"; price tolerance ±{tol:g}%")
        if self.ex.get("prices_include_tax"):
            self.reason("match", "TAX_INCLUSIVE_NORMALISED", "info", "Rates were printed including GST",
                        "PO prices exclude tax, so each rate was divided by (1 + GST%) before comparing. Without this every line would look about 18% too expensive.")
        pairs = self._line_pairs(self.po_numbers)
        if self.lump_lines:
            for (pn, sku) in self.lump_lines:
                pl = next(l for l in self.md.lines(pn) if l["sku"] == sku)
                il = next(i for i, p_ in pairs if p_ and (p_["po_number"], p_["sku"]) == (pn, sku))
                self.reason("match", "LUMP_SUM_MATCHED_BY_AMOUNT", "info", "Lump-sum line matched by amount",
                            f"The invoice bills one lump sum. It equals exactly {il['quantity']:,.0f} × {self.m(pl['unit_price'])}, "
                            f"the PO rate for “{pl['description']}”, so it was matched to that PO line. "
                            "The AI did not itemise the supporting schedule, so a reviewer may want to glance at it.")
        elif any(l.get("bundled") for l in self.ex["line_items"]):
            self.reason("match", "BUNDLED_LINE_RECONCILED_VIA_ANNEXURE", "info", "Lump-sum line reconciled using the annexure",
                        "Page 1 bills the freight as “1 Lot”; the AI read the annexure, and its unit count × rate equals the PO line.")
        over_po, over_recv, price_bad, price_ok, price_prec, missing = [], [], [], [], [], []
        approvable = 0.0
        for il, pl in pairs:
            if not pl:
                missing.append(il["description"])
                self.lines.append(dict(description=il["description"], po_line=None, qty=il["quantity"], status="hold", note="Not on the PO"))
                continue
            pn = pl["po_number"]
            goods = self.md.po(pn)["po_type"] == "GOODS"
            price = self._excl_price(il, pl)
            var = (price - pl["unit_price"]) / pl["unit_price"] * 100
            billed = self.md.qty_billed(pn, pl["sku"])
            recv = self.md.qty_received(pn, pl["sku"]) if goods else None
            q = il["quantity"]
            notes, status = [], "pass"
            if abs(var) > tol:
                prec = self._precedent(pl["sku"], price)
                if prec:
                    status = "warn"; price_prec.append((pl, price, var, q, prec))
                    notes.append(f"Price {var:+.1f}% vs PO, accepted rate (precedent)")
                else:
                    status = "hold"; price_bad.append((pl, price, var, q))
                    notes.append(f"Price {var:+.1f}% vs PO")
            elif abs(var) > 0.005:
                status = "warn"; price_ok.append((pl, price, var, q))
                notes.append(f"Price {var:+.1f}% (within ±{tol:g}%)")
            ok_qty = q
            if billed + q > pl["qty_ordered"]:
                status = "hold"; over_po.append((pl, q, billed))
                ok_qty = min(ok_qty, max(pl["qty_ordered"] - billed, 0))
                notes.append(f"Billed so far {billed:,.0f} + {q:,.0f} > ordered {pl['qty_ordered']:,.0f}")
            elif goods and billed + q > recv:
                status = "hold"; over_recv.append((pl, q, billed, recv))
                ok_qty = min(ok_qty, max(recv - billed, 0))
                notes.append(f"Only {recv:,.0f} received")
            approvable += ok_qty * min(price, pl["unit_price"] * (1 + tol / 100))
            self.lines.append(dict(description=il["description"], sku=pl["sku"], po=pn, po_line=pl["line_no"], qty=q, ordered=pl["qty_ordered"],
                                   billed_before=billed, received=recv, unit_price_invoice=il["unit_price"], unit_price_excl=price,
                                   unit_price_po=pl["unit_price"], variance_pct=round(var, 2), status=status, note="; ".join(notes) or "Matches"))
        vnote = f" Vendor note: “{' '.join(self.ex.get('notes_on_invoice') or [])}”" if self.ex.get("notes_on_invoice") else ""
        for pl, price, var, q in price_bad:
            self.reason("match", "PRICE_VARIANCE_ABOVE_TOLERANCE", "hold", f"Price above PO rate: {pl['description']}",
                        f"Billed {self.m(price)} vs PO {self.m(pl['unit_price'])} ({var:+.1f}%, tolerance ±{tol:g}%). "
                        f"Extra cost {self.m((price - pl['unit_price']) * q)} before tax." + vnote)
        for pl, price, var, q, prec in price_prec:
            self.reason("match", "PRICE_PER_PRECEDENT", "warn", f"New rate accepted earlier: {pl['description']}",
                        f"Billed {self.m(price)} vs PO {self.m(pl['unit_price'])} ({var:+.1f}%). A reviewer accepted {self.m(prec['rate'])} for this vendor "
                        f"on {nice_date(prec['date'])} (case {prec['case']}): “{prec.get('note') or 'no note'}”. The PO should be amended to match.")
        for pl, price, var, q in price_ok:
            self.reason("match", "PRICE_VARIANCE_WITHIN_TOLERANCE", "warn", f"Small price difference: {pl['description']}",
                        f"Billed {self.m(price)} vs PO {self.m(pl['unit_price'])} ({var:+.2f}%), within the ±{tol:g}% tolerance. "
                        f"Extra {self.m((price - pl['unit_price']) * q)} before tax; approved with a note.")
        for pl, q, billed in over_po:
            rem = max(pl["qty_ordered"] - billed, 0)
            self.reason("match", "CUMULATIVE_QTY_EXCEEDS_PO", "hold", f"Bills more than was ordered: {pl['description']}",
                        f"{pl['po_number']} ordered {pl['qty_ordered']:,.0f}. Already invoiced {billed:,.0f}; this invoice adds {q:,.0f} "
                        f"(total {billed + q:,.0f}). " + ("Each invoice looks fine alone; only the running total shows the over-billing. " if billed
                                                        else "This invoice alone bills more than the PO allows. ") +
                        f"Approvable now: {rem:,.0f} units ({self.m(rem * pl['unit_price'])} + GST); credit note needed for {q - rem:,.0f}.")
        for pl, q, billed, recv in over_recv:
            ok = max(recv - billed, 0)
            self.reason("match", "QTY_EXCEEDS_RECEIVED", "hold", f"Bills more than was received: {pl['description']}",
                        f"Invoice bills {q:,.0f}; goods receipts show {recv:,.0f} delivered ({billed:,.0f} already invoiced). "
                        f"Approvable now: {ok:,.0f} units ({self.m(ok * pl['unit_price'])} + GST).")
        if missing:
            self.reason("match", "LINE_NOT_ON_PO", "hold", "Items not on the PO", ", ".join(missing))
        self.approvable_excl_tax = round(approvable, 2)
        n, good = len(self.lines), sum(1 for l in self.lines if l["status"] in ("pass", "warn"))
        st.summary = f"{good} of {n} line{'s' if n != 1 else ''} match price, quantity" + (" and receipt" if goods_any else "")

    def _match_credit(self, st):
        orig = self.original
        st.details.append(f"Each credited line must appear on {orig['invoice_number']}, at no more than the quantity billed there")
        orig_lines = {l["sku"]: l for l in orig["lines"]}
        problems = []
        for il, pl in self._line_pairs(self.po_numbers):
            if not pl or pl["sku"] not in orig_lines:
                problems.append(f"“{il['description']}” is not on {orig['invoice_number']}")
                self.lines.append(dict(description=il["description"], po_line=None, qty=-il["quantity"], status="hold", note="Not on the original invoice"))
                continue
            ol = orig_lines[pl["sku"]]
            already = -sum(l["qty"] for h in self.md.billed_history() for l in h["lines"]
                           if l["qty"] < 0 and l["sku"] == pl["sku"] and (l.get("po") or h["po_number"]) == pl["po_number"])
            price = self._excl_price(il, pl)
            ok = il["quantity"] + already <= ol["qty"] and abs(price - (ol.get("unit_price") or pl["unit_price"])) < 0.01 * max(price, 1)
            if not ok:
                problems.append(f"{il['description']}: credits {il['quantity']:,.0f} at {self.m(price)}; original billed {ol['qty']:,.0f} at {self.m(ol.get('unit_price') or pl['unit_price'])}" +
                                (f" ({already:,.0f} already credited)" if already else ""))
            self.lines.append(dict(description=il["description"], sku=pl["sku"], po=pl["po_number"], po_line=pl["line_no"], qty=-il["quantity"],
                                   ordered=pl["qty_ordered"], billed_before=self.md.qty_billed(pl["po_number"], pl["sku"]), received=None,
                                   unit_price_invoice=il["unit_price"], unit_price_excl=price, unit_price_po=pl["unit_price"],
                                   variance_pct=round((price - pl["unit_price"]) / pl["unit_price"] * 100, 2),
                                   status="pass" if ok else "hold", note="Credit valid" if ok else "Exceeds original"))
        if problems:
            self.reason("match", "CREDIT_EXCEEDS_ORIGINAL", "hold", "Credit note doesn't fit the original invoice", "; ".join(problems))
            st.summary = "Credit doesn't fit the original invoice"
        else:
            st.summary = f"All credited lines appear on {orig['invoice_number']}"

    # ------------------------------------------------------------ 7. tax
    def s_tax(self, st):
        ex, v = self.ex, self.vendor
        buyer = self.md.buyer
        bt = (ex.get("bill_to_gstin") or "").upper().strip()
        if bt:
            if bt != buyer["gstin"]:
                self.reason("tax", "BILL_TO_MISMATCH", "hold", "Invoice is addressed to another company",
                            f"Billed to {ex.get('bill_to_name') or 'another entity'} (GSTIN {bt}), not {buyer['name']} ({buyer['gstin']}). "
                            "GST input credit can only be claimed on an invoice that names our GSTIN.")
            else:
                st.details.append(f"Billed to our GSTIN {bt}")
        elif buyer["gstin"] in (self.doc.get("text") or ""):
            st.details.append(f"Our GSTIN {buyer['gstin']} appears on the invoice")
        else:
            st.details.append("Bill-to GSTIN not captured from the invoice")
        foreign = self.currency != "INR" or not v.get("gstin")
        labels = " ".join(t["label"].upper() for t in ex.get("tax_lines") or [])
        tax_total = ex.get("tax_total") or 0
        if foreign:
            if tax_total:
                self.reason("tax", "TAX_AMOUNT_MISMATCH", "hold", "Foreign vendor charged tax", f"{self.m(tax_total)} tax on an import of services.")
            self.reason("tax", "RCM_APPLICABLE_FLAG_TAX_TEAM", "info", "Reverse charge applies",
                        "Foreign vendor, so no GST on the invoice. Northpeak pays IGST under reverse charge: flagged for the tax team, not a blocker.")
            st.summary = "No GST on invoice: reverse charge, flagged for tax team"
            return
        vstate = (ex.get("vendor_gstin") or v["gstin"])[:2]
        pos = bt[:2] if bt else buyer["state_code"]
        intra = vstate == pos
        expected_type = "CGST + SGST" if intra else "IGST"
        st.details.append(f"Vendor state {vstate}, place of supply {pos}: {'intra' if intra else 'inter'}-state supply, so {expected_type}")
        if (intra and "IGST" in labels) or (not intra and ("CGST" in labels or "SGST" in labels)):
            self.reason("tax", "WRONG_TAX_TYPE", "hold", "Wrong type of GST", f"Expected {expected_type}; invoice shows {labels or 'no tax lines'}.")
        expected = 0.0
        for row in self.lines:
            if row.get("sku"):
                pl = next(l for l in self.md.lines(row["po"]) if l["sku"] == row["sku"])
                expected += round(abs(row["qty"]) * row["unit_price_excl"] * pl["gst_rate_pct"] / 100, 2)
        tol = self.rules["tax_checks"]["tax_amount_tolerance_abs"]
        if self.lines and abs(expected - tax_total) > max(tol, 0.01 * len(self.lines)):
            self.reason("tax", "TAX_AMOUNT_MISMATCH", "hold", "GST amount is wrong", f"Expected {self.m(expected)} at the PO's GST rates; invoice charges {self.m(tax_total)}.")
        elif self.lines:
            st.details.append(f"GST recomputed at PO rates: {self.m(expected)}; invoice: {self.m(tax_total)}")
        st.summary = (f"{expected_type} of {self.m(tax_total)} is correct" + (" and billed to our GSTIN" if bt == buyer["gstin"] else "")
                      if not self.blocked("tax") else
                      "Addressed to another company's GSTIN" if any(r.code == "BILL_TO_MISMATCH" for r in self.reasons) else "GST needs correction")

    # ------------------------------------------------------------ 8. policy
    def s_policy(self, st):
        ex, v = self.ex, self.vendor
        fx = self.rules["approval_limits"]["usd_conversion_rate_for_limits"] if self.currency == "USD" else 1
        total = ex.get("total_amount") or 0
        self.total_inr = total * fx
        terms = int(v["payment_terms_days"])
        inv_d = parse_date(ex.get("invoice_date")) or self.today
        self.due = inv_d + timedelta(days=terms)
        if self.is_credit:
            st.summary = f"Credit of {self.m(total)} reduces what we owe {v['legal_name']}"
            st.details.append("Credit notes reduce the payable, so approval limits and TDS don't apply")
            st.status = self._status_from_reasons("policy", "pass")
            return
        lim = self.rules["approval_limits"]["auto_approve_max_inr"]
        conv = f" (≈ {money(self.total_inr)} at {fx:g})" if fx != 1 else ""
        if self.total_inr > lim:
            self.reason("policy", "ABOVE_AUTO_APPROVAL_LIMIT", "hold", "Above the auto-approval limit",
                        f"{self.m(total)}{conv} is above {money(lim, dec=0)}. Policy requires Finance Controller sign-off even when every check passes.")
            st.summary = f"{self.m(total)}{conv} needs Finance Controller sign-off"
        else:
            st.summary = f"{self.m(total)}{conv} is within the {money(lim, dec=0)} auto-approval limit"
        # payment terms: always ours
        inv_due = parse_date(ex.get("due_date"))
        if inv_due and (self.due - inv_due).days > 2:
            self.reason("policy", "PAYMENT_TERMS_DIFFER", "warn", "Vendor asks to be paid earlier than agreed",
                        f"Invoice says due {nice_date(inv_due)}" + (f" (“{ex.get('payment_terms_text')}”)" if ex.get("payment_terms_text") else "") +
                        f"; our agreed terms with {v['legal_name']} are Net {terms}, so payment is scheduled for {nice_date(self.due)}.")
        st.details.append(f"Payment terms Net {terms} (vendor master); payment due {nice_date(self.due)}")
        # TDS
        sec, rate = (v.get("tds_section") or "").strip(), str(v.get("tds_rate_pct") or "").strip()
        if sec == "194C" and rate:
            base = ex.get("taxable_total") or 0
            self.tds = round(base * float(rate) / 100)
            self.reason("policy", "TDS_DEDUCT", "info", f"Deduct TDS under section 194C at {float(rate):g}%",
                        f"{float(rate):g}% of the taxable value {self.m(base)} = {self.m(self.tds)} is withheld and paid to the government. "
                        f"Net payable to the vendor: {self.m(total - self.tds)}.")
            st.details.append(f"TDS 194C @ {float(rate):g}%: {self.m(self.tds)}; net payable {self.m(total - self.tds)}")
        elif sec == "195":
            self.reason("policy", "TDS_195_REVIEW", "info", "Withholding on a foreign payment",
                        "Payments to non-residents fall under section 195; the tax team confirms the withholding rate before payment.")
        st.status = self._status_from_reasons("policy", "pass")

    # ------------------------------------------------------------ 9. decision
    def s_decision(self, st):
        if not self.po_numbers and self.ex and self.stopped != "extract":
            pn = norm_po(self.ex.get("po_reference"))
            if pn and self.md.po(pn):
                self.po_numbers, self.po_how = [pn], "printed (not checked)"
        sev = max([SEVERITY[r.severity] for r in self.reasons] + [0])
        self.decision = {3: "REJECT", 2: "HOLD"}.get(sev, "APPROVE")
        blockers = [r for r in self.reasons if r.severity in ("reject", "hold")]
        if self.decision == "APPROVE":
            notes = [r for r in self.reasons if r.severity == "warn"]
            if self.is_credit:
                released = ", ".join("{:,.0f} × {}".format(-l["qty"], l["sku"]) for l in self.lines if l.get("sku"))
                self.reasons.append(Reason("CREDIT_NOTE_APPLIED", "info", "Credit note applied",
                                           f"Reduces what we owe {self.vendor['legal_name']} by {self.m(self.ex.get('total_amount'))} and releases "
                                           + released + " of PO quantity.", "", "decision"))
                self.headline = f"Credit note applied: {self.m(self.ex.get('total_amount'))} off the next payment"
            else:
                self.headline = f"Approved for the payment run on {nice_date(self.due)}" + (" (with a note)" if notes else "")
        elif self.decision == "HOLD":
            self.headline = blockers[0].title if len(blockers) == 1 else f"{blockers[0].title} (+{len(blockers) - 1} more)"
        else:
            self.headline = next(r for r in self.reasons if r.severity == "reject").title
        # routing
        self.assignee = None
        if self.decision == "HOLD":
            owner = next((OWNERS.get(next((k for k in OWNERS if r.code.startswith(k)), ""), None) for r in blockers
                          if any(r.code.startswith(k) for k in OWNERS)), None) or "AP team"
            if owner == "requester":
                po = self.md.po(self.po_numbers[0]) if self.po_numbers else None
                owner = f"{po['requester']} (PO owner)" if po else "Procurement"
            self.assignee = owner
            self.log("decision", f"Routed to {owner}")
        st.summary = self.headline if self.decision == "APPROVE" else {"HOLD": "Needs Attention", "REJECT": "Rejected"}[self.decision] + f": {self.headline}"
        if self.assignee:
            st.details.append(f"Routed to: {self.assignee}")
        st.status = {"APPROVE": "pass", "HOLD": "hold", "REJECT": "reject"}[self.decision]
        self.log("decision", st.summary)
        self.email_draft = self._vendor_email()

    # ------------------------------------------------------------ outputs
    def _vendor_email(self):
        codes = {r.code for r in self.reasons if r.severity in ("hold", "reject")}
        if not any(_needs_vendor(c) for c in codes):
            return None
        ex = self.ex or {}
        to = (self.vendor or {}).get("email") or self.email.get("from_email") or ""
        ref = ex.get("invoice_number") or f"your invoice dated {nice_date(ex.get('invoice_date'))}"
        asks = [f"- {r.title}: {r.detail}" for r in self.reasons if r.severity in ("hold", "reject") and _needs_vendor(r.code)]
        body = (f"Hello {(self.vendor or {}).get('legal_name', ex.get('vendor_name') or '')} team,\n\n"
                f"Thank you for {('document ' + ex['invoice_number']) if ex.get('invoice_number') else 'your invoice'} "
                f"for {self.m(ex.get('total_amount'))}. We can't process it yet:\n\n" + "\n".join(asks) +
                "\n\nPlease reply with a corrected invoice or the missing information, quoting the reference above.\n\n"
                f"Regards,\nAccounts Payable, {self.md.buyer['name']}\n{self.md.buyer['ap_email']}")
        return {"to": to, "subject": f"Re: {ref} – action needed", "body": body}

    def result(self):
        ex = self.ex or {}
        return dict(
            id=self.id, created_at=self.started.isoformat(timespec="seconds"), filename=self.filename,
            sender=self.email.get("from_email"), vendor_id=(self.vendor or {}).get("vendor_id"),
            vendor_name=(self.vendor or {}).get("legal_name") or ex.get("vendor_name"),
            invoice_number=ex.get("invoice_number"), invoice_date=ex.get("invoice_date"), currency=self.currency,
            total=ex.get("total_amount"), total_inr=getattr(self, "total_inr", ex.get("total_amount")),
            po_number=self.po_number, po_how=self.po_how, decision=getattr(self, "decision", "REJECT"),
            headline=getattr(self, "headline", ""), reason_codes="|".join(r.code for r in self.reasons),
            duration_ms=int((datetime.now() - self.started).total_seconds() * 1000),
            extraction_mode=self.ex_meta.get("provider"), model=self.ex_meta.get("model"),
            payload=dict(stages=[asdict(s) for s in self.stages], reasons=[asdict(r) for r in self.reasons], extraction=ex,
                         extraction_meta=self.ex_meta, lines=self.lines, candidates=self.candidates,
                         doc={k: v for k, v in self.doc.items() if k != "text"},
                         audit=self.audit, email=self.email, vendor_email=getattr(self, "email_draft", None),
                         approvable_excl_tax=getattr(self, "approvable_excl_tax", None),
                         due_date=str(getattr(self, "due", "")) or None, assignee=getattr(self, "assignee", None),
                         tds=self.tds, net_payable=(ex.get("total_amount") or 0) - (self.tds or 0) if self.tds else None,
                         document_type=ex.get("document_type", "invoice"), po_numbers=self.po_numbers),
        )
