import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { api, apiError } from '../api/client.js';
import { satzText } from '../lib/besteuerung.js';
import { formatDateDE, formatEuro } from '../lib/format.js';
import { IconButton, IconChevronLeft, IconChevronRight, IconSparkles } from './Icons.jsx';
import { Hinweis, KREIS, PUNKT, SectionHead, Zustand } from './PageParts.jsx';

// Änderungsvorschläge von KI-Assistenten auf der Übersicht. Es ist immer nur EINER zu sehen, bei mehreren wird
// geblättert (nie untereinander, Lars 2026-12-01). Ein neuer Rechnungsentwurf erscheint als Rechnungsvorschau
// (`rechnung` vom Server: genau das, was „Entwurf anlegen“ speichert), Änderungen an Abos und Entwürfen als „alt → neu“.

const STEUER_TEXT = {
  ku19: 'Ohne USt (§ 19 UStG)',
  vers4nr11: 'Steuerfrei nach § 4 Nr. 11 UStG',
};
const ART_TEXT = {
  entwurf_neu: 'Rechnungsentwurf',
  entwurf_aendern: 'Entwurf ändern',
  abo_aendern: 'Wiederkehrende Rechnung ändern',
};
// Nach einer Entscheidung rückt der nächste Vorschlag an dieselbe Stelle: ein Doppelklick darf ihn nicht mit entscheiden.
const KLICK_PAUSE_MS = 600;

export default function Vorschlaege({ tick, onEntschieden, className = '' }) {
  const [liste, setListe] = useState([]);
  // Der offene Vorschlag hängt an seiner id: kommt ein neuer dazu, springt die Anzeige nicht unter dem Klick weg.
  const [sicht, setSicht] = useState({ id: null, pos: 0 });
  const [busy, setBusy] = useState(false);

  function lade() {
    return api
      .get('/api/ki/vorschlaege')
      .then(({ data }) => {
        setListe(data);
        setSicht((s) => {
          const i = data.findIndex((v) => v.id === s.id);
          const pos = i >= 0 ? i : Math.max(0, Math.min(s.pos, data.length - 1));
          return { id: data[pos]?.id ?? null, pos };
        });
      })
      .catch(() => {});
  }
  useEffect(() => {
    lade();
  }, [tick]);

  async function entscheide(v, uebernehmen) {
    setBusy(true);
    try {
      await api.post(`/api/ki/vorschlaege/${v.id}/${uebernehmen ? 'uebernehmen' : 'verwerfen'}`);
      toast.success(
        !uebernehmen ? 'Verworfen.' : v.art === 'entwurf_neu' ? 'Entwurf angelegt — du findest ihn unter Rechnungen.' : 'Übernommen.',
      );
    } catch (e) {
      toast.error(apiError(e, 'Das hat nicht geklappt.'));
    } finally {
      onEntschieden?.();
      await lade();
      setTimeout(() => setBusy(false), KLICK_PAUSE_MS);
    }
  }

  const v = liste[sicht.pos];
  if (!v) return null;
  const mehrere = liste.length > 1;
  const blaettere = (pos) => setSicht({ id: liste[pos].id, pos });

  return (
    <section aria-label="Vorschläge von Claude" className={className}>
      <SectionHead label="Vorschläge von Claude" count={mehrere ? null : 1} className="!mt-0 flex-wrap">
        {mehrere && (
          <>
            <IconButton
              icon={IconChevronLeft}
              label="Vorheriger Vorschlag"
              disabled={busy || sicht.pos === 0}
              onClick={() => blaettere(sicht.pos - 1)}
            />
            <span aria-live="polite" className="whitespace-nowrap text-[13px] font-bold tabular-nums text-ink/60">
              {sicht.pos + 1} von {liste.length}
            </span>
            <IconButton
              icon={IconChevronRight}
              label="Nächster Vorschlag"
              disabled={busy || sicht.pos === liste.length - 1}
              onClick={() => blaettere(sicht.pos + 1)}
            />
          </>
        )}
      </SectionHead>
      <Vorschlag key={v.id} v={v} busy={busy} onEntscheide={(ja) => entscheide(v, ja)} />
    </section>
  );
}

