"""Meta-Endpunkte: wählbare Jahre + Kennzahlen inkl. KU-Grenz-Guard."""
from __future__ import annotations

import datetime as dt
import sqlite3

from fastapi import APIRouter, Depends

from ..auth.deps import ROLLE_BERATER, check_gewerbe, get_current_user, ist_admin
from ..db import get_db
from ..services import kennzahlen as kz

router = APIRouter(prefix="/api", tags=["meta"], dependencies=[Depends(get_current_user)])


@router.get("/meta/jahre")
def list_jahre(user: dict = Depends(get_current_user), db: sqlite3.Connection = Depends(get_db)):
    """Wählbare Jahre: alle mit EÜR-Zeilen, das laufende Jahr und jedes Jahr mit eigenen Buchungen, Rechnungen oder
    Angeboten — sonst wäre z. B. ein Rechnungsentwurf fürs nächste Jahr unerreichbar. `mapping` = EÜR-Zeilen hinterlegt;
    ohne sie bleibt der EÜR-Export gesperrt, das laufende und künftige Jahre gelten als vorläufig."""
    heute = dt.date.today().year
    out = {r["jahr"]: {**dict(r), "mapping": True} for r in db.execute("SELECT * FROM euer_jahr")}

    berater = user.get("rolle") == ROLLE_BERATER
    sichtbar = "(g.owner_email = ? OR g.owner_email IS NULL)" if ist_admin(user) else "g.owner_email = ?"
    quellen = [
        "SELECT DISTINCT CAST(substr(x.datum, 1, 4) AS INTEGER) FROM buchung x JOIN gewerbe g ON g.id = x.gewerbe_id WHERE " + sichtbar,
        "SELECT DISTINCT x.jahr FROM rechnung x JOIN gewerbe g ON g.id = x.gewerbe_id WHERE " + sichtbar
        + (" AND x.status <> 'entwurf'" if berater else ""),  # die Steuerberatung sieht weder Entwürfe noch Angebote
    ]
    if not berater:
        quellen.append("SELECT DISTINCT x.jahr FROM angebot x JOIN gewerbe g ON g.id = x.gewerbe_id WHERE " + sichtbar)

    jahre = {heute}
    for sql in quellen:
        jahre.update(int(r[0]) for r in db.execute(sql, (user["email"],)) if r[0])
    for jahr in jahre - out.keys():
        out[jahr] = {"jahr": jahr, "vorlaeufig": int(jahr >= heute), "quelle": None, "mapping": False}
    return [out[j] for j in sorted(out, reverse=True)]


@router.get("/kennzahlen")
def kennzahlen(
    gewerbe_id: int,
    jahr: int,
    user: dict = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
):
    check_gewerbe(db, user, gewerbe_id)
    return {
        "gewerbe_id": gewerbe_id,
        "jahr": jahr,
        **kz.mit_ku_guard(kz.summen(db, gewerbe_id, jahr), kz.summen(db, gewerbe_id, jahr - 1)),
    }
