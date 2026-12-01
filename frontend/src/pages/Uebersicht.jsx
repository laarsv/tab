import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useOutletContext } from 'react-router-dom';
import toast from 'react-hot-toast';
import { api, apiError } from '../api/client.js';
import KuGuard from '../components/KuGuard.jsx';
import MonatsVerlauf from '../components/MonatsVerlauf.jsx';
import {
  IconArrowIn,
  IconArrowOut,
  IconBank,
  IconCalendar,
  IconChecklist,
  IconFileText,
  IconInbox,
  IconLock,
  IconPencil,
  IconPlus,
  IconReceipt,
  IconRepeat,
} from '../components/Icons.jsx';
import {
  Frist,
  Hinweis,
  KeinGewerbe,
  Leer,
  PageHeader,
  PUNKT,
  Row,
  SectionHead,
  Zustand,
} from '../components/PageParts.jsx';
import { PageSpinner } from '../components/Spinner.jsx';
import Vorschlaege from '../components/Vorschlaege.jsx';
import { formatDateDE, formatEuro } from '../lib/format.js';

// Übersicht (Startseite, Aufbau wie Haben): Kennzahlen des Jahres, was gerade wartet, offene
// Rechnungen, zuletzt Gebuchtes. Die Seite rechnet nichts selbst — alles kommt aus /api/uebersicht;
// nur der Jahres-Check kommt aus dem Layout, weil sein Stand im Browser liegt. Glas und volle Breite gibt es nur
// hier (DESIGN.md §7). Ab 1400 px zwei unabhängige Spalten: links Vorschläge, Ergebnis, Umsatz/Forderungen und Buchungen,
// rechts Aufgaben und Ausgaben. Darunter lösen sich die Spalten auf (`contents`), `order` hält die Aufgaben weit oben.

const ICON = {
  ueberfaellig: IconReceipt,
  frist: IconCalendar,
  dauerbelege: IconRepeat,
  eingang: IconInbox,
  bank: IconBank,
  entwuerfe: IconPencil,
  angebote: IconFileText,
  abschluss: IconLock,
  check: IconChecklist,
};
const KIND = { neg: 'late', warn: 'warn', leise: 'file' }; // „neg“ vom Server heißt hier: überfällig → Bernstein

// Spalte ab 1400 px. Karten behalten ihre Höhe: lieber Bühne unter einer kurzen Spalte als eine halb leere Karte.
const SPALTE = 'contents min-[1400px]:flex min-[1400px]:min-w-0 min-[1400px]:flex-col min-[1400px]:gap-4';

function tageText(t) {
  return `${t} ${t === 1 ? 'Tag' : 'Tage'}`;
}

