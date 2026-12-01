"""KI-Assistenten (MCP, nur lesen) — Aufbau nach Haben, eigenständig umgesetzt.

Ein MCP-Server (Streamable HTTP, JSON-RPC 2.0) unter POST /api/mcp: Claude Code oder ein anderer Client fragt die
Buchhaltung ab (Kennzahlen, Summenblatt, Buchungen, Rechnungen, Anlagen, Fristen, Übersicht). Anmeldung nur per
Zugangs-Token (Authorization: Bearer …), das der Inhaber in den Einstellungen erzeugt; gespeichert ist nur der Hash.

Nur lesen, dreifach abgesichert: (1) es gibt nur lesende Werkzeuge, (2) die Datenbankverbindung steht auf
PRAGMA query_only — selbst ein Fehler im Code könnte nichts schreiben, (3) Tokens gelten nirgends sonst (kein Cookie, keine
andere Route akzeptiert sie), und Cookies gelten hier nicht. Die Mandantenprüfung läuft wie überall über check_gewerbe.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import secrets
import sqlite3
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..auth.deps import nur_inhaber
from ..config import settings
from ..db import _connect, get_db
from . import oauth
from ..services import lexware_api
from ..services.mahnwesen import effektive_faelligkeit
from . import vorschlaege
from . import abos, afa, belege, bilanz, buchungen, export, fristen, gewerbe, kategorien, meta, rechnungen, uebersicht, umsatzsteuer

router = APIRouter(prefix="/api", tags=["ki"])
log = logging.getLogger("tab.mcp")

PROTOKOLL_VERSIONEN = ["2025-06-18", "2025-03-26", "2024-11-05"]
MAX_TOKENS = 10
MAX_ZEICHEN = 60_000          # Antworten darüber werden gekürzt (und das gesagt)
ANFRAGEN_PRO_MINUTE = 120
TOKEN_PREFIX = "tabmcp_"

ANWEISUNG = (
    "Lesender Zugang zur Buchhaltung (vrwb_tab, Einnahmen-Überschuss-Rechnung; je Gewerbe und Jahr Kleinunternehmer § 19 UStG "
    "oder Regelbesteuerung — siehe gewerbe_liste.besteuerung_wechsel und kennzahlen.besteuerung). "
    "Beträge sind ganze Cent (…_cent), Brutto = Netto. Beginne mit gewerbe_liste, dann kennzahlen oder uebersicht. "
    "Kein Steuerrat — Zahlen nennen, nicht rechtlich bewerten. Es gibt keine schreibenden Werkzeuge."
)

ANWEISUNG_LEXWARE = (
    " Zusätzlich liest du Lexware Office (Werkzeuge lexware_…, nur lesen): bis 31.12.2026 die führende Buchhaltung, danach das Archiv "
    "2020–2026. Belegnummern immer aus Lexware übernehmen. Lexware-Beträge sind Euro, nicht Cent."
)

# ── Tokens verwalten (Inhaber, angemeldet) ──────────────────────────────────

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    vorschlaege: bool = False  # Stufe „Vorschläge machen“ (Änderungen nur als Vorschlag, der Inhaber bestätigt)


@router.get("/ki/tokens")
def tokens(user: dict = Depends(nur_inhaber), db: sqlite3.Connection = Depends(get_db)):
    return [
        {"id": r["id"], "name": r["name"], "created_at": r["created_at"], "letzte_nutzung": r["letzte_nutzung"], "vorschlaege": bool(r["vorschlaege"])}
        for r in db.execute("SELECT * FROM ki_token WHERE owner_email = ? ORDER BY created_at, id", (user["email"],))
    ]


@router.post("/ki/tokens", status_code=201)
def token_erzeugen(body: TokenIn, user: dict = Depends(nur_inhaber), db: sqlite3.Connection = Depends(get_db)):
    """Das Token steht nur in dieser Antwort."""
    if db.execute("SELECT COUNT(*) FROM ki_token WHERE owner_email = ?", (user["email"],)).fetchone()[0] >= MAX_TOKENS:
        raise HTTPException(400, f"Mehr als {MAX_TOKENS} Zugänge sind nicht möglich — entferne zuerst einen.")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    cur = db.execute(
        "INSERT INTO ki_token (owner_email, name, token_hash, vorschlaege) VALUES (?, ?, ?, ?)",
        (user["email"], body.name.strip(), _hash(token), 1 if body.vorschlaege else 0),
    )
    db.commit()
    return {"id": cur.lastrowid, "name": body.name.strip(), "token": token}


class StufeIn(BaseModel):
    vorschlaege: bool


@router.patch("/ki/tokens/{token_id}")
def token_stufe(token_id: int, body: StufeIn, user: dict = Depends(nur_inhaber), db: sqlite3.Connection = Depends(get_db)):
    cur = db.execute("UPDATE ki_token SET vorschlaege = ? WHERE id = ? AND owner_email = ?", (1 if body.vorschlaege else 0, token_id, user["email"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Zugang nicht gefunden.")
    db.commit()
    return {"id": token_id, "vorschlaege": body.vorschlaege}


@router.delete("/ki/tokens/{token_id}", status_code=204)
def token_entfernen(token_id: int, user: dict = Depends(nur_inhaber), db: sqlite3.Connection = Depends(get_db)):
    cur = db.execute("DELETE FROM ki_token WHERE id = ? AND owner_email = ?", (token_id, user["email"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Zugang nicht gefunden.")
    db.commit()


# ── Werkzeuge (alle nur lesend) ─────────────────────────────────────────────

class WerkzeugFehler(Exception):
    pass


def _int(a: dict, name: str, pflicht: bool = True, standard: int | None = None) -> int | None:
    v = a.get(name, standard)
    if v is None:
        if pflicht:
            raise WerkzeugFehler(f"Parameter „{name}“ fehlt.")
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or int(v) != v:
        raise WerkzeugFehler(f"Parameter „{name}“ muss eine ganze Zahl sein.")
    return int(v)


def _w_gewerbe(db, user, a):
    return [
        {k: g.get(k) for k in ("id", "name", "steuernummer", "besteuerung", "besteuerung_wechsel", "anschrift", "iban", "aktiv")}
        for g in gewerbe.list_gewerbe(False, user, db)
    ]


def _w_kennzahlen(db, user, a):
    return meta.kennzahlen(_int(a, "gewerbe_id"), _int(a, "jahr"), user, db)


def _w_summenblatt(db, user, a):
    return export.summenblatt(_int(a, "gewerbe_id"), _int(a, "jahr"), user, db)


def _w_buchungen(db, user, a):
    gid, jahr = _int(a, "gewerbe_id"), _int(a, "jahr")
    limit = min(max(_int(a, "limit", False, 50), 1), 200)
    suche = str(a.get("suche") or "").strip().lower()
    alle = buchungen.list_buchungen(gid, jahr, user, db)
    if suche:
        alle = [
            b for b in alle
            if suche in (b.get("beschreibung") or "").lower()
            or any(suche in (p.get("kategorie_name") or "").lower() for p in b["positionen"])
        ]
    out = [
        {
            "id": b["id"], "datum": b["datum"], "beschreibung": b["beschreibung"], "summe_cent": b["summe_cent"],
            "betrieblich_cent": b["betrieblich_cent"], "belege": b["beleg_count"],
            "positionen": [
                {"kategorie": p["kategorie_name"], "typ": p["kategorie_typ"], "betrag_cent": p["betrag_cent"], "privat_bp": p.get("privat_bp")}
                for p in b["positionen"]
            ],
        }
        for b in alle[:limit]
    ]
    return {"anzahl_gesamt": len(alle), "angezeigt": len(out), "buchungen": out}


def _w_rechnungen(db, user, a):
    status = str(a.get("status") or "").strip()
    rows = rechnungen.list_rechnungen(_int(a, "gewerbe_id"), _int(a, "jahr"), user, db)
    if status:
        rows = [r for r in rows if r["status"] == status]
    heute = dt.date.today().isoformat()
    out = []
    for r in rows:
        d = {k: r.get(k) for k in ("id", "nummer", "datum", "empfaenger_name", "status", "summe_cent", "offen_cent",
                                    "bezahlt_cent", "faellig_am", "ueberfaellig_tage", "bestellnummer")}
        # Ältere Rechnungen haben kein Zahlungsziel (faellig_am leer): dann gilt Datum + 30 Tage. Maßgeblich ist `ueberfaellig`.
        d["faellig_effektiv"] = effektive_faelligkeit(r["datum"], r["faellig_am"])
        d["faelligkeit_ohne_ziel"] = r["faellig_am"] is None
        d["ueberfaellig"] = r["status"] == "versendet" and r["offen_cent"] > 0 and d["faellig_effektiv"] < heute
        out.append(d)
    return out


def _w_abos(db, user, a):
    return [
        {
            "id": x["id"], "empfaenger_name": x["empfaenger_name"], "intervall": x["intervall"], "naechste_am": x["naechste_am"],
            "endet_am": x.get("endet_am"), "beendet": bool(x.get("beendet")), "aktiv": bool(x["aktiv"]), "auto_senden": bool(x["auto_senden"]), "summe_cent": x["summe_cent"], "notiz": x["notiz"],
            "positionen": [{k: p.get(k) for k in ("beschreibung", "menge", "einzelpreis_cent", "ust_bp")} for p in x["positionen"]],
        }
        for x in abos.list_abos(_int(a, "gewerbe_id"), user, db)
    ]


def _w_uebersicht(db, user, a):
    return uebersicht.uebersicht(_int(a, "gewerbe_id"), _int(a, "jahr"), user, db)


def _w_anlagen(db, user, a):
    jahr = _int(a, "jahr", False)
    return [
        {k: x.get(k) for k in ("id", "bezeichnung", "anschaffungsdatum", "anschaffungskosten_cent", "nutzungsdauer_jahre",
                                "methode_text", "abgang_datum", "jahres_afa_cent", "restbuchwert_cent")}
        for x in afa.list_afa(_int(a, "gewerbe_id"), jahr, user, db)
    ]


def _w_umsatzsteuer(db, user, a):
    d = umsatzsteuer._jahr_daten(db, user, _int(a, "gewerbe_id"), _int(a, "jahr"))
    if d["besteuerung"] != "regelbesteuerung":
        return {**d, "hinweis": "In diesem Jahr gilt die Kleinunternehmerregelung — es gibt keine Umsatzsteuer-Voranmeldung."}
    return d


def _w_bilanz(db, user, a):
    gid, jahr = _int(a, "gewerbe_id"), _int(a, "jahr")
    from ..services import gewinnermittlung as gw
    if not gw.ist_bilanz(db, gid, jahr):
        bilanz.check_gewerbe(db, user, gid)
        return {"hinweis": "In diesem Jahr ermittelt das Gewerbe den Gewinn per EÜR — es gibt keine Bilanz."}
    d = bilanz.bilanz_lesen(gid, jahr, user, db)
    return {k: d[k] for k in ("jahr", "guv", "ergebnis_cent", "hinzurechnungen", "steuerlicher_gewinn_cent", "aktiva",
                              "passiva", "summe_aktiva_cent", "summe_passiva_cent", "eigenkapital",
                              "uebergangsgewinn_cent", "abstimmung")}


def _w_fristen(db, user, a):
    f = fristen.liste(user, db)
    return {"heute": f["heute"], "fristen": [
        {k: x.get(k) for k in ("titel", "faellig_am", "tage_bis", "status", "erledigt_am")} for x in f["items"]
    ]}


def _w_belege(db, user, a):
    return [
        {k: b.get(k) for k in ("id", "original_name", "faellig_am", "created_at", "size_bytes")}
        for b in belege.list_belege(_int(a, "gewerbe_id"), "offen", user, db)
    ]


def _w_kategorien(db, user, a):
    return [
        {k: k_.get(k) for k in ("key", "name", "typ", "euer_zeile")}
        for k_ in kategorien.list_kategorien(_int(a, "jahr", False), db)
    ]


def _schema(props: dict, pflicht: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": pflicht, "additionalProperties": False}


_GID = {"type": "integer", "description": "ID des Gewerbes (aus gewerbe_liste)"}
_JAHR = {"type": "integer", "description": "Steuerjahr, z. B. 2026"}

WERKZEUGE = [
    ("gewerbe_liste", "Alle Gewerbe (Firmen) des Kontos mit ID, Name, Steuernummer. Zuerst aufrufen.", _schema({}, []), _w_gewerbe),
    ("kennzahlen", "Einnahmen, Ausgaben (betrieblicher Teil), Umsatz nach § 19 und die Kleinunternehmer-Grenzen für ein Jahr.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR}, ["gewerbe_id", "jahr"]), _w_kennzahlen),
    ("euer_summenblatt", "EÜR-Summenblatt: Summen je Zeile der Anlage EÜR, Gewinn/Verlust. Kann fehlschlagen, wenn für das Jahr kein Mapping existiert.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR}, ["gewerbe_id", "jahr"]), _w_summenblatt),
    ("buchungen", "Buchungen eines Jahres (neueste zuerst) mit Positionen und Kategorien; optional Textsuche in Beschreibung/Kategorie.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR, "suche": {"type": "string", "description": "Suchtext (optional)"},
              "limit": {"type": "integer", "description": "höchstens so viele Buchungen, Standard 50, max. 200"}},
             ["gewerbe_id", "jahr"]), _w_buchungen),
    ("rechnungen", "Ausgangsrechnungen eines Jahres mit Status, Summe, offenem Rest und Fälligkeit; optional nach Status filtern (entwurf, versendet, bezahlt, storniert). "
     "faellig_am kann leer sein (ältere Rechnungen ohne Zahlungsziel) — dann gilt Rechnungsdatum + 30 Tage (faellig_effektiv). Ob eine Rechnung überfällig ist, steht im Feld ueberfaellig.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR, "status": {"type": "string"}}, ["gewerbe_id", "jahr"]), _w_rechnungen),
    ("wiederkehrende_rechnungen", "Wiederkehrende Rechnungen (Abos): Empfänger, Intervall (monatlich, vierteljaehrlich, jaehrlich), nächster Termin, Positionen, aktiv/pausiert. Nur lesen — Änderungen macht der Inhaber in Tab.",
     _schema({"gewerbe_id": _GID}, ["gewerbe_id"]), _w_abos),
    ("uebersicht", "Was gerade wartet: Kennzahlen mit Vorjahr, offene Forderungen, überfällige Rechnungen, fällige Dauerbelege, offene Bankumsätze, Fristen, letzte Buchungen.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR}, ["gewerbe_id", "jahr"]), _w_uebersicht),
    ("anlagen", "Abschreibungen (Wirtschaftsgüter) mit Methode, Jahres-AfA und Restbuchwert.",
     _schema({"gewerbe_id": _GID, "jahr": {"type": "integer", "description": "für die Jahres-AfA (optional)"}}, ["gewerbe_id"]), _w_anlagen),
    ("fristen", "Steuerfristen des Kontos (Einkommensteuererklärung mit Anlage EÜR, bei Regelbesteuerung Umsatzsteuer-Voranmeldungen und -erklärung) mit Status.", _schema({}, []), _w_fristen),
    ("umsatzsteuer", "Umsatzsteuer-Voranmeldungen eines Jahres (nur bei Regelbesteuerung): je Monat/Quartal die ELSTER-Kennzahlen 81, 86, 35/36, 48, 66 und 83 (Zahllast, negativ = Erstattung), Abgabefrist und ob übermittelt. Tab übermittelt nichts selbst.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR}, ["gewerbe_id", "jahr"]), _w_umsatzsteuer),
    ("bilanz", "Bilanz und GuV eines Jahres (nur wenn das Gewerbe in dem Jahr bilanziert): GuV-Posten, Aktiva/Passiva mit Konten, Eigenkapitalentwicklung, außerbilanzielle Hinzurechnungen und Abstimmungshinweise. Entwurf für die Steuerberatung, Beträge in Cent.",
     _schema({"gewerbe_id": _GID, "jahr": _JAHR}, ["gewerbe_id", "jahr"]), _w_bilanz),
    ("belege_eingang", "Noch nicht verbuchte Belege im Eingang (nur Metadaten, keine Dateiinhalte).",
     _schema({"gewerbe_id": _GID}, ["gewerbe_id"]), _w_belege),
    ("kategorien", "Buchungskategorien mit Typ (einnahme/ausgabe) und EÜR-Zeile für ein Jahr.",
     _schema({"jahr": _JAHR}, []), _w_kategorien),
]


# ── Vorschläge (nur mit der Stufe „Vorschläge machen“) ──────────────────────
# Diese Werkzeuge ändern NICHTS an der Buchhaltung: Sie legen einen Vorschlag ab (routes/vorschlaege.py), den der Inhaber in
# Tab übernimmt oder verwirft. Ohne die Stufe tauchen sie nicht einmal in der Werkzeugliste auf.

def _als_vorschlag(fn):
    def handler(db, user, a):
        try:
            v = fn(db, user, a)
            vid = vorschlaege.anlegen(user["email"], user["quelle"], v)
        except vorschlaege.VorschlagFehler as e:
            raise WerkzeugFehler(str(e))
        return {
            "vorschlag_id": vid, "status": "offen", "titel": v["titel"], "aenderungen": v["anzeige"],
            "hinweis": "Es wurde NICHTS geändert. Der Vorschlag wartet in Tab (Übersicht) auf die Entscheidung des Inhabers — "
                       "sag ihm, dass er dort übernehmen oder verwerfen kann.",
        }
    return handler


_POS = {"type": "array", "description": "Positionen: Liste aus {beschreibung, menge, einzelpreis_cent[, ust_bp]}. Ersetzt ALLE bisherigen "
                                       "Positionen. Bei Regelbesteuerung ist einzelpreis_cent netto und ust_bp der Steuersatz (1900, 700, 0); "
                                       "Kleinunternehmer: ohne ust_bp.",
        "items": {"type": "object", "properties": {"beschreibung": {"type": "string"}, "menge": {"type": "number"}, "einzelpreis_cent": {"type": "integer"},
                                                   "ust_bp": {"type": "integer", "enum": [0, 700, 1900]}},
                  "required": ["beschreibung", "menge", "einzelpreis_cent"]}}
_BEGR = {"type": "string", "description": "Kurze Begründung für den Inhaber (max. 500 Zeichen)"}

SCHREIBEND = {"abo_aenderung_vorschlagen", "rechnungsentwurf_vorschlagen", "rechnungsentwurf_aenderung_vorschlagen"}
WERKZEUGE += [
    ("abo_aenderung_vorschlagen",
     "SCHLÄGT eine Änderung an einer wiederkehrenden Rechnung (Abo) VOR — ändert selbst nichts, der Inhaber bestätigt in Tab. "
     "Möglich: intervall (monatlich, vierteljaehrlich, jaehrlich), naechste_am (JJJJ-MM-TT, nächster Rechnungstermin), aktiv (false = pausieren), positionen. "
     "Achtung: Ein Wechsel des Intervalls gilt sofort; naechste_am überspringt dazwischenliegende Termine. Das im Vorschlag zeigen und begründen.",
     _schema({"abo_id": {"type": "integer"}, "intervall": {"type": "string"}, "naechste_am": {"type": "string"}, "aktiv": {"type": "boolean"},
              "positionen": _POS, "begruendung": _BEGR}, ["abo_id"]),
     _als_vorschlag(vorschlaege.vorschlag_abo)),
    ("rechnungsentwurf_vorschlagen",
     "SCHLÄGT einen neuen Rechnungsentwurf VOR — legt selbst keine Rechnung an, versendet nie etwas. Der Inhaber prüft und übernimmt in Tab, "
     "danach ist es ein Entwurf, den er selbst durchsieht und versendet. Beträge in Cent; Kleinunternehmer ohne ust_bp, bei Regelbesteuerung Netto-Preise mit ust_bp.",
     _schema({"gewerbe_id": _GID, "empfaenger_name": {"type": "string"}, "positionen": _POS, "datum": {"type": "string", "description": "Rechnungsdatum JJJJ-MM-TT, Standard heute"},
              "zahlungsziel_tage": {"type": "integer"}, "leistungsdatum": {"type": "string"}, "notiz": {"type": "string"}, "bestellnummer": {"type": "string"},
              "empfaenger_anschrift": {"type": "string"}, "empfaenger_email": {"type": "string"}, "begruendung": _BEGR},
             ["gewerbe_id", "empfaenger_name", "positionen"]),
     _als_vorschlag(vorschlaege.vorschlag_entwurf_neu)),
    ("rechnungsentwurf_aenderung_vorschlagen",
     "SCHLÄGT eine Änderung an einem Rechnungs-ENTWURF vor (nur Status entwurf; versendete Rechnungen bleiben unverändert). Ändert selbst nichts, der Inhaber bestätigt in Tab. "
     "Möglich: zahlungsziel_tage, notiz, bestellnummer, leistungsdatum, positionen.",
     _schema({"rechnung_id": {"type": "integer"}, "zahlungsziel_tage": {"type": "integer"}, "notiz": {"type": "string"}, "bestellnummer": {"type": "string"},
              "leistungsdatum": {"type": "string"}, "positionen": _POS, "begruendung": _BEGR}, ["rechnung_id"]),
     _als_vorschlag(vorschlaege.vorschlag_entwurf_aendern)),
]

# ── Lexware Office (nur lesen, nur mit LEXWARE_API_KEY, nur für die Inhaber aus LEXWARE_EMAILS) ──────────────────────
# Lexware ist bis 31.12.2026 führend, danach das Archiv 2020–2026. Der Client (services/lexware_api.py) kann nur GET auf
# freigegebene Pfade; der Schlüssel bleibt auf dem Server. Beträge kommen hier in Euro (wie bei Lexware), nicht in Cent.

def _lexware(fn):
    def handler(db, user, a):
        if not lexware_api.berechtigt(user["email"]):
            raise WerkzeugFehler("Lexware ist für diesen Zugang nicht eingerichtet.")
        try:
            return fn(a)
        except lexware_api.LexwareFehler as e:
            raise WerkzeugFehler(f"Lexware: {e}")
    return handler


def _arten(a) -> list[str] | None:
    v = a.get("arten")
    if v is None:
        return None
    if isinstance(v, str):
        v = v.split(",")
    if not isinstance(v, list):
        raise WerkzeugFehler("„arten“ muss eine Liste sein.")
    return [str(x) for x in v]


_LX_ID = {"type": "string", "description": "Lexware-ID des Belegs (UUID aus lexware_belege_suchen)"}
_LX_ART = {"type": "string", "enum": list(lexware_api.BELEGARTEN), "description": "Belegart aus lexware_belege_suchen (Feld art) — beschleunigt die Abfrage"}

LEXWARE = {"lexware_belege_suchen", "lexware_beleg", "lexware_beleg_text", "lexware_zahlungen"}
WERKZEUGE += [
    ("lexware_belege_suchen",
     "Sucht Belege in Lexware Office (bis Ende 2026 die führende Buchhaltung, danach Archiv 2020–2026): Ausgangsrechnungen, Gutschriften, "
     "erfasste Eingangs- und Ausgangsbelege. Filter: Belegart(en), Status, Belegdatum von/bis, Kontaktname, Belegnummer (z. B. RE0068). "
     "Neueste zuerst, Beträge in EURO (nicht Cent). Liefert die Lexware-ID für lexware_beleg, lexware_beleg_text und lexware_zahlungen. "
     "Die Belegnummern aus Lexware sind maßgeblich.",
     _schema({"arten": {"type": "array", "items": {"type": "string", "enum": list(lexware_api.BELEGARTEN)},
                        "description": "Standard: Rechnungen, Gutschriften, Abschlagsrechnungen und alle erfassten Ein-/Ausgangsbelege"},
              "status": {"type": "string", "enum": sorted(lexware_api.STATUS), "description": "Standard any"},
              "von": {"type": "string", "description": "Belegdatum ab JJJJ-MM-TT"}, "bis": {"type": "string", "description": "Belegdatum bis JJJJ-MM-TT"},
              "kontakt": {"type": "string", "description": "Name des Kontakts (Kunde/Lieferant)"},
              "nummer": {"type": "string", "description": "Belegnummer, exakt"},
              "seite": {"type": "integer", "description": "Seite ab 0"}, "anzahl": {"type": "integer", "description": "je Seite, Standard 50, max. 250"}},
             []),
     _lexware(lambda a: lexware_api.belege_suchen(_arten(a), a.get("status"), a.get("von"), a.get("bis"), a.get("kontakt"), a.get("nummer"),
                                                  _int(a, "seite", False, 0), _int(a, "anzahl", False, 50)))),
    ("lexware_beleg",
     "Ein Lexware-Beleg mit allen Angaben: bei Rechnungen/Gutschriften Empfänger, Positionen (Menge, Preis, Steuersatz), Summen, Leistungsdatum, "
     "Steuer- und Zahlungshinweis; bei erfassten Belegen die Buchungspositionen mit Lexware-Kategorie. Beträge in Euro.",
     _schema({"id": _LX_ID, "art": _LX_ART}, ["id"]),
     _lexware(lambda a: lexware_api.beleg(a.get("id"), a.get("art")))),
    ("lexware_beleg_text",
     "Liest den Text der Datei(en) eines Lexware-Belegs (PDF-Textebene, bei Scans und Fotos per Texterkennung) — z. B. um eine Eingangsrechnung "
     "inhaltlich zu prüfen. Liefert nur Text, keine Datei. Kann bei Fotos einige Sekunden dauern.",
     _schema({"id": _LX_ID, "art": _LX_ART}, ["id"]),
     _lexware(lambda a: lexware_api.beleg_text(a.get("id"), a.get("art")))),
    ("lexware_zahlungen",
     "Zahlungsstand eines Lexware-Belegs: offener Betrag, Status, Zahlungen mit Datum und Betrag (Euro).",
     _schema({"id": _LX_ID}, ["id"]),
     _lexware(lambda a: lexware_api.zahlungen(a.get("id")))),
]

_NACH_NAME = {n: (b, h) for n, b, _s, h in WERKZEUGE}


def _tools_liste(user: dict) -> list[dict]:
    lesen = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
    vorschlag = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
    extern = {**lesen, "openWorldHint": True}
    lexware = lexware_api.berechtigt(user["email"])
    return [
        {"name": n, "description": beschr, "inputSchema": s,
         "annotations": vorschlag if n in SCHREIBEND else extern if n in LEXWARE else lesen}
        for n, beschr, s, _h in WERKZEUGE
        if (n not in SCHREIBEND or user.get("vorschlaege")) and (n not in LEXWARE or lexware)
    ]


def _aufrufen(db: sqlite3.Connection, user: dict, name: str, args) -> dict:
    if name not in _NACH_NAME:
        raise WerkzeugFehler(f"Unbekanntes Werkzeug „{name}“.")
    if not isinstance(args, dict):
        raise WerkzeugFehler("„arguments“ muss ein Objekt sein.")
    if name in SCHREIBEND and not user.get("vorschlaege"):
        raise WerkzeugFehler("Dieser Zugang darf nur lesen. Der Inhaber kann in Tab unter Einstellungen > KI-Assistenten die Stufe „Vorschläge machen“ einschalten.")
    try:
        daten = _NACH_NAME[name][1](db, user, args)
    except HTTPException as e:
        raise WerkzeugFehler(str(e.detail))
    except WerkzeugFehler:
        raise
    except Exception:  # nichts nach außen geben, was Interna verrät
        log.exception("MCP-Werkzeug %s fehlgeschlagen", name)
        raise WerkzeugFehler("Das Werkzeug ist fehlgeschlagen.")
    text = json.dumps(daten, ensure_ascii=False, default=str)
    if len(text) > MAX_ZEICHEN:
        text = text[:MAX_ZEICHEN] + f'\n… [gekürzt auf {MAX_ZEICHEN} Zeichen — engere Abfrage (Jahr, Suche, limit) wählen]'
    return {"content": [{"type": "text", "text": text}], "isError": False}


# ── Anmeldung per Token, Bremse ─────────────────────────────────────────────

_zaehler: dict[int, list[float]] = {}
_lock = threading.Lock()


def _bremse(token_id: int) -> bool:
    jetzt = time.time()
    with _lock:
        spuren = [t for t in _zaehler.get(token_id, []) if t > jetzt - 60]
        spuren.append(jetzt)
        _zaehler[token_id] = spuren
    return len(spuren) <= ANFRAGEN_PRO_MINUTE


def _nicht_angemeldet(mit_token: bool = False) -> JSONResponse:
    # Der Verweis auf die Ressourcen-Metadaten (RFC 9728) ist der Einstieg für OAuth-Clients (Claude.ai & Co.).
    kopf = f'Bearer realm="vrwb_tab", resource_metadata="{oauth.metadaten_url()}"'
    if mit_token:
        kopf += ', error="invalid_token"'
    return JSONResponse(status_code=401, content={"detail": "Zugangs-Token fehlt oder ist ungültig."}, headers={"WWW-Authenticate": kopf})


def _antwort(id_, ergebnis=None, fehler=None) -> dict:
    return {"jsonrpc": "2.0", "id": id_, **({"error": fehler} if fehler else {"result": ergebnis})}


def _nachricht(db: sqlite3.Connection, user: dict, m) -> dict | None:
    if not isinstance(m, dict) or m.get("jsonrpc") != "2.0" or not isinstance(m.get("method"), str):
        return _antwort(m.get("id") if isinstance(m, dict) else None, fehler={"code": -32600, "message": "Ungültige Anfrage."})
    id_, methode, params = m.get("id"), m["method"], m.get("params") or {}
    if "id" not in m:  # Benachrichtigung (z. B. notifications/initialized): keine Antwort
        return None
    if methode == "initialize":
        wunsch = params.get("protocolVersion")
        return _antwort(id_, {
            "protocolVersion": wunsch if wunsch in PROTOKOLL_VERSIONEN else PROTOKOLL_VERSIONEN[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "vrwb-tab", "title": "vrwb_tab Buchhaltung (nur lesen)", "version": "1.0.0"},
            "instructions": ANWEISUNG + (ANWEISUNG_LEXWARE if lexware_api.berechtigt(user["email"]) else ""),
        })
    if methode == "ping":
        return _antwort(id_, {})
    if methode == "tools/list":
        return _antwort(id_, {"tools": _tools_liste(user)})
    if methode == "tools/call":
        try:
            return _antwort(id_, _aufrufen(db, user, str(params.get("name")), params.get("arguments") or {}))
        except WerkzeugFehler as e:
            return _antwort(id_, {"content": [{"type": "text", "text": str(e)}], "isError": True})
    return _antwort(id_, fehler={"code": -32601, "message": f"Methode „{methode}“ gibt es nicht."})


@router.post("/mcp")
async def mcp(request: Request):
    return await _mcp_sync(request)


async def _mcp_sync(request: Request):
    # Authentifizierung und Verarbeitung laufen in einem Thread (sqlite3 ist synchron).
    import anyio

    kopf = request.headers.get("authorization", "")
    body_bytes = await request.body()
    return await anyio.to_thread.run_sync(_verarbeiten, kopf, body_bytes)


def _verarbeiten(kopf: str, body_bytes: bytes):
    if not kopf.lower().startswith("bearer "):
        return _nicht_angemeldet()
    token = kopf[7:].strip()
    if not token.startswith((TOKEN_PREFIX, oauth.ACCESS_PREFIX)):
        return _nicht_angemeldet(bool(token))
    db = _connect()
    try:
        if token.startswith(TOKEN_PREFIX):
            row = db.execute("SELECT * FROM ki_token WHERE token_hash = ?", (_hash(token),)).fetchone()
            quelle, tabelle, bremse_id = "mcp", "ki_token", None
        else:  # OAuth-Zugriffs-Token (läuft nach einer Stunde ab, Refresh holt ein neues)
            row = db.execute("SELECT * FROM oauth_grant WHERE access_hash = ? AND access_expires > ?", (_hash(token), oauth._jetzt())).fetchone()
            quelle, tabelle, bremse_id = "oauth", "oauth_grant", None
        if row is None:
            return _nicht_angemeldet(True)
        bremse_id = row["id"] if quelle == "mcp" else -row["id"]
        owner = row["owner_email"].lower()
        # der Inhaber muss (noch) freigeschaltet sein, sonst gilt auch sein Token nicht mehr
        if not settings.OPEN_SIGNUP and not settings.is_email_allowed(owner):
            return _nicht_angemeldet()
        if not _bremse(bremse_id):
            return JSONResponse(status_code=429, content={"detail": "Zu viele Anfragen — bitte kurz warten."}, headers={"Retry-After": "30"})
        db.actor = f"{quelle}:{row['id']}"
        db.execute(f"UPDATE {tabelle} SET letzte_nutzung = datetime('now') WHERE id = ?", (row["id"],))
        db.commit()
        db.execute("PRAGMA query_only = ON")  # ab hier kann nichts mehr geschrieben werden
        if quelle == "mcp":
            label = row["name"]
        else:
            c = db.execute("SELECT name FROM oauth_client WHERE client_id = ?", (row["client_id"],)).fetchone()
            label = c["name"] if c else "OAuth-App"
        user = {"email": owner, "name": label, "picture": None, "rolle": "assistent", "vorschlaege": bool(row["vorschlaege"]),
                "quelle": f"{label} ({quelle}:{row['id']})"}
        try:
            body = json.loads(body_bytes or b"")
        except (ValueError, UnicodeDecodeError):
            return JSONResponse(status_code=400, content=_antwort(None, fehler={"code": -32700, "message": "Kein gültiges JSON."}))
        if isinstance(body, list):
            antworten = [a for a in (_nachricht(db, user, m) for m in body[:20]) if a is not None]
            return JSONResponse(antworten) if antworten else Response(status_code=202)
        antwort = _nachricht(db, user, body)
        return JSONResponse(antwort) if antwort is not None else Response(status_code=202)
    finally:
        db.close()
