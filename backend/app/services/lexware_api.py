"""Lexware Office (Public API, api.lexware.io) — NUR LESEN, für die KI-Werkzeuge am MCP-Endpunkt.

Lexware ist bis 31.12.2026 die führende Buchhaltung, danach das Archiv 2020–2026. Assistenten sollen dort Belege finden,
Positionen und Zahlungsstand sehen und den Text des Beleg-PDFs lesen können, ohne dass der Schlüssel je an sie geht.

Sicherheit:
- Der API-Schlüssel steht nur in der .env des Servers (`LEXWARE_API_KEY`). Ohne ihn ist alles aus.
- Der Schlüssel hat in Lexware auch Schreibrechte. Dieser Client kann deshalb ausschließlich GET, und nur auf die Pfade in
  `_ERLAUBT` — es gibt keine Funktion, die eine andere Methode schickt.
- Der Schlüssel gehört zu EINEM Lexware-Konto, Tab ist aber mehrbenutzerfähig: Nur die Inhaber aus `LEXWARE_EMAILS` (leer =
  die Admins aus `ALLOWED_EMAILS`) sehen die Werkzeuge.
- Lexware erlaubt 2 Anfragen je Sekunde: Abstand zwischen zwei Anfragen, bei 429 kurz warten und erneut versuchen.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import tempfile
import threading
import time

import httpx

from ..config import settings

log = logging.getLogger("tab.lexware")

ABSTAND_S = 0.55               # ≤ 2 Anfragen/Sekunde
MAX_DATEI_BYTES = 20 * 1024 * 1024
MAX_TEXT = 30_000

# Belegarten der voucherlist und wo ihr Detail liegt (Pfad unter /v1).
BELEGARTEN = {
    "invoice": "invoices", "creditnote": "credit-notes", "downpaymentinvoice": "down-payment-invoices",
    "quotation": "quotations", "orderconfirmation": "order-confirmations", "deliverynote": "delivery-notes",
    "dunning": "dunnings",
    "purchaseinvoice": "vouchers", "purchasecreditnote": "vouchers", "salesinvoice": "vouchers", "salescreditnote": "vouchers",
}
STANDARD_ARTEN = ["invoice", "creditnote", "downpaymentinvoice", "salesinvoice", "salescreditnote", "purchaseinvoice", "purchasecreditnote"]
STATUS = {"draft", "open", "paid", "paidoff", "voided", "transferred", "sepadebit", "overdue", "accepted", "rejected", "unchecked", "any"}

_UUID = r"[0-9a-fA-F-]{36}"
_ERLAUBT = [re.compile(p) for p in (
    r"^/v1/voucherlist$",
    rf"^/v1/(vouchers|invoices|credit-notes|down-payment-invoices|quotations|order-confirmations|delivery-notes|dunnings)/{_UUID}$",
    rf"^/v1/(invoices|credit-notes|down-payment-invoices|quotations|order-confirmations|delivery-notes|dunnings)/{_UUID}/document$",
    rf"^/v1/payments/{_UUID}$",
    rf"^/v1/contacts/{_UUID}$",
    rf"^/v1/files/{_UUID}$",
    r"^/v1/posting-categories$",
)]


class LexwareFehler(Exception):
    pass


def konfiguriert() -> bool:
    return bool(settings.LEXWARE_API_KEY.strip())


def berechtigt(email: str) -> bool:
    """Darf dieser Tab-Inhaber auf das Lexware-Konto des Servers zugreifen?"""
    if not konfiguriert():
        return False
    erlaubt = [e.strip().lower() for e in settings.LEXWARE_EMAILS.split(",") if e.strip()] or settings.allowed_emails_list
    return (email or "").strip().lower() in erlaubt


# ── HTTP (nur GET) ──────────────────────────────────────────────────────────

_lock = threading.Lock()
_letzte = 0.0


def _get(pfad: str, params: dict | None = None, roh: bool = False):
    if not any(p.match(pfad) for p in _ERLAUBT):
        raise LexwareFehler("Diese Lexware-Abfrage ist nicht freigegeben.")
    if not konfiguriert():
        raise LexwareFehler("Lexware ist auf diesem Server nicht eingerichtet.")
    global _letzte
    kopf = {"Authorization": f"Bearer {settings.LEXWARE_API_KEY.strip()}", "Accept": "*/*" if roh else "application/json"}
    for versuch in range(4):
        with _lock:  # Abstand über alle Threads, Lexware zählt je Schlüssel
            warten = _letzte + ABSTAND_S - time.monotonic()
            if warten > 0:
                time.sleep(warten)
            _letzte = time.monotonic()
        try:
            r = httpx.get(settings.LEXWARE_API_URL.rstrip("/") + pfad, params=params, headers=kopf, timeout=30)
        except httpx.HTTPError as e:
            log.warning("Lexware nicht erreichbar: %s", e)
            raise LexwareFehler("Lexware ist gerade nicht erreichbar.")
        if r.status_code == 429 and versuch < 3:
            time.sleep(1.0 + versuch)
            continue
        if r.status_code == 404:
            raise LexwareFehler("Nicht gefunden.")
        if r.status_code in (401, 403):
            log.warning("Lexware lehnt den Schlüssel ab (%s)", r.status_code)
            raise LexwareFehler("Lexware lehnt den Zugang ab — der API-Schlüssel auf dem Server ist ungültig oder abgelaufen.")
        if r.status_code >= 400:
            log.warning("Lexware %s %s: %s", r.status_code, pfad, r.text[:300])
            raise LexwareFehler(f"Lexware meldet einen Fehler ({r.status_code}).")
        if roh:
            if len(r.content) > MAX_DATEI_BYTES:
                raise LexwareFehler("Die Datei ist zu groß.")
            return r.content, r.headers.get("content-type", "")
        return r.json()
    raise LexwareFehler("Lexware bremst gerade (zu viele Anfragen) — bitte kurz warten.")


# ── Hilfen ──────────────────────────────────────────────────────────────────

def _tag(s: str | None) -> str | None:
    return s[:10] if s else None


def _datum(s: str | None, name: str) -> str | None:
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10]).isoformat()
    except ValueError:
        raise LexwareFehler(f"„{name}“ muss ein Datum JJJJ-MM-TT sein.")


def _id(s) -> str:
    s = str(s or "").strip()
    if not re.fullmatch(_UUID, s):
        raise LexwareFehler("Die Lexware-ID hat nicht das richtige Format (UUID aus lexware_belege_suchen).")
    return s.lower()


_kat_cache: tuple[float, dict] | None = None


def _kategorien() -> dict:
    """Buchungskategorien (ID → Name), 12 h im Speicher."""
    global _kat_cache
    if _kat_cache and _kat_cache[0] > time.time():
        return _kat_cache[1]
    try:
        daten = {k["id"]: k.get("name") for k in _get("/v1/posting-categories")}
    except LexwareFehler:
        return {}
    _kat_cache = (time.time() + 12 * 3600, daten)
    return daten


def _kontaktname(kontakt_id: str) -> str | None:
    try:
        k = _get(f"/v1/contacts/{_id(kontakt_id)}")
    except LexwareFehler:
        return None
    if k.get("company"):
        return k["company"].get("name")
    p = k.get("person") or {}
    return " ".join(x for x in (p.get("firstName"), p.get("lastName")) if x) or None


# ── Abfragen ────────────────────────────────────────────────────────────────

def belege_suchen(arten: list[str] | None = None, status: str | None = None, von: str | None = None, bis: str | None = None,
                  kontakt: str | None = None, nummer: str | None = None, seite: int = 0, anzahl: int = 50) -> dict:
    arten = [a.strip().lower() for a in (arten or []) if str(a).strip()] or STANDARD_ARTEN
    falsch = [a for a in arten if a not in BELEGARTEN]
    if falsch:
        raise LexwareFehler(f"Unbekannte Belegart: {', '.join(falsch)}. Möglich: {', '.join(BELEGARTEN)}.")
    status = (status or "any").strip().lower()
    if status not in STATUS:
        raise LexwareFehler(f"Unbekannter Status „{status}“. Möglich: {', '.join(sorted(STATUS))}.")
    params = {"voucherType": ",".join(arten), "voucherStatus": status, "page": max(int(seite), 0), "size": min(max(int(anzahl), 1), 250)}
    if von := _datum(von, "von"):
        params["voucherDateFrom"] = von
    if bis := _datum(bis, "bis"):
        params["voucherDateTo"] = bis
    if kontakt and kontakt.strip():
        params["contactName"] = kontakt.strip()[:100]
    if nummer and nummer.strip():
        params["voucherNumber"] = nummer.strip()[:60]
    d = _get("/v1/voucherlist", params)
    return {
        "seite": d.get("number"), "seiten": d.get("totalPages"), "anzahl_gesamt": d.get("totalElements"),
        "belege": [
            {"id": b["id"], "art": b.get("voucherType"), "nummer": b.get("voucherNumber"), "datum": _tag(b.get("voucherDate")),
             "faellig": _tag(b.get("dueDate")), "kontakt": b.get("contactName"), "status": b.get("voucherStatus"),
             "betrag": b.get("totalAmount"), "offen": b.get("openAmount"), "waehrung": b.get("currency"), "archiviert": b.get("archived")}
            for b in d.get("content", [])
        ],
    }


def _beleg_roh(beleg_id: str, art: str | None) -> tuple[str, dict]:
    """(Pfad-Ressource, Rohdaten). Ohne Art: erst Buchhaltungsbelege, dann die Rechnungsarten durchprobieren."""
    if art:
        art = art.strip().lower()
        if art not in BELEGARTEN:
            raise LexwareFehler(f"Unbekannte Belegart „{art}“.")
        res = BELEGARTEN[art]
        return res, _get(f"/v1/{res}/{beleg_id}")
    for res in ("vouchers", "invoices", "credit-notes", "down-payment-invoices"):
        try:
            return res, _get(f"/v1/{res}/{beleg_id}")
        except LexwareFehler as e:
            if str(e) != "Nicht gefunden.":
                raise
    raise LexwareFehler("Beleg nicht gefunden. Gib die Belegart aus lexware_belege_suchen mit an.")


def beleg(beleg_id: str, art: str | None = None) -> dict:
    beleg_id = _id(beleg_id)
    res, d = _beleg_roh(beleg_id, art)
    if res == "vouchers":  # Buchhaltungsbeleg (Eingangs-/Ausgangsbeleg, erfasst)
        kat = _kategorien()
        kontakt = d.get("contactName")
        if not kontakt and d.get("contactId"):
            kontakt = _kontaktname(d["contactId"])
        return {
            "id": d["id"], "art": d.get("type"), "nummer": d.get("voucherNumber"), "datum": _tag(d.get("voucherDate")),
            "faellig": _tag(d.get("dueDate")), "status": d.get("voucherStatus"), "steuerart": d.get("taxType"),
            "brutto": d.get("totalGrossAmount"), "steuer": d.get("totalTaxAmount"), "kontakt_id": d.get("contactId"),
            "kontakt": kontakt, "bemerkung": d.get("remark"), "anzahl_dateien": len(d.get("files") or []),
            "positionen": [
                {"betrag": p.get("amount"), "steuer": p.get("taxAmount"), "steuersatz": p.get("taxRatePercent"),
                 "kategorie": kat.get(p.get("categoryId"), p.get("categoryId"))}
                for p in d.get("voucherItems") or []
            ],
            "angelegt": _tag(d.get("createdDate")), "geaendert": _tag(d.get("updatedDate")),
        }
    preis = d.get("totalPrice") or {}
    adr = d.get("address") or {}
    return {
        "id": d["id"], "art": res, "titel": d.get("title"), "nummer": d.get("voucherNumber"), "datum": _tag(d.get("voucherDate")),
        "faellig": _tag(d.get("dueDate")), "status": d.get("voucherStatus"), "archiviert": d.get("archived"),
        "empfaenger": {k: adr.get(k) for k in ("name", "supplement", "street", "zip", "city", "countryCode") if adr.get(k)},
        "leistungsdatum": _tag((d.get("shippingConditions") or {}).get("shippingDate")),
        "steuerart": (d.get("taxConditions") or {}).get("taxType"),
        "steuerhinweis": (d.get("taxConditions") or {}).get("taxTypeNote") or None,
        "zahlungsbedingung": (d.get("paymentConditions") or {}).get("paymentTermLabel"),
        "netto": preis.get("totalNetAmount"), "steuer": preis.get("totalTaxAmount"), "brutto": preis.get("totalGrossAmount"),
        "waehrung": preis.get("currency"),
        "positionen": [
            {"name": p.get("name"), "beschreibung": p.get("description"), "menge": p.get("quantity"), "einheit": p.get("unitName"),
             "netto": (p.get("unitPrice") or {}).get("netAmount"), "brutto": (p.get("unitPrice") or {}).get("grossAmount"),
             "steuersatz": (p.get("unitPrice") or {}).get("taxRatePercentage"), "summe": p.get("lineItemAmount")}
            for p in d.get("lineItems") or []
        ],
        "einleitung": d.get("introduction"), "bemerkung": d.get("remark"),
        "bezug": [{"art": v.get("voucherType"), "nummer": v.get("voucherNumber"), "id": v.get("id")} for v in d.get("relatedVouchers") or []],
        "hat_pdf": bool((d.get("files") or {}).get("documentFileId")),
    }


def zahlungen(beleg_id: str) -> dict:
    d = _get(f"/v1/payments/{_id(beleg_id)}")
    return {
        "status": d.get("paymentStatus"), "belegstatus": d.get("voucherStatus"), "art": d.get("voucherType"),
        "offen": d.get("openAmount"), "waehrung": d.get("currency"), "bezahlt_am": _tag(d.get("paidDate")),
        "zahlungen": [
            {"art": p.get("paymentItemType"), "datum": _tag(p.get("postingDate")), "betrag": p.get("amount"), "waehrung": p.get("currency")}
            for p in d.get("paymentItems") or []
        ],
    }


def _datei_ids(beleg_id: str, art: str | None) -> list[str]:
    res, d = _beleg_roh(beleg_id, art)
    if res == "vouchers":
        return [str(f) for f in d.get("files") or []]
    fid = (d.get("files") or {}).get("documentFileId")
    if not fid:
        try:
            fid = _get(f"/v1/{res}/{beleg_id}/document").get("documentFileId")
        except LexwareFehler:
            fid = None
    return [fid] if fid else []


def _text(inhalt: bytes, typ: str) -> tuple[str, str]:
    """(Text, Quelle) aus PDF (Textebene, eingebettete E-Rechnung, sonst OCR) oder Bild (OCR)."""
    from . import beleg_extract

    ist_pdf = inhalt[:4] == b"%PDF" or "pdf" in typ
    endung = ".pdf" if ist_pdf else ".jpg" if "jpeg" in typ else ".png"
    fd, pfad = tempfile.mkstemp(suffix=endung)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(inhalt)
        if ist_pdf:
            import fitz

            with fitz.open(pfad) as doc:
                text = "\n".join(page.get_text() for page in doc)
            if len(text.strip()) >= 40:
                return text, "pdf-text"
            t, _xml, quelle = beleg_extract._text_aus_pdf(pfad)
            return t or "", quelle
        t, quelle = beleg_extract._text_aus_bild(pfad)
        return t or "", quelle
    finally:
        try:
            os.unlink(pfad)
        except OSError:
            pass


def beleg_text(beleg_id: str, art: str | None = None) -> dict:
    beleg_id = _id(beleg_id)
    ids = _datei_ids(beleg_id, art)
    if not ids:
        return {"dateien": [], "hinweis": "Zu diesem Beleg liegt in Lexware keine Datei."}
    out = []
    rest = MAX_TEXT
    for fid in ids[:5]:
        inhalt, typ = _get(f"/v1/files/{_id(fid)}", roh=True)
        text, quelle = _text(inhalt, typ)
        text = text.strip()
        gekuerzt = len(text) > rest
        eintrag = {"datei_id": fid, "typ": typ.split(";")[0], "quelle": quelle, "text": text[:rest], "gekuerzt": gekuerzt}
        if not text:
            eintrag["hinweis"] = "Kein Text lesbar (Foto ohne erkennbare Schrift oder Texterkennung nicht verfügbar)."
        out.append(eintrag)
        rest -= min(len(text), rest)
        if rest <= 0:
            break
    return {"dateien": out}
