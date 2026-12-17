"""Server-side rendering of a document to HTML (live preview, print view, PDF)."""
import base64
import os
import time
from decimal import ROUND_HALF_UP, Decimal

from flask import current_app
from jinja2 import select_autoescape
from jinja2.sandbox import SandboxedEnvironment
from markupsafe import Markup, escape

from . import templates as tpl


# ── calculators (manifest "calculator": totals_with_vat | none) ─────────
def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def totals_with_vat(d: dict) -> dict:
    sub = sum(_num(i.get("unit_price")) * _num(i.get("qty")) for i in d.get("items", []) if not i.get("is_free"))
    rate = _num(d.get("vat_rate"))
    vat = sub * rate / 100
    total = sub + vat
    paid = _num(d.get("amount_paid"))
    label = ("%f" % rate).rstrip("0").rstrip(".") or "0"
    return dict(subtotal=sub, vat_rate=rate, vat_rate_label=label, vat_amount=vat, total=total,
                amount_paid=paid, balance=total - paid)


def calc_none(d):
    return dict(subtotal=0, vat_rate=0, vat_rate_label="0", vat_amount=0, total=0, amount_paid=0, balance=0)


CALCULATORS = {"totals_with_vat": totals_with_vat, "none": calc_none}


def money_str(val, sym="") -> str:
    q = Decimal(repr(float(val))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = f"{q:,.2f}".replace(",", " ")
    return f"{sym} {s}" if sym != "" else s


def _env():
    env = SandboxedEnvironment(autoescape=select_autoescape(["html"], default=True, default_for_string=True))
    env.filters["nl2br"] = lambda s: Markup(str(escape(s if s is not None else "")).replace("\r\n", "\n").replace("\n", "<br>"))

    def money(v, sym=""):
        if v in ("", None):
            return ""
        try:
            return money_str(v, sym)
        except Exception:
            return str(v)
    env.filters["money"] = money
    return env


_ENV = None


def _logo() -> str:
    p = os.path.join(current_app.config["ROOT"], "storage", "logo.png")
    if os.path.isfile(p):
        with open(p, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode()
    return ""


def normalise(d: dict) -> dict:
    d = dict(d or {})
    for k in ("issuer", "customer", "bank"):
        d[k] = dict(d[k]) if isinstance(d.get(k), dict) else {}
    d["items"] = [i for i in (d.get("items") or []) if isinstance(i, dict)]
    d["type"] = str(d.get("type") or "INVOICE")
    return d


def service_label(d) -> str:
    s = d.get("service_date_start") or d.get("service_date") or ""
    e = d.get("service_date_end") or ""
    if s and e:
        return f"{s} – {e}"
    if s:
        return s
    if e:
        return f"Until {e}"
    return ""


def render_body(doc: dict) -> str:
    global _ENV
    if _ENV is None:
        _ENV = _env()
    d = normalise(doc)
    tid = tpl.id_for_type(d["type"])
    manifest = tpl.get(tid) or {}
    f = {**tpl.DEFAULT_FEATURES, **manifest.get("features", {})}
    calc = CALCULATORS.get(manifest.get("calculator", "totals_with_vat"), totals_with_vat)
    sym = str(d.get("currency_symbol") or "€")
    t = calc(d)
    rows = []
    for it in d["items"]:
        free = bool(it.get("is_free"))
        up, qty = _num(it.get("unit_price")), _num(it.get("qty"))
        rows.append({**it, "qty": it.get("qty", ""),
                     "unit_disp": "offert" if free else money_str(up, sym),
                     "amount_disp": "offert" if free else money_str(up * qty, sym)})
    c = d["customer"]
    parts = [c["contact"]] if c.get("contact") else []
    if c.get("phone"):
        parts.append("TEL: " + str(c["phone"]))
    if c.get("vat"):
        parts.append("VAT: " + str(c["vat"]))
    extra = []
    if d.get("quote_ref"): extra.append(("Quote:", d["quote_ref"]))
    if d.get("po_number"): extra.append(("PO:", d["po_number"]))
    if d.get("due_date"): extra.append(("Due Date:", d["due_date"]))
    svc = service_label(d)
    if svc: extra.append(("Service Date:", svc))
    if d.get("tracking"): extra.append(("Tracking:", d["tracking"]))
    bank = d["bank"]
    bank_rows = [(k, l, bank[k]) for k, l in (("beneficiary", "Beneficiary"), ("bank_name", "Bank name"),
                 ("bank_address", "Bank address"), ("iban", "IBAN"), ("bic", "BIC / SWIFT")) if bank.get(k)]
    source = tpl.read_text(tid, "template.html")
    if source is None:
        raise RuntimeError("templates/_base/document.html is missing")
    return _ENV.from_string(source).render(d=d, f=f, t=t, sym=sym, rows=rows, extra_rows=extra,
                                           contact_line=" — ".join(str(p) for p in parts),
                                           bank_rows=bank_rows, logo=_logo())


def css_for(doc_type: str) -> str:
    tid = tpl.id_for_type(doc_type)
    base = tpl.read_text("_base", "style.css", fallback_base=False) or ""
    own = tpl.read_text(tid, "style.css", fallback_base=False) if tid != "_base" else ""
    return base + ("\n" + own if own else "")


def render_page(doc: dict, *, preview_bg=True) -> str:
    """Full HTML document (preview iframe srcdoc, print view and PDF source)."""
    d = normalise(doc)
    title = escape(f"{d['type']} {d.get('number', '')}".strip())
    bg = "body{background:#ececec;margin:0}.page{margin:24px auto}@media print{body{background:#fff}.page{margin:0;box-shadow:none}}" if preview_bg else "body{margin:0}.page{box-shadow:none;padding:0;width:194mm;min-height:281mm}@page{size:A4;margin:8mm}"
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>'
            f"<style>{css_for(d['type'])}\n{bg}</style></head><body>{render_body(d)}</body></html>")


# ── PDF (headless Chromium via Playwright) ──────────────────
_PDF_TTL = 60          # seconds to remember the "is Chromium usable?" probe
_pdf_probe = {"at": None, "ok": False}
_PDF_TIMEOUT_MS = 30_000


def _chromium_ready() -> bool:
    """True if Playwright is importable AND its Chromium build is installed."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return os.path.exists(p.chromium.executable_path)
    except Exception:
        return False


def pdf_available() -> bool:
    mode = str(current_app.config.get("PDF_ENABLED", "auto")).lower()
    if mode in ("false", "0"):
        return False
    # Starting the Playwright driver is not free and this is called on every
    # session/capabilities request, so remember the answer briefly.
    now = time.monotonic()
    if _pdf_probe["at"] is None or now - _pdf_probe["at"] > _PDF_TTL:
        _pdf_probe.update(at=now, ok=_chromium_ready())
    return _pdf_probe["ok"]


def _block_network(route):
    """The page is fully self-contained (inline CSS, base64 logo). Refuse every
    other request so document content can never make the server fetch URLs."""
    if route.request.url.startswith(("data:", "about:", "blob:")):
        route.continue_()
    else:
        route.abort()


def render_pdf(doc: dict) -> bytes:
    """Render a document to PDF bytes with headless Chromium."""
    from playwright.sync_api import sync_playwright
    html = render_page(doc, preview_bg=False)
    args = ["--no-sandbox"] if current_app.config.get("PDF_NO_SANDBOX") else []
    with sync_playwright() as p:
        browser = p.chromium.launch(args=args)
        try:
            page = browser.new_page()
            page.set_default_timeout(_PDF_TIMEOUT_MS)
            page.route("**/*", _block_network)
            # Inline HTML: the CSS is embedded and the logo is a data: URI, so
            # "load" is enough (no network to wait for).
            page.set_content(html, wait_until="load")
            page.evaluate("document.fonts.ready")
            return page.pdf(
                format="A4",
                prefer_css_page_size=True,   # honour the @page rule injected by render_page(preview_bg=False)
                print_background=True,       # table headers, notes block, etc.
                margin={"top": "8mm", "bottom": "8mm", "left": "8mm", "right": "8mm"},  # same 8mm as .page padding, but on every page
            )
        finally:
            browser.close()
