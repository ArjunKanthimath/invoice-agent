"""Small helpers: paths, normalisers, money formatting."""
import hashlib
import re
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MASTER = DATA / "master_data"
INBOX = DATA / "inbox"
ANSWER_KEY = DATA / "answer_key"
RUNTIME = DATA / "runtime"          # sqlite db, extraction cache, uploaded files
RUNTIME.mkdir(parents=True, exist_ok=True)
(RUNTIME / "cache").mkdir(exist_ok=True)
(RUNTIME / "files").mkdir(exist_ok=True)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def norm_invoice_no(s):
    """'KIT/2026/1042' and 'KIT-2026-1042' -> 'KIT20261042'."""
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def norm_po(s):
    """'PO/2026/0103', '2026/0112', 'PO20260105', 'P.O. No. 2026-0112' -> 'PO-2026-0103'."""
    if not s:
        return None
    digits = re.sub(r"\D", "", s)
    m = re.search(r"(20\d{2})(\d{4})$", digits)
    return f"PO-{m.group(1)}-{m.group(2)}" if m else None


def norm_bank(s):
    s = (s or "").upper().replace("SWIFT", "").replace("IFSC", "")
    return re.sub(r"[^A-Z0-9]", "", s)


CORP_WORDS = r"\b(pvt|private|ltd|limited|llp|inc|co|company|industries|the)\b"


def norm_name(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    s = re.sub(CORP_WORDS, " ", s)
    return " ".join(s.split())


def similarity(a, b):
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    jac = len(ta & tb) / len(ta | tb)
    return max(jac, SequenceMatcher(None, a, b).ratio())


GSTIN_CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_valid(g):
    g = (g or "").strip().upper()
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]", g):
        return False
    s = 0
    for i, c in enumerate(g[:14]):
        p = GSTIN_CH.index(c) * (2 if i % 2 else 1)
        s += p // 36 + p % 36
    return GSTIN_CH[(36 - s % 36) % 36] == g[14]


def parse_date(s):
    if not s:
        return None
    if isinstance(s, date):
        return s
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d-%b-%Y", "%B %d, %Y", "%d/%m/%y"):
        try:
            return datetime.strptime(str(s).strip(), fmt).date()
        except ValueError:
            pass
    return None


def inr(x, dec=2, symbol=True):
    """Indian digit grouping: 1,23,45,678.00"""
    if x is None or (isinstance(x, float) and x != x):
        return "—"
    neg = x < 0
    x = abs(float(x))
    s = f"{x:.{dec}f}"
    ip, _, fp = s.partition(".")
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts) + "," + tail
    out = ip + ("." + fp if dec else "")
    return ("-" if neg else "") + ("₹" if symbol else "") + out


def money(x, currency="INR", dec=2):
    if x is None or (isinstance(x, float) and x != x):
        return "—"
    currency = currency if isinstance(currency, str) and currency else "INR"
    if currency == "INR":
        return inr(x, dec)
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, currency + " ")
    return f"{'-' if x < 0 else ''}{sym}{abs(float(x)):,.{dec}f}"


def nice_date(d):
    d = parse_date(d) if not isinstance(d, date) else d
    return d.strftime("%-d %b %Y") if d else "—"