export default function Uebersicht() {
  const { gewerbeId, jahr, checkOffen, eingangTick, reloadBadges } = useOutletContext();
  const navigate = useNavigate();
  const [daten, setDaten] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!gewerbeId) {
      setLoading(false);
      return undefined;
    }
    let aktiv = true;
    setLoading(true);
    api
      .get('/api/uebersicht', { params: { gewerbe_id: gewerbeId, jahr } })
      .then((res) => aktiv && setDaten(res.data))
      .catch((e) => toast.error(apiError(e, 'Übersicht konnte nicht geladen werden.')))
      .finally(() => aktiv && setLoading(false));
    return () => {
      aktiv = false;
    };
  }, [gewerbeId, jahr, eingangTick]);

  const aufgaben = useMemo(() => {
    const liste = daten ? [...daten.aufgaben] : [];
    if (daten && checkOffen > 0) {
      liste.push({
        schluessel: 'check',
        ton: 'leise',
        titel: `${checkOffen} ${checkOffen === 1 ? 'Thema' : 'Themen'} im Jahres-Check offen`,
        sub: `Dein Jahr ${jahr} Schritt für Schritt durchgehen`,
        to: '/check',
        aktion: 'Öffnen',
      });
    }
    return liste;
  }, [daten, checkOffen, jahr]);

  if (!gewerbeId) return <KeinGewerbe />;

  function gehe(a) {
    // Der Eingang startet den Wizard über einen Parameter, den die Buchungen-Seite einmal verbraucht.
    navigate(a.schluessel === 'eingang' ? `/buchungen?abarbeiten=${Date.now()}` : a.to);
  }

  const heuteText = new Date().toLocaleDateString('de-DE', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
  const k = daten?.kennzahlen;
  const vj = k?.vorjahr;
  const hatVorjahr = vj && (vj.einnahmen_cent > 0 || vj.ausgaben_cent > 0);
  const f = daten?.forderungen;
  const istKu = k?.besteuerung === 'kleinunternehmer';
  const ausgaben = daten?.groesste_ausgaben;
  const hatMonate = daten?.monate.some((m) => m.einnahmen_cent > 0 || m.ausgaben_cent > 0);
  const leer = daten && daten.letzte_buchungen.length === 0 && f.anzahl === 0;

  return (
    <div>
      <PageHeader title="Übersicht" accent={jahr} sub={heuteText}>
        <Link to={`/buchungen?neu=${Date.now()}`} className="btn-primary lg:hidden">
          <IconPlus className="mr-1 h-4 w-4" /> Buchung
        </Link>
      </PageHeader>

      {loading && !daten ? (
        <PageSpinner />
      ) : !daten ? null : (
        <>
          <div className="mt-4 empty:hidden">
            <KuGuard k={k} />
          </div>

          {leer && (
            <Hinweis titel="Noch nichts gebucht" className="mt-5">
              Fang mit „Neue Buchung“ an, lade Belege in den Eingang oder folge der Anleitung unter{' '}
              <Link to="/einrichtung" className="font-bold text-royal hover:underline">
                Einrichtung &amp; Hilfe
              </Link>
              .
            </Hinweis>
          )}

          <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 min-[1400px]:grid-cols-[minmax(0,1fr)_minmax(380px,32%)]">
            <div className={SPALTE}>
            <Vorschlaege tick={eingangTick} onEntschieden={reloadBadges} className="glas-karte order-1 sm:col-span-2" />

            <section aria-label={`Ergebnis ${jahr}`} className="glas-karte order-2 sm:col-span-2">
              <div className="flex flex-wrap items-end gap-x-9 gap-y-4">
                <Zahl
                  gross
                  label="Saldo"
                  value={formatEuro(k.einnahmen_cent - k.ausgaben_cent)}
                  hint={hatVorjahr ? `Vorjahr ${formatEuro(vj.einnahmen_cent - vj.ausgaben_cent)}` : 'vor AfA und Abzugsquoten'}
                />
                <Zahl
                  label="Einnahmen"
                  value={formatEuro(k.einnahmen_cent)}
                  hint={hatVorjahr ? `Vorjahr ${formatEuro(vj.einnahmen_cent)}` : undefined}
                />
                <Zahl
                  label="Ausgaben"
                  value={formatEuro(k.ausgaben_cent)}
                  hint={hatVorjahr ? `Vorjahr ${formatEuro(vj.ausgaben_cent)}` : undefined}
                />
              </div>
              {hatMonate ? (
                <MonatsVerlauf monate={daten.monate} jahr={daten.jahr} />
              ) : (
                <Leer>Sobald du in {daten.jahr} buchst, siehst du hier den Verlauf nach Monaten.</Leer>
              )}
            </section>

            <div className={`contents min-[1400px]:order-4 min-[1400px]:grid min-[1400px]:gap-4 ${istKu ? 'min-[1400px]:grid-cols-2' : ''}`}>
            {istKu && <KuKarte k={k} />}

            <section aria-label="Offene Forderungen" className={`glas-karte order-5 ${istKu ? '' : 'sm:col-span-2 min-[1400px]:col-span-1'}`}>
              <div className="flex items-start justify-between gap-3">
                <Zahl
                  label="Offene Forderungen"
                  value={formatEuro(f.offen_cent)}
                  hint={
                    f.anzahl === 0
                      ? 'keine offene Rechnung'
                      : `${f.anzahl} ${f.anzahl === 1 ? 'Rechnung' : 'Rechnungen'}${f.ueberfaellig_anzahl ? ` · ${f.ueberfaellig_anzahl} überfällig` : ''}`
                  }
                />
                <Link to="/rechnungen" className="shrink-0 text-sm font-bold text-royal hover:underline">
                  Alle Rechnungen
                </Link>
              </div>
              {f.anzahl > 0 && (
                <div className="glas-liste mt-2">
                  {f.items.map((r) => (
                    <Row
                      key={r.id}
                      kind={r.ueberfaellig ? 'late' : 'file'}
                      icon={IconReceipt}
                      title={
                        <>
                          <span className="tabular-nums">{r.nummer}</span> · {r.empfaenger_name}
                        </>
                      }
                      wrapTitle
                      onTitleClick={() => navigate('/rechnungen')}
                      titleHint="Zu den Rechnungen"
                      sub={<Frist datum={r.faellig_am} />}
                      amount={formatEuro(r.offen_cent)}
                    />
                  ))}
                </div>
              )}
            </section>

            </div>

            {daten.letzte_buchungen.length > 0 && (
              <section
                aria-label="Zuletzt gebucht"
                className="glas-karte order-6 sm:col-span-2"
              >
                <SectionHead label="Zuletzt gebucht" className="!mt-0">
                  <Link to="/buchungen" className="text-sm font-bold text-royal hover:underline">
                    Alle Buchungen
                  </Link>
                </SectionHead>
                <div className="glas-liste">
                  {daten.letzte_buchungen.map((b) => (
                    <Row
                      key={b.id}
                      kind={b.typ === 'einnahme' ? 'in' : 'out'}
                      icon={b.typ === 'einnahme' ? IconArrowIn : IconArrowOut}
                      title={b.beschreibung || b.kategorie}
                      onTitleClick={() => navigate('/buchungen')}
                      titleHint="Zu den Buchungen"
                      sub={
                        <>
                          <span className="tabular-nums">{formatDateDE(b.datum)}</span>
                          {b.beschreibung && (
                            <>
                              {PUNKT}
                              <span>{b.kategorie}</span>
                            </>
                          )}
                        </>
                      }
                      amount={`${b.typ ? (b.typ === 'einnahme' ? '+' : '−') : ''}${formatEuro(b.summe_cent)}`}
                      amountIn={b.typ === 'einnahme'}
                    />
                  ))}
                </div>
              </section>
            )}

            </div>

            <div className={SPALTE}>
            <section
              aria-label="Zu erledigen"
              className="glas-karte order-3 sm:col-span-2"
            >
              <SectionHead label="Zu erledigen" count={aufgaben.length} className="!mt-0" />
              {aufgaben.length === 0 ? (
                <Leer>Gerade wartet nichts auf dich.</Leer>
              ) : (
                <div className="glas-liste">
                  {aufgaben.map((a) => (
                    <Row
                      key={a.schluessel}
                      kind={KIND[a.ton]}
                      icon={ICON[a.schluessel]}
                      title={a.titel}
                      wrapTitle
                      onTitleClick={() => gehe(a)}
                      sub={a.ton === 'neg' ? <Zustand ton="late">{a.sub}</Zustand> : a.sub}
                      actions={
                        <button type="button" className="btn-outline btn-sm w-full sm:w-auto" onClick={() => gehe(a)}>
                          {a.aktion}
                        </button>
                      }
                    />
                  ))}
                </div>
              )}
            </section>

            {ausgaben.items.length > 0 && (
              <section
                aria-label="Größte Ausgaben"
                className="glas-karte order-7 sm:col-span-2"
              >
                <SectionHead label="Größte Ausgaben" className="!mt-0" />
                <ul className="mt-2 space-y-3.5">
                  {ausgaben.items.map((a) => (
                    <li key={a.name}>
                      <div className="flex items-baseline justify-between gap-3 text-sm">
                        <span className="min-w-0 truncate" title={a.name}>
                          {a.name}
                        </span>
                        <span className="shrink-0 font-bold tabular-nums">{formatEuro(a.summe_cent)}</span>
                      </div>
                      <Balken anteil={a.summe_cent / ausgaben.items[0].summe_cent} />
                    </li>
                  ))}
                </ul>
                {ausgaben.weitere_anzahl > 0 && (
                  <div className="mt-3.5 flex justify-between gap-3 text-[13px] text-ink/70">
                    <span>
                      {ausgaben.weitere_anzahl} weitere {ausgaben.weitere_anzahl === 1 ? 'Kategorie' : 'Kategorien'}
                    </span>
                    <span className="tabular-nums">{formatEuro(ausgaben.weitere_cent)}</span>
                  </div>
                )}
              </section>
            )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Zahl({ label, value, hint, gross = false }) {
  return (
    <div className={`min-w-0 ${gross ? 'w-full sm:mr-auto sm:w-auto' : ''}`}>
      <div className="text-xs font-bold uppercase tracking-[0.1em] text-ink/70">{label}</div>
      <div
        className={`font-black leading-tight tabular-nums tracking-tight ${gross ? 'text-4xl sm:text-[46px]' : 'text-xl sm:text-[26px]'}`}
      >
        {value}
      </div>
      {hint && <div className="mt-0.5 text-[13px] leading-snug text-ink/70">{hint}</div>}
    </div>
  );
}

function Balken({ anteil, ton = 'bg-royal' }) {
  return (
    <div aria-hidden="true" className="mt-1.5 h-2 overflow-hidden rounded-full bg-royal/[0.12]">
      <div className={`h-full rounded-full ${ton}`} style={{ width: `${Math.max(0, Math.min(1, anteil)) * 100}%` }} />
    </div>
  );
}

// Umsatz nach § 19 gegen die 25.000-€-Grenze: Sie entscheidet über das FOLGEJAHR. Im laufenden Jahr zählen 100.000 €.
function KuKarte({ k }) {
  const grenze = k.ku_grenze_vorjahr_cent;
  const rest = grenze - k.ku_umsatz_cent;
  return (
    <section aria-label="Umsatz nach § 19" className="glas-karte order-4">
      <Zahl label="Umsatz nach § 19" value={formatEuro(k.ku_umsatz_cent)} />
      <div className="mt-2">
        <Balken anteil={k.ku_umsatz_cent / grenze} ton={rest < 0 ? 'bg-[#9a5900]' : 'bg-royal'} />
      </div>
      <p className="mt-2.5 text-[13px] leading-snug text-ink/70">
        {rest >= 0 ? (
          <>Noch {formatEuro(rest)} bis zur Grenze fürs Folgejahr ({formatEuro(grenze)})</>
        ) : (
          <Zustand ton="warn">
            {formatEuro(-rest)} über der Grenze fürs Folgejahr ({formatEuro(grenze)})
          </Zustand>
        )}
      </p>
      <p className="mt-1 text-[13px] leading-snug text-ink/70">Grenze im laufenden Jahr: {formatEuro(k.ku_grenze_laufend_cent)}</p>
    </section>
  );
}