function Vorschlag({ v, busy, onEntscheide }) {
  const r = v.rechnung;
  return (
    // Ab 1700 px links Empfänger, Angaben und Begründung, rechts der Inhalt mit den Knöpfen; darunter untereinander.
    <article className="py-2.5 min-[1700px]:grid min-[1700px]:grid-cols-2 min-[1700px]:gap-x-8">
      <div>
      <div className="flex items-start gap-x-3.5">
        <span className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${KREIS.file}`}>
          <IconSparkles className="h-[18px] w-[18px]" />
        </span>
        <div className="flex min-w-0 flex-1 flex-wrap items-end justify-between gap-x-4 gap-y-1 min-[1700px]:flex-col min-[1700px]:items-start">
          <div className="min-w-0">
            <div className="flex flex-wrap gap-x-1.5 text-[13px] leading-snug text-ink/60">
              <span>{ART_TEXT[v.art]}</span>
              {v.gewerbe_name && (
                <>
                  {PUNKT}
                  <span>{v.gewerbe_name}</span>
                </>
              )}
            </div>
            <h2 className="break-words text-lg font-black leading-tight tracking-tight sm:text-[22px]">
              {r ? r.empfaenger_name : v.titel}
            </h2>
          </div>
          {r && (
            <div className="shrink-0 text-lg font-black leading-tight tabular-nums tracking-tight text-royal sm:text-[22px]">
              {formatEuro(r.summe_cent)}
            </div>
          )}
        </div>
      </div>

      <div className="mt-3 space-y-3 sm:pl-[54px]">
        {r && <Angaben r={r} />}
        {v.begruendung && <p className="break-words text-[13px] leading-snug text-ink/70">„{v.begruendung}“</p>}
        <p className="text-[13px] leading-snug text-ink/60">
          {v.quelle.replace(/ \((mcp|oauth):\d+\)$/, '')} schlägt vor · noch nichts geändert
        </p>
      </div>
      </div>

      <div className="mt-3 flex flex-col sm:pl-[54px] min-[1700px]:mt-0 min-[1700px]:pl-0">
        {r ? <Rechnung r={r} /> : <Aenderungen anzeige={v.anzeige} />}

        <div className="mt-3 flex sm:justify-end">
          <div className="flex w-full flex-col-reverse gap-2 sm:w-auto sm:flex-row">
            <button type="button" className="btn-outline" disabled={busy} onClick={() => onEntscheide(false)}>
              Verwerfen
            </button>
            <button type="button" className="btn-primary" disabled={busy || !!r?.steuer_fehler} onClick={() => onEntscheide(true)}>
              {r ? 'Entwurf anlegen' : 'Übernehmen'}
            </button>
          </div>
        </div>
      </div>
    </article>
  );
}

function Angaben({ r }) {
  const tage = r.zahlungsziel_tage;
  const angaben = [
    ['Rechnungsdatum', formatDateDE(r.datum)],
    ['Leistung', r.leistungsdatum],
    ['Zahlungsziel', tage === 0 ? 'sofort' : `${tage} ${tage === 1 ? 'Tag' : 'Tage'}`],
    ['Bestellnummer', r.bestellnummer],
    ['Anschrift', r.empfaenger_anschrift || <Zustand ton="warn">fehlt</Zustand>],
    ['E-Mail', r.empfaenger_email],
  ].filter(([, wert]) => wert);

  return (
      <dl className="flex flex-wrap gap-x-8 gap-y-2 text-sm">
        {angaben.map(([label, wert]) => (
          <div key={label} className="min-w-0">
            <dt className="text-xs text-ink/60">{label}</dt>
            <dd className="whitespace-pre-line break-words tabular-nums">{wert}</dd>
          </div>
        ))}
      </dl>
  );
}

function Rechnung({ r }) {
  return (
    <>
      {r.steuer_fehler && (
        <Hinweis ton="warn" titel="So lässt sich der Entwurf nicht anlegen" className="mb-3">
          {r.steuer_fehler}
        </Hinweis>
      )}

      <div className="rounded-xl bg-surface px-4 py-1 text-sm">
        {r.positionen.map((p, i) => (
          <div key={i} className="flex items-start justify-between gap-4 border-b border-ink/[0.08] py-2.5">
            <div className="min-w-0">
              <div className="whitespace-pre-line break-words font-medium leading-snug">{p.beschreibung}</div>
              <div className="mt-0.5 text-[13px] tabular-nums text-ink/60">
                {String(p.menge).replace('.', ',')} × {formatEuro(p.einzelpreis_cent)}
                {r.mit_ust && ` · ${satzText(p.ust_bp)} USt`}
              </div>
            </div>
            <div className="shrink-0 tabular-nums">{formatEuro(p.summe_cent)}</div>
          </div>
        ))}
        <div className="space-y-1 py-2.5">
          {r.mit_ust && (
            <>
              <Summe label="Netto" cent={r.netto_cent} />
              {r.ust_je_satz
                .filter((g) => g.ust_bp > 0)
                .map((g) => (
                  <Summe key={g.ust_bp} label={`USt ${satzText(g.ust_bp)}`} cent={g.ust_cent} />
                ))}
            </>
          )}
          <div className="flex items-baseline justify-between gap-4 font-black">
            <span>{r.mit_ust ? 'Gesamt (brutto)' : 'Gesamt'}</span>
            <span className="text-base tabular-nums tracking-tight">{formatEuro(r.summe_cent)}</span>
          </div>
          {STEUER_TEXT[r.steuerhinweis] && (
            <p className="text-xs text-ink/60">
              {r.mit_ust && 'Positionen mit 0 %: '}
              {STEUER_TEXT[r.steuerhinweis]}
            </p>
          )}
        </div>
      </div>

      {r.notiz && (
        <div className="mt-3 text-sm">
          <div className="text-xs text-ink/60">Notiz auf der Rechnung</div>
          <p className="whitespace-pre-line break-words">{r.notiz}</p>
        </div>
      )}
    </>
  );
}

function Summe({ label, cent }) {
  return (
    <div className="flex justify-between gap-4 text-ink/70">
      <span>{label}</span>
      <span className="tabular-nums">{formatEuro(cent)}</span>
    </div>
  );
}

// Änderungen an Bestehendem: Feldname links, daneben alt → neu (Positionen untereinander, weil mehrzeilig).
function Aenderungen({ anzeige }) {
  return (
    <dl className="rounded-xl bg-surface px-4 py-1 text-sm">
      {anzeige.map((a) => {
        const mehrzeilig = `${a.vorher}${a.nachher}`.includes('\n');
        return (
          <div
            key={a.feld}
            className="grid gap-x-4 gap-y-0.5 border-b border-ink/[0.08] py-2.5 last:border-b-0 sm:grid-cols-[10rem_minmax(0,1fr)]"
          >
            <dt className="text-ink/60">{a.feld}</dt>
            <dd className={`flex min-w-0 gap-x-2 gap-y-1 tabular-nums ${mehrzeilig ? 'flex-col' : 'flex-wrap'}`}>
              {a.vorher !== '—' && (
                <>
                  <del className="min-w-0 whitespace-pre-line break-words text-ink/60 decoration-ink/30">{a.vorher}</del>
                  <span aria-hidden="true" className="text-ink/45">
                    {mehrzeilig ? '↓' : '→'}
                  </span>
                </>
              )}
              <ins className="min-w-0 whitespace-pre-line break-words font-bold no-underline">{a.nachher}</ins>
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
