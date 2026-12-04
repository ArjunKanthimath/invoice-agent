"""Loads the 'company brain': vendors, POs, receipts, history, rules. Read-only CSV/JSON + approved runs from the store."""
import json
from dataclasses import dataclass, field

import pandas as pd

from .util import MASTER


@dataclass
class MasterData:
    buyer: dict
    rules: dict
    vendors: pd.DataFrame
    pos: pd.DataFrame
    po_lines: pd.DataFrame
    grns: pd.DataFrame
    history_csv: pd.DataFrame
    extra_history: list = field(default_factory=list)   # approved runs from the app

    # ----------------------------------------------------------- vendors
    def vendor(self, vid):
        r = self.vendors[self.vendors.vendor_id == vid]
        return r.iloc[0].to_dict() if len(r) else None

    # ----------------------------------------------------------- history
    def history(self):
        """All invoices that count as billed: CSV (APPROVED/PAID) + approved app runs."""
        rows = []
        for _, h in self.history_csv.iterrows():
            rows.append(dict(source="history", ref=h.invoice_id, vendor_id=h.vendor_id, invoice_number=h.invoice_number,
                             invoice_date=h.invoice_date, po_number=h.po_number, total=float(h.total_amount),
                             currency=h.currency, status=h.status,
                             lines=json.loads(h.line_items) if isinstance(h.line_items, str) else []))
        rows.extend(self.extra_history)
        return rows

    def billed_history(self):
        return [h for h in self.history() if h["status"] in ("APPROVED", "PAID")]

    def qty_billed(self, po, sku):
        """Net quantity invoiced on a PO line (credit notes count negative); lines may carry their own PO (multi-PO invoices)."""
        return sum(l["qty"] for h in self.billed_history() for l in h["lines"]
                   if l["sku"] == sku and (l.get("po") or h["po_number"]) == po)

    def qty_received(self, po, sku):
        g = self.grns[(self.grns.po_number == po) & (self.grns.sku == sku)]
        return float(g.qty_received.sum()) if len(g) else 0.0

    # ----------------------------------------------------------- POs
    def po(self, pn):
        r = self.pos[self.pos.po_number == pn]
        return r.iloc[0].to_dict() if len(r) else None

    def lines(self, pn):
        return [r.to_dict() for _, r in self.po_lines[self.po_lines.po_number == pn].sort_values("line_no").iterrows()]

    def po_is_open(self, pn):
        return any(self.qty_billed(pn, l["sku"]) < l["qty_ordered"] for l in self.lines(pn))


def load(extra_history=None) -> MasterData:
    return MasterData(
        buyer=json.load(open(MASTER / "buyer.json")),
        rules=json.load(open(MASTER / "rules.json")),
        vendors=pd.read_csv(MASTER / "vendors.csv", dtype=str, keep_default_na=False).assign(
            payment_terms_days=lambda d: d.payment_terms_days.astype(int)),
        pos=pd.read_csv(MASTER / "purchase_orders.csv", keep_default_na=False),
        po_lines=pd.read_csv(MASTER / "po_lines.csv", keep_default_na=False),
        grns=pd.read_csv(MASTER / "goods_receipts.csv"),
        history_csv=pd.read_csv(MASTER / "invoice_history.csv", dtype={"invoice_number": str}, keep_default_na=False),
        extra_history=extra_history or [],
    )
